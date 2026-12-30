#!/usr/bin/env python3
"""Safe zero-dependency DOCX paragraph extractor & patcher preserving OMML math, footnotes, links & XML namespaces.

Subcommands:
  extract --input orig.docx --out paras.json
  apply   --input orig.docx --patch patch.json --out edited.docx

Patch JSON format: either {"0": "New text", "5": "Updated text"} or [{"idx": 0, "text": "New text"}].
Refuses to overwrite paragraphs containing math, footnotes/endnotes, drawings, tables, SDTs,
hyperlinks, fields, track changes, OLE/pict/sym, breaks/tabs, bookmarks, comment references,
AlternateContent, vertical alignment (sup/sub), or mixed run formatting so inline XML objects
cannot be destroyed accidentally. Preserves original xmlns:* declarations (incl. mc:Ignorable),
skips no-op entries, forbids in-place --input == --out, and strips 'python-docx' from core.xml.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

W_NS_URI = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M_NS_URI = "http://schemas.openxmlformats.org/officeDocument/2006/math"
MC_NS_URI = "http://schemas.openxmlformats.org/markup-compatibility/2006"
XML_NS_URI = "http://www.w3.org/XML/1998/namespace"
W_NS = f"{{{W_NS_URI}}}"
M_NS = f"{{{M_NS_URI}}}"
MC_NS = f"{{{MC_NS_URI}}}"

INVALID_XML_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
ROOT_OPEN_TAG_RE = re.compile(r"<([A-Za-z_][\w:.-]*)(\s[^>]*)?(/?)>")
XMLNS_ATTR_RE = re.compile(r'\bxmlns(?::([A-Za-z_][\w.-]*))?="([^"]*)"')


def _collect_namespaces(xml_bytes: bytes) -> list[tuple[str, str]]:
    """Collect original prefixed (prefix, uri) namespace declarations in order and deduplicate.
    Skips nested default namespaces (prefix == '') so inner SVG/MathML xmlns never leaks onto w:document."""
    seen: dict[str, str] = {}
    for _, elem in ET.iterparse(io.BytesIO(xml_bytes), events=("start-ns",)):
        prefix, uri = elem
        if not prefix or prefix == "xml":
            continue
        if prefix not in seen:
            seen[prefix] = uri
    return list(seen.items())


def _register_and_serialize(tree: ET.Element, namespaces: list[tuple[str, str]]) -> bytes:
    """Serialize ElementTree while restoring xmlns:* declarations dropped by ET.tostring (fixes mc:Ignorable)."""
    for prefix, uri in namespaces:
        if prefix != "xml":
            ET.register_namespace(prefix, uri)
    raw = ET.tostring(tree, encoding="utf-8", xml_declaration=True).decode("utf-8")
    if not namespaces:
        return raw.encode("utf-8")

    # Find the opening root tag (skip <?xml ...?> declaration).
    decl_end = raw.find("?>")
    search_from = decl_end + 2 if decl_end != -1 else 0
    m = ROOT_OPEN_TAG_RE.search(raw, search_from)
    if not m:
        return raw.encode("utf-8")

    attrs_str = m.group(2) or ""
    present = {pm.group(1) or "" for pm in XMLNS_ATTR_RE.finditer(attrs_str)}
    missing: list[str] = []
    for prefix, uri in namespaces:
        if prefix == "xml" or prefix in present:
            continue
        esc_uri = (
            uri.replace("&", "&amp;")
            .replace('"', "&quot;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )
        if prefix == "":
            missing.append(f'xmlns="{esc_uri}"')
        else:
            missing.append(f'xmlns:{prefix}="{esc_uri}"')
    if not missing:
        return raw.encode("utf-8")

    insert_at = m.end(2) if m.group(2) is not None else m.end(1)
    patched = raw[:insert_at] + " " + " ".join(missing) + raw[insert_at:]
    return patched.encode("utf-8")


def _iter_all_paragraphs(container: ET.Element, in_table: bool = False, in_sdt: bool = False):
    for el in container:
        if el.tag == f"{W_NS}p":
            yield el, in_table, in_sdt
        elif el.tag == f"{W_NS}tbl":
            yield from _iter_all_paragraphs(el, in_table=True, in_sdt=in_sdt)
        elif el.tag == f"{W_NS}sdt":
            sc = el.find(f"{W_NS}sdtContent")
            if sc is not None:
                yield from _iter_all_paragraphs(sc, in_table=in_table, in_sdt=True)
        elif el.tag in (f"{W_NS}tr", f"{W_NS}tc"):
            yield from _iter_all_paragraphs(el, in_table=in_table, in_sdt=in_sdt)


def _has_any(el: ET.Element, tags: tuple[str, ...]) -> bool:
    tag_set = set(tags)
    return any(node.tag in tag_set for node in el.iter())


def _canonical_rpr(rpr: ET.Element | None) -> str:
    if rpr is None:
        return ""
    parts: list[str] = []

    def _walk(node: ET.Element) -> None:
        attrs = sorted(
            (k, v) for k, v in node.attrib.items() if not k.split("}", 1)[-1].startswith("rsid")
        )
        parts.append(f"<{node.tag}{attrs}>")
        for ch in node:
            _walk(ch)
        parts.append(f"</{node.tag}>")

    _walk(rpr)
    return "".join(parts)


def _has_mixed_rpr(p: ET.Element) -> bool:
    sigs: set[str] = set()
    for r in p.findall(f"{W_NS}r"):
        txt = "".join(t.text or "" for t in r.findall(f"{W_NS}t"))
        if not txt:
            continue
        sigs.add(_canonical_rpr(r.find(f"{W_NS}rPr")))
        if len(sigs) > 1:
            return True
    return False


def _extract_para_text(p: ET.Element) -> str:
    """Extract paragraph text skipping mc:Fallback when mc:Choice exists, preserving tabs/breaks."""
    parts: list[str] = []

    def _walk(node: ET.Element) -> None:
        if node.tag == f"{MC_NS}AlternateContent":
            choice = node.find(f"{MC_NS}Choice")
            if choice is not None:
                _walk(choice)
                return
        if node.tag in (f"{W_NS}t", f"{M_NS}t"):
            if node.text:
                parts.append(node.text)
            return
        if node.tag == f"{W_NS}tab":
            parts.append("\t")
            return
        if node.tag in (f"{W_NS}br", f"{W_NS}cr"):
            parts.append("\n")
            return
        for ch in node:
            _walk(ch)

    _walk(p)
    return "".join(parts)


ALLOWED_P_CHILDREN = {f"{W_NS}pPr", f"{W_NS}r", f"{W_NS}proofErr"}
ALLOWED_R_CHILDREN = {f"{W_NS}rPr", f"{W_NS}t", f"{W_NS}lastRenderedPageBreak"}


def _has_disallowed_children(p: ET.Element) -> bool:
    for ch in p:
        if ch.tag not in ALLOWED_P_CHILDREN:
            return True
        if ch.tag == f"{W_NS}r":
            for rch in ch:
                if rch.tag not in ALLOWED_R_CHILDREN:
                    return True
    return False


def _para_meta(idx: int, p: ET.Element, in_table: bool, in_sdt: bool) -> dict:
    ppr = p.find(f"{W_NS}pPr")
    style = ""
    if ppr is not None:
        pst = ppr.find(f"{W_NS}pStyle")
        if pst is not None:
            style = pst.get(f"{W_NS}val") or ""

    flags = {
        "has_math": _has_any(p, (f"{M_NS}oMath", f"{M_NS}oMathPara")),
        "has_footnote": _has_any(p, (f"{W_NS}footnoteReference", f"{W_NS}endnoteReference")),
        "has_drawing": _has_any(p, (f"{W_NS}drawing",)),
        "in_table": in_table,
        "in_sdt": in_sdt,
        "has_nested_sdt": _has_any(p, (f"{W_NS}sdt",)),
        "has_hyperlink": _has_any(p, (f"{W_NS}hyperlink",)),
        "has_field": _has_any(p, (f"{W_NS}fldChar", f"{W_NS}fldSimple")),
        "has_track_changes": _has_any(p, (f"{W_NS}ins", f"{W_NS}del")),
        "has_object": _has_any(p, (f"{W_NS}pict", f"{W_NS}object", f"{W_NS}sym")),
        "has_break_or_tab": _has_any(p, (f"{W_NS}br", f"{W_NS}cr", f"{W_NS}tab")),
        "has_bookmark_or_comment": _has_any(
            p, (f"{W_NS}commentReference", f"{W_NS}bookmarkStart", f"{W_NS}bookmarkEnd")
        ),
        "has_alt_content": _has_any(p, (f"{MC_NS}AlternateContent",)),
        "has_vert_align": _has_any(p, (f"{W_NS}vertAlign",)),
        "has_unknown_element": _has_disallowed_children(p),
        "mixed_rpr": _has_mixed_rpr(p),
    }
    text = _extract_para_text(p)
    return {
        "idx": idx,
        "style": style,
        "text": text,
        **flags,
        "editable": not any(flags.values()),
    }


def _set_plain_paragraph_text(p: ET.Element, new_text: str) -> None:
    """Replace text inside a plain paragraph while keeping pPr and the uniform non-empty text run rPr intact."""
    runs = p.findall(f"{W_NS}r")
    first_rpr = None
    for r in runs:
        if "".join(t.text or "" for t in r.findall(f"{W_NS}t")):
            orig_rpr = r.find(f"{W_NS}rPr")
            if orig_rpr is not None:
                first_rpr = ET.fromstring(ET.tostring(orig_rpr))
            break
    for r in runs:
        p.remove(r)
    new_r = ET.SubElement(p, f"{W_NS}r")
    if first_rpr is not None:
        new_r.append(first_rpr)
    new_t = ET.SubElement(new_r, f"{W_NS}t")
    if new_text != new_text.strip() or "  " in new_text:
        new_t.set(f"{{{XML_NS_URI}}}space", "preserve")
    new_t.text = new_text


def _load_patch_map(patch_path: Path) -> dict[int, str]:
    raw = json.loads(patch_path.read_text(encoding="utf-8-sig"))
    if isinstance(raw, dict):
        return {int(k): str(v) for k, v in raw.items()}
    if isinstance(raw, list):
        return {int(item["idx"]): str(item["text"]) for item in raw}
    raise ValueError("Patch JSON must be an object {idx: text} or list [{idx, text}].")


def cmd_extract(inp: Path, out: Path) -> int:
    with zipfile.ZipFile(inp) as z:
        tree = ET.fromstring(z.read("word/document.xml"))
    body = tree.find(f"{W_NS}body")
    if body is None:
        print(f"Missing w:body in {inp}", file=sys.stderr)
        return 2
    out.parent.mkdir(parents=True, exist_ok=True)
    items = [_para_meta(i, p, in_tbl, in_sdt) for i, (p, in_tbl, in_sdt) in enumerate(_iter_all_paragraphs(body))]
    out.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    editable_cnt = sum(1 for x in items if x["editable"] and x["text"].strip())
    print(f"Extracted {len(items)} paragraphs ({editable_cnt} editable plain-text) -> {out}")
    return 0


def cmd_apply(inp: Path, patch_path: Path, out: Path, allow_meta_clean: bool = True) -> int:
    if inp.resolve() == out.resolve():
        print("Refusing to overwrite --input in place; pass a different --out path.", file=sys.stderr)
        return 2
    out.parent.mkdir(parents=True, exist_ok=True)
    patches = _load_patch_map(patch_path)
    applied = 0
    unchanged = 0
    skipped: list[str] = []

    with zipfile.ZipFile(inp, "r") as zin:
        doc_xml_bytes = zin.read("word/document.xml")
        namespaces = _collect_namespaces(doc_xml_bytes)
        tree = ET.fromstring(doc_xml_bytes)
        body = tree.find(f"{W_NS}body")
        if body is None:
            print(f"Missing w:body in {inp}", file=sys.stderr)
            return 2
        all_p = list(_iter_all_paragraphs(body))
        for idx, new_text in sorted(patches.items()):
            if idx < 0 or idx >= len(all_p):
                skipped.append(f"#{idx}: out of range")
                continue
            p, in_tbl, in_sdt = all_p[idx]
            meta = _para_meta(idx, p, in_tbl, in_sdt)
            if new_text == meta["text"]:
                unchanged += 1
                continue
            if INVALID_XML_CHAR_RE.search(new_text) or "\n" in new_text or "\r" in new_text:
                skipped.append(f"#{idx}: invalid XML control char or newline in patch text")
                continue
            if not meta["editable"]:
                reasons = [
                    k
                    for k in (
                        "has_math",
                        "has_footnote",
                        "has_drawing",
                        "in_table",
                        "in_sdt",
                        "has_nested_sdt",
                        "has_hyperlink",
                        "has_field",
                        "has_track_changes",
                        "has_object",
                        "has_break_or_tab",
                        "has_bookmark_or_comment",
                        "has_alt_content",
                        "has_vert_align",
                        "has_unknown_element",
                        "mixed_rpr",
                    )
                    if meta[k]
                ]
                skipped.append(f"#{idx}: protected ({', '.join(reasons)})")
                continue
            _set_plain_paragraph_text(p, new_text)
            applied += 1

        new_doc_bytes = _register_and_serialize(tree, namespaces)
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
            for info in zin.infolist():
                if info.filename == "word/document.xml":
                    zout.writestr(info, new_doc_bytes)
                elif allow_meta_clean and info.filename == "docProps/core.xml":
                    core = zin.read(info.filename).decode("utf-8", errors="replace")
                    core = re.sub(r"(?:generated by )?python-docx", "", core, flags=re.I)
                    zout.writestr(info, core.encode("utf-8"))
                else:
                    zout.writestr(info, zin.read(info.filename))

    msg = f"Applied {applied} patch(es)"
    if unchanged:
        msg += f" ({unchanged} unchanged)"
    print(f"{msg} -> {out}")
    if skipped:
        for s in skipped:
            print(f"  [SKIP] {s}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_ext = sub.add_parser("extract", help="Extract DOCX paragraphs and protection flags to JSON")
    p_ext.add_argument("--input", type=Path, required=True)
    p_ext.add_argument("--out", type=Path, required=True)
    p_app = sub.add_parser("apply", help="Apply JSON text patches to plain-text DOCX paragraphs safely")
    p_app.add_argument("--input", type=Path, required=True)
    p_app.add_argument("--patch", type=Path, required=True)
    p_app.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.cmd == "extract":
        return cmd_extract(args.input, args.out)
    return cmd_apply(args.input, args.patch, args.out)


if __name__ == "__main__":
    raise SystemExit(main())
