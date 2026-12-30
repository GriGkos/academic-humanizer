import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
EXAMPLES = ROOT / "examples"


def run_script(name: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


class TestAcademicHumanizerScripts(unittest.TestCase):
    def test_audit_examples_before_after(self) -> None:
        res = run_script(
            "audit_style_ru.py",
            "--input", str(EXAMPLES / "before.txt"),
            "--compare", str(EXAMPLES / "after.txt"),
            "--genre", "article",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        out = res.stdout
        self.assertIn("англ-калька", out)
        self.assertIn("абзац-оглавление", out)
        self.assertIn("длинное-тире(—)", out)
        self.assertIn("Длинные тире — (U+2014):    3 -> 0", out)
        self.assertIn("гомоглифы=1 (модeль)", out)
        self.assertIn("ZWSP(U+200B)=1", out)
        self.assertIn("Fact Lock", out)
        self.assertIn("[OK] Все ссылки (2), годы (1), % (1) и десятичные (1) сохранены.", out)

    def test_latex_preservation_pass_and_fail(self) -> None:
        before_tex = r"""\documentclass{article}
\begin{document}
% comment with stray $ sign
В современном мире $x^2 + y^2 = 1$ и см. \cite{ref1}.
\begin{equation}\label{eq:1}
E[Z^4] = 3
\end{equation}
\begin{verbatim}
print('$literal$')
\end{verbatim}
\end{document}
"""
        after_ok = before_tex.replace("В современном мире", "Для единичной окружности верно")
        after_bad = after_ok.replace("E[Z^4] = 3", "E[Z^4] = 4}")

        with tempfile.TemporaryDirectory() as td:
            p_b = Path(td) / "before.tex"
            p_ok = Path(td) / "after_ok.tex"
            p_bad = Path(td) / "after_bad.tex"
            p_b.write_text(before_tex, encoding="utf-8")
            p_ok.write_text(after_ok, encoding="utf-8")
            p_bad.write_text(after_bad, encoding="utf-8")

            r_ok = run_script("check_latex_preservation.py", "--before", str(p_b), "--after", str(p_ok))
            self.assertEqual(r_ok.returncode, 0, r_ok.stdout + r_ok.stderr)

            r_bad = run_script("check_latex_preservation.py", "--before", str(p_b), "--after", str(p_bad))
            self.assertEqual(r_bad.returncode, 1)
            self.assertIn("Дисбаланс фигурных скобок", r_bad.stdout)

    def test_docx_preservation_omml_and_hygiene(self) -> None:
        doc_xml_template = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">
  <w:body>
    <w:p>
      <w:r><w:t>{text}</w:t></w:r>
      <m:oMath><m:r><m:t>{math}</m:t></m:r></m:oMath>
    </w:p>
  </w:body>
</w:document>"""
        core_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
                   xmlns:dc="http://purl.org/dc/elements/1.1/">
  <dc:title>Test</dc:title>
</cp:coreProperties>"""

        def make_docx(path: Path, text: str, math: str) -> None:
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("word/document.xml", doc_xml_template.format(text=text, math=math))
                z.writestr("docProps/core.xml", core_xml)

        with tempfile.TemporaryDirectory() as td:
            d1 = Path(td) / "before.docx"
            d2 = Path(td) / "after_ok.docx"
            d3 = Path(td) / "after_bad.docx"
            make_docx(d1, "В 2021 году ошибка составила 15% [1]: ", "x=1")
            make_docx(d2, "В 2021 году расхождение равно 15% [1]: ", "x=1")
            make_docx(d3, "Ошибка — составила 15% [1]: ", "x=2")

            r_ok = run_script("check_docx_preservation.py", "--before", str(d1), "--after", str(d2))
            self.assertEqual(r_ok.returncode, 0, r_ok.stdout + r_ok.stderr)

            r_bad = run_script("check_docx_preservation.py", "--before", str(d1), "--after", str(d3))
            self.assertEqual(r_bad.returncode, 1)
            self.assertIn("Изменились формулы m:oMath", r_bad.stdout)
            self.assertIn("Найдены длинные тире — (U+2014): 1", r_bad.stdout)

    def test_docx_colored_table_detection(self) -> None:
        core_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
                   xmlns:dc="http://purl.org/dc/elements/1.1/">
  <dc:title>Tables</dc:title>
</cp:coreProperties>"""
        bw_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:tbl>
      <w:tblPr>
        <w:tblStyle w:val="TableGrid"/>
        <w:tblBorders>
          <w:top w:val="single" w:sz="4" w:color="000000"/>
          <w:bottom w:val="single" w:sz="4" w:color="auto"/>
        </w:tblBorders>
      </w:tblPr>
      <w:tr>
        <w:tc>
          <w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="FFFFFF"/></w:tcPr>
          <w:p><w:r><w:rPr><w:color w:val="000000"/></w:rPr><w:t>Этап 1</w:t></w:r></w:p>
        </w:tc>
      </w:tr>
    </w:tbl>
  </w:body>
</w:document>"""
        colored_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:tbl>
      <w:tblPr>
        <w:tblStyle w:val="GridTable4-Accent1"/>
        <w:tblBorders>
          <w:top w:val="single" w:sz="4" w:color="4472C4"/>
        </w:tblBorders>
      </w:tblPr>
      <w:tr>
        <w:tc>
          <w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="1F4E79"/></w:tcPr>
          <w:p><w:r><w:rPr><w:color w:val="FFFFFF"/></w:rPr><w:t>Этап 1</w:t></w:r></w:p>
        </w:tc>
      </w:tr>
    </w:tbl>
  </w:body>
</w:document>"""

        with tempfile.TemporaryDirectory() as td:
            d_bw = Path(td) / "bw.docx"
            d_col = Path(td) / "colored.docx"
            for p, body_xml in ((d_bw, bw_xml), (d_col, colored_xml)):
                with zipfile.ZipFile(p, "w") as z:
                    z.writestr("word/document.xml", body_xml)
                    z.writestr("docProps/core.xml", core_xml)

            r_clean = run_script("check_docx_preservation.py", "--before", str(d_bw), "--after", str(d_bw))
            self.assertEqual(r_clean.returncode, 0, r_clean.stdout + r_clean.stderr)
            self.assertNotIn("цветные таблицы", r_clean.stdout)

            r_col = run_script("check_docx_preservation.py", "--before", str(d_bw), "--after", str(d_col))
            self.assertEqual(r_col.returncode, 0, r_col.stdout + r_col.stderr)
            self.assertIn("Обнаружены цветные таблицы", r_col.stdout)
            self.assertIn("GridTable4-Accent1", r_col.stdout)
            self.assertIn("#1F4E79", r_col.stdout)
            self.assertIn("#4472C4", r_col.stdout)
            self.assertIn("#FFFFFF", r_col.stdout)

    def test_latex_colored_table_warning(self) -> None:
        base_tex = r"""\documentclass{article}
\begin{document}
\begin{tabular}{ll}
A & B \\
\end{tabular}
\end{document}
"""
        colored_tex = r"""\documentclass{article}
\usepackage[table]{xcolor}
\begin{document}
\begin{tabular}{ll}
\rowcolor{blue!15} A & B \\
\end{tabular}
\end{document}
"""
        with tempfile.TemporaryDirectory() as td:
            p1 = Path(td) / "bw.tex"
            p2 = Path(td) / "colored.tex"
            p1.write_text(base_tex, encoding="utf-8")
            p2.write_text(colored_tex, encoding="utf-8")

            r_clean = run_script("check_latex_preservation.py", "--before", str(p1), "--after", str(p1))
            self.assertEqual(r_clean.returncode, 0, r_clean.stdout + r_clean.stderr)
            self.assertNotIn("цветных таблиц", r_clean.stdout)

            r_col = run_script("check_latex_preservation.py", "--before", str(p1), "--after", str(p2))
            self.assertEqual(r_col.returncode, 0, r_col.stdout + r_col.stderr)
            self.assertIn("Обнаружены команды цветных таблиц", r_col.stdout)
            self.assertIn(r"\rowcolor", r_col.stdout)

    def test_docx_blue_headings_and_callout_detection(self) -> None:
        core_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
                   xmlns:dc="http://purl.org/dc/elements/1.1/">
  <dc:title>Headings</dc:title>
</cp:coreProperties>"""
        styles_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:style w:type="paragraph" w:styleId="Heading1">
    <w:name w:val="heading 1"/>
    <w:rPr><w:color w:val="2F5496" w:themeColor="accent1"/></w:rPr>
  </w:style>
</w:styles>"""
        slop_doc = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p>
      <w:pPr><w:pStyle w:val="Heading1"/></w:pPr>
      <w:r><w:t>Введение</w:t></w:r>
    </w:p>
    <w:p>
      <w:pPr>
        <w:shd w:val="clear" w:color="auto" w:fill="EDF2F8"/>
        <w:pBdr><w:left w:val="single" w:sz="18" w:color="2F5496"/></w:pBdr>
      </w:pPr>
      <w:r><w:t>Важный вывод в рамке.</w:t></w:r>
    </w:p>
  </w:body>
</w:document>"""
        gost_doc = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p>
      <w:pPr><w:pStyle w:val="Heading1"/></w:pPr>
      <w:r><w:rPr><w:color w:val="000000"/></w:rPr><w:t>Введение</w:t></w:r>
    </w:p>
    <w:p>
      <w:r><w:t>Обычный абзац без рамки.</w:t></w:r>
    </w:p>
  </w:body>
</w:document>"""

        with tempfile.TemporaryDirectory() as td:
            d_gost = Path(td) / "gost.docx"
            d_slop = Path(td) / "slop.docx"
            for p, dxml in ((d_gost, gost_doc), (d_slop, slop_doc)):
                with zipfile.ZipFile(p, "w") as z:
                    z.writestr("word/document.xml", dxml)
                    z.writestr("word/styles.xml", styles_xml)
                    z.writestr("docProps/core.xml", core_xml)

            r_ok = run_script("check_docx_preservation.py", "--before", str(d_gost), "--after", str(d_gost))
            self.assertEqual(r_ok.returncode, 0, r_ok.stdout + r_ok.stderr)
            self.assertNotIn("цветные заголовки", r_ok.stdout)
            self.assertNotIn("callout", r_ok.stdout)

            r_slop = run_script("check_docx_preservation.py", "--before", str(d_gost), "--after", str(d_slop))
            self.assertEqual(r_slop.returncode, 0, r_slop.stdout + r_slop.stderr)
            self.assertIn("Обнаружены синие/цветные заголовки", r_slop.stdout)
            self.assertIn("#2F5496", r_slop.stdout)
            self.assertIn("callout-блоки", r_slop.stdout)

    def test_latex_colored_headings_and_tcolorbox_warning(self) -> None:
        base_tex = r"""\documentclass{article}
\begin{document}
\section{Введение}
Текст.
\end{document}
"""
        slop_tex = r"""\documentclass{article}
\usepackage{tcolorbox}
\begin{document}
\section{\textcolor{blue}{Введение}}
\begin{tcolorbox}
Важно!
\end{tcolorbox}
\end{document}
"""
        with tempfile.TemporaryDirectory() as td:
            p1 = Path(td) / "base.tex"
            p2 = Path(td) / "slop.tex"
            p1.write_text(base_tex, encoding="utf-8")
            p2.write_text(slop_tex, encoding="utf-8")

            r_slop = run_script("check_latex_preservation.py", "--before", str(p1), "--after", str(p2))
            self.assertEqual(r_slop.returncode, 0, r_slop.stdout + r_slop.stderr)
            self.assertIn("Обнаружены цветные заголовки или декоративные врезки", r_slop.stdout)
            self.assertIn("tcolorbox", r_slop.stdout)

    def test_audit_en_examples_before_after(self) -> None:
        res = run_script(
            "audit_style_en.py",
            "--input", str(EXAMPLES / "en_before.txt"),
            "--compare", str(EXAMPLES / "en_after.txt"),
            "--genre", "article",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        out = res.stdout
        self.assertIn("ai-vocab", out)
        self.assertIn("significance-hype", out)
        self.assertIn("shallow-ing", out)
        self.assertIn("copula-avoidance", out)
        self.assertIn("NNBSP(U+202F)=1", out)
        self.assertIn("GPT_CITE(U+E200)=1", out)
        self.assertIn("homoglyphs=1", out)
        self.assertIn("Em-dashes — (U+2014):       4 -> 0", out)
        self.assertIn("All citations (2), years (1), % (1), and decimals (2) preserved.", out)

    def test_fact_lock_added_facts_and_qualifiers_ru_en(self) -> None:
        ru_before = "В 2023 году метод может локально снизить ошибку не более чем на 4,5% при 12 мс [1]."
        ru_after = "В 2023 году метод снижает ошибку на 4,5% (улучшение в 2025 году до 9,1%) при 12 мс [1, 2]."
        en_before = "In 2023, the model may locally reduce latency by at most 4.5% to 12 ms [1]."
        en_after = "In 2023, the model proves a 4.5% reduction to 15 ms and adds 9.1% gain [1, 2]."

        with tempfile.TemporaryDirectory() as td:
            rb, ra = Path(td) / "rb.txt", Path(td) / "ra.txt"
            eb, ea = Path(td) / "eb.txt", Path(td) / "ea.txt"
            rb.write_text(ru_before, encoding="utf-8")
            ra.write_text(ru_after, encoding="utf-8")
            eb.write_text(en_before, encoding="utf-8")
            ea.write_text(en_after, encoding="utf-8")

            r_ru = run_script("audit_style_ru.py", "--input", str(rb), "--compare", str(ra), "--genre", "thesis")
            self.assertEqual(r_ru.returncode, 0, r_ru.stderr)
            self.assertIn("добавлены (проверь на отсебятину)", r_ru.stdout)
            self.assertIn("Оговорки/кванторы изменились", r_ru.stdout)
            self.assertIn("локально", r_ru.stdout)
            self.assertIn("не более", r_ru.stdout)

            r_en = run_script("audit_style_en.py", "--input", str(eb), "--compare", str(ea), "--genre", "thesis")
            self.assertEqual(r_en.returncode, 0, r_en.stderr)
            self.assertIn("added (verify source)", r_en.stdout)
            self.assertIn("Quantities w/ units", r_en.stdout)
            self.assertIn("Math/certainty qualifiers changed", r_en.stdout)
            self.assertIn("may/might/could", r_en.stdout)
            self.assertIn("at most", r_en.stdout)
            self.assertIn("prove", r_en.stdout)

    def test_invisible_markers_staccato_and_correspondence_genres(self) -> None:
        staccato_ru = "Результат точный. Ошибка падает. Метод работает. Причём стабильно."
        email_ru = "Здравствуйте! Надеюсь, это письмо застанет вас в добром здравии. Пишу вам, чтобы уточнить срок сдачи ВКР до 24 мая. С нетерпением жду ответа."
        invisible_en = "Normal sentence with narrow space\u202fhere, bidi\u202emark, and ChatGPT cite\ue201 end."

        with tempfile.TemporaryDirectory() as td:
            ps = Path(td) / "staccato.txt"
            pe = Path(td) / "email.txt"
            pi = Path(td) / "inv.txt"
            ps.write_text(staccato_ru, encoding="utf-8")
            pe.write_text(email_ru, encoding="utf-8")
            pi.write_text(invisible_en, encoding="utf-8")

            r_art = run_script("audit_style_ru.py", "--input", str(ps), "--genre", "article")
            self.assertEqual(r_art.returncode, 0, r_art.stderr)
            self.assertIn("рваный-ритм", r_art.stdout)

            r_chat = run_script("audit_style_ru.py", "--input", str(ps), "--genre", "chat")
            self.assertEqual(r_chat.returncode, 0, r_chat.stderr)
            self.assertNotIn("рваный-ритм", r_chat.stdout)

            r_mail = run_script("audit_style_ru.py", "--input", str(pe), "--genre", "email")
            self.assertEqual(r_mail.returncode, 0, r_mail.stderr)
            self.assertIn("штамп-письма", r_mail.stdout)

            r_inv = run_script("audit_style_en.py", "--input", str(pi), "--genre", "article")
            self.assertEqual(r_inv.returncode, 0, r_inv.stderr)
            self.assertIn("NNBSP(U+202F)=1", r_inv.stdout)
            self.assertIn("RLO(U+202E)=1", r_inv.stdout)
            self.assertIn("GPT_CITE(U+E201)=1", r_inv.stdout)

    def test_reviewer_regressions(self) -> None:
        tex_comments = (
            "\\documentclass{article}\n\\begin{document}\n"
            "% comment with --- dash\n"
            "\\begin{verbatim}\na --- b\n\\end{verbatim}\n"
            "Normal sentence --- with one prose em-dash.\n"
            "\\end{document}\n"
        )
        en_edge = "Great question! Fundamentally, this holds across setups. I am writing to follow up on Table 2."
        ru_units_b = "Разница составила 2,5 п.п. при задержке 12 мс, а слово oна содержит гомоглиф."
        ru_units_a = "Разница составила 3,0 п.п. при задержке 15 мс, а слово она исправлено."
        ru_chat = "Надеюсь, это письмо застанет вас в добром здравии. Конечно! Вот вариант ответа."

        with tempfile.TemporaryDirectory() as td:
            pt = Path(td) / "dash.tex"
            pe = Path(td) / "edge.txt"
            pub, pua = Path(td) / "ub.txt", Path(td) / "ua.txt"
            pc = Path(td) / "chat.txt"
            pt.write_text(tex_comments, encoding="utf-8")
            pe.write_text(en_edge, encoding="utf-8")
            pub.write_text(ru_units_b, encoding="utf-8")
            pua.write_text(ru_units_a, encoding="utf-8")
            pc.write_text(ru_chat, encoding="utf-8")

            r_tex = run_script("audit_style_en.py", "--input", str(pt), "--genre", "article")
            self.assertEqual(r_tex.returncode, 0, r_tex.stderr)
            self.assertIn("em-dash(—)=1", r_tex.stdout)

            r_en = run_script("audit_style_en.py", "--input", str(pe), "--genre", "email")
            self.assertEqual(r_en.returncode, 0, r_en.stderr)
            self.assertIn("chatbot-artifact=1", r_en.stdout)
            self.assertIn("sayings-deep=1", r_en.stdout)
            self.assertIn("email-cliche=1", r_en.stdout)

            r_u = run_script("audit_style_ru.py", "--input", str(pub), "--compare", str(pua), "--genre", "article")
            self.assertEqual(r_u.returncode, 0, r_u.stderr)
            self.assertIn("гомоглифы=1 (oна)", r_u.stdout)
            self.assertIn("Величины с ед.", r_u.stdout)
            self.assertIn("2.5 п.п.", r_u.stdout)
            self.assertIn("12 мс", r_u.stdout)

            r_c = run_script("audit_style_ru.py", "--input", str(pc), "--genre", "chat")
            self.assertEqual(r_c.returncode, 0, r_c.stderr)
            self.assertIn("артефакт-чатбота=1", r_c.stdout)
            self.assertNotIn("штамп-письма", r_c.stdout)

    def test_round3_edge_cases(self) -> None:
        sys.path.insert(0, str(SCRIPTS))
        from audit_common import extract_qualifiers, infer_ai_label_index, strip_tex_comments_and_code

        self.assertEqual(extract_qualifiers("в регионе более 10 случаев", lang="ru"), {"более": 1})
        self.assertEqual(extract_qualifiers("при длине менее 3 м", lang="ru"), {"менее": 1})
        self.assertEqual(extract_qualifiers("не  более 5", lang="ru"), {"не более": 1})
        self.assertEqual(extract_qualifiers("не\u00a0\u00a0менее 5", lang="ru"), {"не менее": 1})
        self.assertEqual(extract_qualifiers("не более 5 и более 2", lang="ru"), {"не более": 1, "более": 1})

        self.assertEqual(infer_ai_label_index({0: "non-ai", 1: "ai"}), 1)
        self.assertEqual(infer_ai_label_index({0: "not ai", 1: "ai"}), 1)
        self.assertEqual(infer_ai_label_index({0: "plain_text", 1: "generated"}), 1)
        self.assertEqual(infer_ai_label_index({0: "domain_human", 1: "domain_ai"}), 1)
        self.assertEqual(infer_ai_label_index({0: "human (not ai)", 1: "ai"}), 1)
        self.assertEqual(infer_ai_label_index({0: "LABEL_0", 1: "LABEL_1"}), None)
        self.assertEqual(infer_ai_label_index({"0": "Human", "1": "ChatGPT"}), 1)

        tex = r"\begin{document}before \verb|100% ok| middle $x$ after\end{document}"
        cleaned = strip_tex_comments_and_code(tex)
        self.assertIn("middle", cleaned)
        self.assertIn("after", cleaned)

    def test_codex_review_fixes_docx_correspondence_and_tex_citations(self) -> None:
        doc_tpl = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:r><w:t>{p1}</w:t></w:r></w:p>
    <w:p><w:r><w:t>{p2}</w:t></w:r></w:p>
  </w:body>
</w:document>"""
        with tempfile.TemporaryDirectory() as td:
            d_mail1 = Path(td) / "mail1.docx"
            d_mail2 = Path(td) / "mail2.docx"
            with zipfile.ZipFile(d_mail1, "w") as z:
                z.writestr("word/document.xml", doc_tpl.format(p1="I hope this email finds you well.", p2="Please send Chapter 2 by May 24."))
            with zipfile.ZipFile(d_mail2, "w") as z:
                z.writestr("word/document.xml", doc_tpl.format(p1="Hi,", p2="Please send Chapter 2 by May 25."))

            r_mail = run_script("audit_style_en.py", "--input", str(d_mail1), "--compare", str(d_mail2), "--genre", "email")
            self.assertEqual(r_mail.returncode, 0, r_mail.stderr)
            self.assertIn("email-cliche=1", r_mail.stdout)
            self.assertIn("2 para", r_mail.stdout)

            d_chat = Path(td) / "chat.docx"
            with zipfile.ZipFile(d_chat, "w") as z:
                z.writestr("word/document.xml", doc_tpl.format(p1="Great question!", p2="Sure, done."))
            r_chat = run_script("audit_style_en.py", "--input", str(d_chat), "--genre", "chat")
            self.assertEqual(r_chat.returncode, 0, r_chat.stderr)
            self.assertIn("chatbot-artifact=1", r_chat.stdout)

            t1 = Path(td) / "cite1.tex"
            t2 = Path(td) / "cite2.tex"
            t1.write_text(
                "\\documentclass{article}\n\\begin{document}\n% \\cite{Ignored2019}\n"
                "Prior work shows this effect \\cite{Smith2020} and \\citep[p.~3]{Alpha2021, Beta2022}.\n"
                "\\end{document}\n",
                encoding="utf-8",
            )
            t2.write_text(
                "\\documentclass{article}\n\\begin{document}\n"
                "Prior work shows this effect \\cite{Jones2020} and \\citep[p.~3]{Alpha2021, Beta2022}.\n"
                "\\end{document}\n",
                encoding="utf-8",
            )
            r_tex_en = run_script("audit_style_en.py", "--input", str(t1), "--compare", str(t2), "--genre", "article")
            self.assertEqual(r_tex_en.returncode, 0, r_tex_en.stderr)
            self.assertIn("lost=['Smith2020']", r_tex_en.stdout)
            self.assertIn("added=['Jones2020']", r_tex_en.stdout)
            self.assertNotIn("Ignored2019", r_tex_en.stdout)

            r_tex_ru = run_script("audit_style_ru.py", "--input", str(t1), "--compare", str(t2), "--genre", "article")
            self.assertEqual(r_tex_ru.returncode, 0, r_tex_ru.stderr)
            self.assertIn("пропали=['Smith2020']", r_tex_ru.stdout)
            self.assertIn("добавлены=['Jones2020']", r_tex_ru.stdout)

    def test_hardening_units_qualifiers_omml_xml_and_no_gost(self) -> None:
        sys.path.insert(0, str(SCRIPTS))
        from audit_common import UNITS_RE, extract_qualifiers

        # Compound units kept; bare single letters after years/numbers must not trigger false units.
        self.assertEqual(UNITS_RE.findall("В 2021 с учётом поправки А. Иванов получил 10 м/с и 5 МПа."), [("10", "м/с"), ("5", "МПа")])
        self.assertEqual(UNITS_RE.findall("In 2024 A new method achieved 5 m/s at 3.4 ms."), [("5", "m/s"), ("3.4", "ms")])
        self.assertEqual(UNITS_RE.findall("Более 100 с лишним образцов."), [])

        # Removing AI clichés ('не только', 'подчёркивая значимость', 'более точный', 'for the first time', 'not only')
        # must not trigger false Fact Lock qualifier diffs.
        q_ru_before = extract_qualifiers("Метод не только быстрее, но и даёт более точный результат, подчёркивая значимость.", lang="ru")
        q_ru_after = extract_qualifiers("Метод быстрее и точнее аппроксимирует решение.", lang="ru")
        self.assertEqual(q_ru_before, {})
        self.assertEqual(q_ru_after, {})

        q_en_before = extract_qualifiers("For the first time in literature, this model is not only faster, but also simpler.", lang="en")
        q_en_after = extract_qualifiers("This model is faster and simpler.", lang="en")
        self.assertEqual(q_en_before, {})
        self.assertEqual(q_en_after, {})

        # Structural XML check for m:oMath catches x^2 vs x_2 even though concatenated <m:t> text is identical ('x2').
        sup_doc = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">
  <w:body>
    <w:p>
      <w:r><w:t>В 2024 году получено 15%:</w:t></w:r>
      <m:oMath><m:sSup><m:e><m:r><m:t>x</m:t></m:r></m:e><m:sup><m:r><m:t>2</m:t></m:r></m:sup></m:sSup></m:oMath>
    </w:p>
  </w:body>
</w:document>"""
        sub_doc = sup_doc.replace("<m:sSup>", "<m:sSub>").replace("</m:sSup>", "</m:sSub>").replace("<m:sup>", "<m:sub>").replace("</m:sup>", "</m:sub>")
        added_fact_doc = sup_doc.replace("15%:", "15% и 20% в 2025 году\u202fслово oна:")
        colored_heading_doc = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:r><w:rPr><w:color w:val="2F5496"/></w:rPr><w:t>Heading</w:t></w:r></w:p>
  </w:body>
</w:document>"""
        core_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
                   xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>T</dc:title></cp:coreProperties>"""

        with tempfile.TemporaryDirectory() as td:
            d_sup = Path(td) / "sup.docx"
            d_sub = Path(td) / "sub.docx"
            d_add = Path(td) / "add.docx"
            d_col = Path(td) / "col.docx"
            for p, xml in ((d_sup, sup_doc), (d_sub, sub_doc), (d_add, added_fact_doc), (d_col, colored_heading_doc)):
                with zipfile.ZipFile(p, "w") as z:
                    z.writestr("word/document.xml", xml)
                    z.writestr("docProps/core.xml", core_xml)

            r_struct = run_script("check_docx_preservation.py", "--before", str(d_sup), "--after", str(d_sub))
            self.assertEqual(r_struct.returncode, 1)
            self.assertIn("Изменились формулы m:oMath", r_struct.stdout)

            r_add = run_script("check_docx_preservation.py", "--before", str(d_sup), "--after", str(d_add))
            self.assertEqual(r_add.returncode, 0, r_add.stderr)
            self.assertIn("добавлены годы", r_add.stdout)
            self.assertIn("добавлены проценты", r_add.stdout)
            self.assertIn("NNBSP(U+202F)", r_add.stdout)
            self.assertIn("oна", r_add.stdout)

            r_nogost = run_script("check_docx_preservation.py", "--before", str(d_col), "--after", str(d_col), "--no-gost")
            self.assertEqual(r_nogost.returncode, 0, r_nogost.stderr)
            self.assertNotIn("цветной шрифт", r_nogost.stdout)

            # Long-sentence-only paragraph must appear in para_findings; EN technical 'ensuring numerical stability' must not fire shallow-ing;
            # short RU email lines must be audited.
            p_long = Path(td) / "long.txt"
            p_long.write_text(" ".join(["слово"] * 42) + ".", encoding="utf-8")
            r_long = run_script("audit_style_ru.py", "--input", str(p_long), "--genre", "article")
            self.assertIn("длинное-предл>38сл (1)", r_long.stdout)

            p_tech = Path(td) / "tech.txt"
            p_tech.write_text("METHODS\n\nWe normalize each feature vector, ensuring numerical stability during training.", encoding="utf-8")
            r_tech = run_script("audit_style_en.py", "--input", str(p_tech), "--genre", "article")
            self.assertNotIn("shallow-ing", r_tech.stdout)
            self.assertIn("--- By sections ---", r_tech.stdout)

            p_mail = Path(td) / "short_mail.txt"
            p_mail.write_text("Здравствуйте!\n\nПишу вам, чтобы уточнить.\n\nЖду файл — до пятницы.", encoding="utf-8")
            r_mail = run_script("audit_style_ru.py", "--input", str(p_mail), "--genre", "email")
            self.assertIn("штамп-письма=1", r_mail.stdout)
            self.assertIn("дл.тире(—)=1", r_mail.stdout)

        # Verify Fast-DetectGPT helper & CLI flags without requiring torch/transformers.
        from audit_common import strip_invisible_for_lm
        import audit_style_en
        self.assertEqual(strip_invisible_for_lm("a\u200bb\u202fc\ue200d"), "ab cd")
        r_help_ru = run_script("audit_style_ru.py", "--help")
        r_help_en = run_script("audit_style_en.py", "--help")
        self.assertIn("--curvature", r_help_ru.stdout)
        self.assertIn("--curvature", r_help_en.stdout)
        self.assertIn("--binoculars", r_help_ru.stdout)
        self.assertIn("--binoculars", r_help_en.stdout)
        en_keys = [k for k, _, _, _ in audit_style_en.DEFAULT_NEURAL_MODELS_EN]
        self.assertEqual(en_keys[:2], ["modernbert-raid", "e5-raid"])

    def test_audit_upgrade_regressions(self) -> None:
        sys.path.insert(0, str(SCRIPTS))
        from audit_common import (
            UNICODE_WORD_RE,
            extract_facts,
            make_chunks,
            split_sentences,
            strip_tex_comments_and_code,
        )
        from check_latex_preservation import check_structure, extract as tex_extract

        # 1. LaTeX preservation: verb with %, \\%, \{ after \\, \citealp
        tex = (
            "\\begin{verbatim}\nx = a % b\n\\end{verbatim}\n"
            "\\verb|50% off { |\n"
            "a & b \\\\% $unmatched\n"
            "Real math: $x = 1$. \\citealp{K2020} \\\\{c}\n"
        )
        spans = tex_extract(tex)
        self.assertIn(("math_dollar", "$x = 1$"), spans)
        self.assertIn(("reference", r"\citealp{K2020}"), spans)
        self.assertEqual(check_structure(tex), [])

        # 2. TeX prose stripping: table*, figure*, \section[short]{Full \emph{Title}}
        tex_doc = (
            "\\documentclass{article}\\begin{document}\n"
            "\\section[Short]{Full \\emph{Title}}\n"
            "\\begin{table*} Col1 & Col2 \\\\ 1 & 2 \\\\ \\end{table*}\n"
            "Clean prose sentence with real scientific content here.\n"
            "\\end{document}\n"
        )
        cleaned = strip_tex_comments_and_code(tex_doc)
        self.assertNotIn("Col1", cleaned)
        self.assertIn("Clean prose", cleaned)

        # 3. Initials & abbreviations do not shatter sentences into staccato
        sents = split_sentences("Метод А. И. Петрова (напр. Thm. 1) работает стабильно. Второй вывод ясен.")
        self.assertEqual(len(sents), 2)

        # 4. Unicode EN word tokenization keeps diacritics and contractions intact
        self.assertEqual(
            UNICODE_WORD_RE.findall("Müller's method doesn't fail on naïve inputs."),
            ["Müller's", "method", "doesn't", "fail", "on", "naïve", "inputs"],
        )

        # 5. Extended Fact Lock catches scientific notation, signed %, N=, Table ref, author-year, quantifiers
        f1 = extract_facts("Error -4.5% (2.8e-4), N = 150, see Table 2 and (Smith et al., 2020). There exists a uniform bound.", lang="en")
        f2 = extract_facts("Error +4.5% (2.8e-2), N = 500, see Table 9 and (Jones et al., 2020). For all maps.", lang="en")
        self.assertNotEqual(f1["percents"], f2["percents"])
        self.assertNotEqual(f1["sci_nums"], f2["sci_nums"])
        self.assertNotEqual(f1["sample_sizes"], f2["sample_sizes"])
        self.assertNotEqual(f1["cross_refs"], f2["cross_refs"])
        self.assertNotEqual(f1["author_years"], f2["author_years"])
        self.assertNotEqual(f1["qualifiers"], f2["qualifiers"])

        # 6. Overlong single paragraph splits on sentence boundaries in make_chunks
        long_para = " ".join(f"Sentence number {i} has several ordinary words for testing chunking." for i in range(40))
        chunks = make_chunks([long_para], target_chars=600)
        self.assertGreaterEqual(len(chunks), 3)
        self.assertTrue(all(len(c) <= 650 for c in chunks))

    def test_docx_patch_mattr_json_strict_and_mini_conclusions(self) -> None:
        import json
        sys.path.insert(0, str(SCRIPTS))
        from audit_common import compute_mattr, count_forced_triads, count_mini_conclusions

        # MATTR, triads, mini-conclusions
        self.assertGreater(compute_mattr("alpha beta gamma delta epsilon zeta eta theta iota kappa"), 0.99)
        self.assertEqual(count_forced_triads("We improve accuracy, speed, and reliability.", lang="en"), 1)
        self.assertEqual(count_forced_triads("Мы улучшаем точность, скорость и надёжность."), 1)
        self.assertEqual(count_mini_conclusions(["First claim here. Overall, this is great."], lang="en"), 1)
        self.assertEqual(count_mini_conclusions(["Первый тезис. В итоге результат подтверждён."], lang="ru"), 1)

        # --json and --strict exit codes
        r_json = run_script("audit_style_en.py", "--input", str(EXAMPLES / "en_after.txt"), "--json")
        self.assertEqual(r_json.returncode, 0, r_json.stderr)
        data = json.loads(r_json.stdout)
        self.assertEqual(data["files"][0]["metrics"]["cleanliness"], 100)
        r_strict_fail = run_script("audit_style_en.py", "--input", str(EXAMPLES / "en_before.txt"), "--strict")
        self.assertEqual(r_strict_fail.returncode, 1)
        r_strict_ok = run_script("audit_style_en.py", "--input", str(EXAMPLES / "en_after.txt"), "--strict")
        self.assertEqual(r_strict_ok.returncode, 0)

        # docx_patch extract + apply preserves m:oMath and strips python-docx metadata
        doc_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">
  <w:body>
    <w:p><w:r><w:t>Old plain paragraph.</w:t></w:r></w:p>
    <w:p><w:r><w:t>Keep math: </w:t></w:r><m:oMath><m:r><m:t>x=1</m:t></m:r></m:oMath></w:p>
  </w:body>
</w:document>"""
        core_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties">
  <dc:description xmlns:dc="http://purl.org/dc/elements/1.1/">generated by python-docx</dc:description>
</cp:coreProperties>"""
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "orig.docx"
            ext = Path(td) / "paras.json"
            pat = Path(td) / "patch.json"
            dst = Path(td) / "edited.docx"
            with zipfile.ZipFile(src, "w") as z:
                z.writestr("word/document.xml", doc_xml)
                z.writestr("docProps/core.xml", core_xml)

            r_ext = run_script("docx_patch.py", "extract", "--input", str(src), "--out", str(ext))
            self.assertEqual(r_ext.returncode, 0, r_ext.stdout + r_ext.stderr)
            items = json.loads(ext.read_text(encoding="utf-8"))
            self.assertTrue(items[0]["editable"])
            self.assertFalse(items[1]["editable"])

            pat.write_text(json.dumps({"0": "New clean paragraph.", "1": "SHOULD BE SKIPPED"}), encoding="utf-8")
            r_app = run_script("docx_patch.py", "apply", "--input", str(src), "--patch", str(pat), "--out", str(dst))
            self.assertEqual(r_app.returncode, 0, r_app.stdout + r_app.stderr)
            self.assertIn("has_math", r_app.stdout)

            r_chk = run_script("check_docx_preservation.py", "--before", str(src), "--after", str(dst))
            self.assertEqual(r_chk.returncode, 0, r_chk.stdout + r_chk.stderr)
            self.assertNotIn("python-docx", r_chk.stdout)

    def test_round2_audit_fixes(self) -> None:
        import json
        sys.path.insert(0, str(SCRIPTS))
        from audit_common import (
            _compute_lastde_mde,
            compute_mattr,
            extract_docx_sections,
            extract_facts,
            extract_qualifiers,
            extract_tex_citations,
            find_homoglyphs,
            split_sentences,
            strip_tex_for_prose,
        )
        from check_latex_preservation import check_structure, extract as tex_extract, find_colored_headings_or_boxes

        # 1. docx_patch: mc:Ignorable w15 preserved, no-op keeps mixed rPr, protected elements, inp==out refused
        word_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"
            xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"
            xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml"
            xmlns:w15="http://schemas.microsoft.com/office/word/2012/wordml"
            xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
            mc:Ignorable="w14 w15">
  <w:body>
    <w:p w14:paraId="00000001"><w:r><w:rPr><w:b/></w:rPr><w:t>Theorem 1. </w:t></w:r><w:r><w:t>Let x be positive.</w:t></w:r></w:p>
    <w:p><w:r><w:t>Plain old text.</w:t></w:r></w:p>
    <w:p><w:hyperlink r:id="rId1"><w:r><w:t>Click link</w:t></w:r></w:hyperlink></w:p>
    <w:p><w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>2</w:t></w:r></w:p>
    <w:sdt><w:sdtContent><w:p><w:r><w:t>Zotero block</w:t></w:r></w:p></w:sdtContent></w:sdt>
    <w:p><w:r><w:t>See</w:t></w:r><w:r><w:tab/></w:r><w:r><w:t>here</w:t></w:r></w:p>
  </w:body>
</w:document>"""
        core_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties">
  <dc:description xmlns:dc="http://purl.org/dc/elements/1.1/">Generated by PYTHON-DOCX</dc:description>
</cp:coreProperties>"""
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "word.docx"
            ext = Path(td) / "ext.json"
            pat = Path(td) / "pat.json"
            dst = Path(td) / "out.docx"
            with zipfile.ZipFile(src, "w") as z:
                z.writestr("word/document.xml", word_xml)
                z.writestr("docProps/core.xml", core_xml)

            r_ext = run_script("docx_patch.py", "extract", "--input", str(src), "--out", str(ext))
            self.assertEqual(r_ext.returncode, 0, r_ext.stderr)
            items = json.loads(ext.read_text(encoding="utf-8"))
            self.assertFalse(items[0]["editable"])  # mixed_rpr
            self.assertTrue(items[1]["editable"])
            self.assertFalse(items[2]["editable"])  # has_hyperlink
            self.assertFalse(items[3]["editable"])  # has_vert_align
            self.assertFalse(items[4]["editable"])  # in_sdt
            self.assertFalse(items[5]["editable"])  # has_break_or_tab

            # Passing extract output with only item[1] edited leaves item[0] untouched
            items[1]["text"] = "Plain updated text."
            pat.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
            r_same = run_script("docx_patch.py", "apply", "--input", str(src), "--patch", str(pat), "--out", str(src))
            self.assertEqual(r_same.returncode, 2)

            r_app = run_script("docx_patch.py", "apply", "--input", str(src), "--patch", str(pat), "--out", str(dst))
            self.assertEqual(r_app.returncode, 0, r_app.stdout + r_app.stderr)
            self.assertIn("unchanged", r_app.stdout)
            with zipfile.ZipFile(dst) as z:
                out_xml = z.read("word/document.xml").decode("utf-8")
                out_core = z.read("docProps/core.xml").decode("utf-8")
            self.assertIn('xmlns:w15="http://schemas.microsoft.com/office/word/2012/wordml"', out_xml)
            self.assertIn('mc:Ignorable="w14 w15"', out_xml)
            self.assertNotIn("python-docx", out_core.lower())
            self.assertIn("Plain updated text.", out_xml)
            self.assertIn("Theorem 1. ", out_xml)

            # Bad newline in patch is skipped safely
            bad_pat = Path(td) / "bad.json"
            bad_dst = Path(td) / "bad_out.docx"
            bad_pat.write_text(json.dumps({"1": "Line1\nLine2"}), encoding="utf-8")
            r_bad = run_script("docx_patch.py", "apply", "--input", str(src), "--patch", str(bad_pat), "--out", str(bad_dst))
            self.assertEqual(r_bad.returncode, 0)
            self.assertIn("invalid XML control char", r_bad.stdout)

        # 2. TeX inline unescaping + cite/ref stripping + comment env exclusion
        tex_raw = (
            r"\begin{document}\section{Intro}"
            r"Error is 12.5\% and -3.2\,\% at 15\,ms and 4.5\,m/s \cite{Smith_2020} and \ref{fig:3.1}. "
            r"\begin{comment}\cite{Commented2019}\end{comment}"
            r"\section{Список литературы}Author --- 2020. \end{document}"
        )
        secs = strip_tex_for_prose(tex_raw)
        prose = secs[0].paragraphs[0]
        self.assertNotIn("Smith_2020", prose)
        self.assertNotIn("fig:3.1", prose)
        facts = extract_facts(prose, lang="en", raw_tex=tex_raw)
        self.assertIn("12.5%", facts["percents"])
        self.assertIn("-3.2%", facts["percents"])
        self.assertIn("15 ms", facts["units"])
        self.assertIn("4.5 m/s", facts["units"])
        self.assertNotIn("3.1", facts["decimals"])
        self.assertEqual(extract_tex_citations(tex_raw), {"Smith_2020"})

        # TeX bibliography --- does NOT fail --strict
        with tempfile.TemporaryDirectory() as td:
            tf = Path(td) / "bib.tex"
            tf.write_text(
                "\\begin{document}\n\\section{Введение}\nЭтот текст описывает результаты эксперимента без штампов и без длинного тире.\n\n"
                "\\section{Список литературы}\nИванов И. --- Работа по теме, 2021.\n\\end{document}\n",
                encoding="utf-8",
            )
            r_tex = run_script("audit_style_ru.py", "--input", str(tf), "--strict")
            self.assertEqual(r_tex.returncode, 0, r_tex.stdout + r_tex.stderr)

        # 3. DOCX <w:tab/> TOC + STOP_HEADINGS before start + mc:AlternateContent deduplication
        docx_toc_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"
            xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006">
  <w:body>
    <w:p><w:r><w:t>Оглавление</w:t></w:r></w:p>
    <w:p><w:r><w:t>Список литературы</w:t></w:r><w:r><w:tab/></w:r><w:r><w:t>12</w:t></w:r></w:p>
    <w:p><w:r><w:t>Введение</w:t></w:r></w:p>
    <w:p><w:r><w:t>Основной абзац с достаточной длиной текста для корректного разбора в аудите.</w:t></w:r></w:p>
    <w:p><mc:AlternateContent><mc:Choice><m:oMath><m:r><m:t>x=1</m:t></m:r></m:oMath></mc:Choice><mc:Fallback><m:oMath><m:r><m:t>x=1</m:t></m:r></m:oMath></mc:Fallback></mc:AlternateContent></w:p>
    <w:p><w:r><w:t>5. Список литературы</w:t></w:r></w:p>
    <w:p><w:r><w:t>Петров И. Статья, которая не должна попадать в аудит основного текста.</w:t></w:r></w:p>
  </w:body>
</w:document>"""
        with tempfile.TemporaryDirectory() as td:
            dpath = Path(td) / "toc.docx"
            with zipfile.ZipFile(dpath, "w") as z:
                z.writestr("word/document.xml", docx_toc_xml)
            dsecs, _ = extract_docx_sections(dpath)
            joined = " ".join(p for s in dsecs for p in s.paragraphs)
            self.assertIn("Основной абзац", joined)
            self.assertNotIn("Оглавление", joined)
            self.assertNotIn("Петров И.", joined)
            # check_docx_preservation deduplicates mc:AlternateContent oMath and checks endnotes
            from check_docx_preservation import extract_docx_state
            st = extract_docx_state(dpath)
            self.assertEqual(len(st["maths_xml"]), 1)

        # 4. Endnote deletion & --strict on check_docx_preservation.py
        en_b = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>
<w:p><w:r><w:t>Text</w:t></w:r><w:r><w:endnoteReference w:id="1"/></w:r></w:p>
</w:body></w:document>"""
        en_a = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>
<w:p><w:r><w:t>Text $x^2$</w:t></w:r></w:p>
</w:body></w:document>"""
        with tempfile.TemporaryDirectory() as td:
            fb, fa = Path(td) / "b.docx", Path(td) / "a.docx"
            with zipfile.ZipFile(fb, "w") as z:
                z.writestr("word/document.xml", en_b)
            with zipfile.ZipFile(fa, "w") as z:
                z.writestr("word/document.xml", en_a)
            r_en = run_script("check_docx_preservation.py", "--before", str(fb), "--after", str(fa))
            self.assertEqual(r_en.returncode, 1)
            self.assertIn("концевые сноски", r_en.stdout)
            self.assertIn("$x", r_en.stdout)
            # --strict exits 1 on [WARN]-only (no [ERR])
            fa_warn = Path(td) / "aw.docx"
            with zipfile.ZipFile(fa_warn, "w") as z:
                z.writestr(
                    "word/document.xml",
                    en_b.replace("Text", "Text $x^2$"),
                )
            r_warn_nostrict = run_script("check_docx_preservation.py", "--before", str(fb), "--after", str(fa_warn))
            self.assertEqual(r_warn_nostrict.returncode, 0)
            r_warn_strict = run_script("check_docx_preservation.py", "--before", str(fb), "--after", str(fa_warn), "--strict")
            self.assertEqual(r_warn_strict.returncode, 1)

        # 5. Markdown fenced code skipped + bold_leads + empty file strict + --json schema
        with tempfile.TemporaryDirectory() as td:
            mdf = Path(td) / "note.md"
            mdf.write_text(
                "Clean intro sentence with ordinary academic phrasing.\n\n"
                "```python\n# delve tapestry showcase — $x$\nx = 1\n```\n",
                encoding="utf-8",
            )
            r_md = run_script("audit_style_en.py", "--input", str(mdf), "--json")
            self.assertEqual(r_md.returncode, 0, r_md.stderr)
            md_data = json.loads(r_md.stdout)
            self.assertEqual(md_data["files"][0]["metrics"]["cleanliness"], 100)

            empty = Path(td) / "empty.txt"
            empty.write_text("", encoding="utf-8")
            r_emp = run_script("audit_style_en.py", "--input", str(empty), "--strict", "--json")
            self.assertEqual(r_emp.returncode, 1)
            self.assertEqual(json.loads(r_emp.stdout)["files"][0]["metrics"]["cleanliness"], 0)

            bld = Path(td) / "bold.md"
            bld.write_text(
                "- **Speed:** runs very fast on modern CPUs today.\n"
                "- **Memory:** uses little RAM during normal audits.\n"
                "- **Safety:** checks formulas before writing files.\n",
                encoding="utf-8",
            )
            r_bld = run_script("audit_style_en.py", "--input", str(bld), "--json")
            bld_data = json.loads(r_bld.stdout)
            self.assertIn("bold-lead-list", bld_data["files"][0]["metrics"]["cliche_totals"])

        # 6. check_latex_preservation: % \begin{verbatim}, comment env, \verb, REF_COMMANDS*, COLORED_STYLE_RE[short]
        tex_tricky = "% \\begin{verbatim}\n% $leaked$\n\\begin{verbatim}\nreal % code\n\\end{verbatim}\n\\begin{comment}\n$ignored$ {\n\\end{comment}\n\\verb|keep_me| \\citet*{A} \\include{ch1} \\section[Short]{\\textcolor{blue}{Title}}\n"
        ext_tricky = tex_extract(tex_tricky)
        kinds_vals = [f"{k}:{v}" for k, v in ext_tricky]
        self.assertFalse(any("$leaked$" in x or "$ignored$" in x for x in kinds_vals))
        self.assertTrue(any(x == "inline_verb:\\verb|keep_me|" for x in kinds_vals))
        self.assertTrue(any("citet*" in x for x in kinds_vals))
        self.assertTrue(any("include{ch1}" in x for x in kinds_vals))
        self.assertEqual(check_structure(tex_tricky), [])
        self.assertTrue(find_colored_headings_or_boxes(tex_tricky))

        # 7. split_sentences, MATTR, signed Fact Lock, cross-refs, author-year, qualifiers, 2-char homoglyphs, Lastde
        self.assertEqual(len(split_sentences("Петров А. И. показал результат. Второй тезис ясен.")), 2)
        self.assertEqual(len(split_sentences('"Это утверждение верно." Следующая фраза идёт дальше.')), 2)
        self.assertAlmostEqual(compute_mattr("alpha beta 12.5 99.1 alpha"), 2.0 / 3.0, places=5)
        f_r2 = extract_facts(
            "Delta -0.45, -2.8e-4, -10 °C, 1,200 rows, в таблице 2 и Eq. (4), [1; 2], [3, с. 15], "
            "Smith et al. (2020), (see Jones, 2021; Müller et al., 2022).",
            lang="en",
        )
        self.assertIn("-0.45", f_r2["decimals"])
        self.assertNotIn("1.200", f_r2["decimals"])
        self.assertIn("-2.8e-4", f_r2["sci_nums"])
        self.assertIn("-10 °C", f_r2["units"])
        self.assertIn("table 2", f_r2["cross_refs"])
        self.assertIn("eq 4", f_r2["cross_refs"])
        self.assertTrue({"1", "2", "3"}.issubset(f_r2["citations"]))
        self.assertEqual(len(f_r2["author_years"]), 3)
        q_ru = extract_qualifiers("Это необходимое и достаточное условие.", lang="ru")
        self.assertEqual(q_ru.get("необходимое и достаточное"), 1)
        self.assertNotIn("достаточн*", q_ru)
        q_en = extract_qualifiers("Necessary and sufficient condition, if and only if x > 0.", lang="en")
        self.assertEqual(q_en.get("necessary and sufficient"), 1)
        self.assertNotIn("sufficient condition", q_en)
        self.assertNotIn("only", q_en)
        self.assertIn("нa", find_homoglyphs("нa сайте"))
        self.assertLess(_compute_lastde_mde([-1.0, -3.5, -0.4, -2.2, -4.1, -0.9, -2.8, -1.6] * 5), 0.0)

    def test_round3_audit_fixes(self) -> None:
        import json
        sys.path.insert(0, str(SCRIPTS))
        from audit_common import (
            extract_docx_sections,
            extract_tex_citations,
            is_section_heading,
            make_chunks,
            strip_tex_for_prose,
        )
        from check_docx_preservation import extract_docx_state
        from check_latex_preservation import extract as tex_extract

        # 1. make_chunks preserves terminal punctuation on overlong paragraphs
        long_p = " ".join(["Первое предложение описывает метод (табл. 1)."] * 30)
        chunks = make_chunks([long_p], target_chars=600)
        self.assertGreaterEqual(len(chunks), 3)
        joined = " ".join(chunks)
        self.assertEqual(joined.count("."), long_p.count("."))

        # 2. TeX trailing % after \end{comment}/\end{verbatim} and % \begin{verbatim} before live prose
        tricky_tex = (
            "\\begin{comment}\nignored\n\\end{comment} % $leak1$\n"
            "\\begin{verbatim}\ncode\n\\end{verbatim} % $leak2$\n"
            "\\begin{comment}one\\end{comment} % $leak3$\n"
            "\\begin{verbatim}one\\end{verbatim} % $leak4$\n"
        )
        self.assertFalse(any("$leak" in v for _, v in tex_extract(tricky_tex)))
        commented_verb = (
            "\\begin{document}\n\\section{Intro}\n"
            "% \\begin{verbatim}\n"
            "Живой научный абзац с цитатой \\cite{Real2024} и достаточной длиной текста.\n\n"
            "\\begin{verbatim}\ncode line\n\\end{verbatim}\n\\end{document}\n"
        )
        secs_cv = strip_tex_for_prose(commented_verb)
        self.assertTrue(any("Живой научный абзац" in p for s in secs_cv for p in s.paragraphs))
        self.assertEqual(extract_tex_citations(commented_verb), {"Real2024"})

        # 3. find_invisible skips UTF-8 BOM, TeX comments, and references
        with tempfile.TemporaryDirectory() as td:
            tf = Path(td) / "bom.tex"
            tf.write_text(
                "\ufeff\\begin{document}\n\\section{Intro}\n"
                "Clean academic prose without invisible characters or clichés here. % \u200b\n\n"
                "\\section{References}\nAuthor\u00adName 2024.\n\\end{document}\n",
                encoding="utf-8",
            )
            r_bom = run_script("audit_style_en.py", "--input", str(tf), "--strict", "--json")
            self.assertEqual(r_bom.returncode, 0, r_bom.stdout + r_bom.stderr)
            self.assertEqual(json.loads(r_bom.stdout)["files"][0]["metrics"]["hygiene"]["invisible"], {})

        # 4. DOCX styles.xml (numeric styleId, outlineLvl 0..8 vs 9, title exclusion), author header, List of References, captions
        styles_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:style w:type="paragraph" w:styleId="1"><w:name w:val="heading 1"/><w:pPr><w:outlineLvl w:val="0"/></w:pPr></w:style>
  <w:style w:type="paragraph" w:styleId="t1"><w:name w:val="Title"/><w:pPr><w:outlineLvl w:val="0"/></w:pPr></w:style>
  <w:style w:type="paragraph" w:styleId="toc1"><w:name w:val="TOC Heading"/><w:pPr><w:outlineLvl w:val="9"/></w:pPr></w:style>
</w:styles>"""
        doc_s_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">
  <w:body>
    <w:p><w:pPr><w:pStyle w:val="t1"/></w:pPr><w:r><w:t>Paper Title Here</w:t></w:r></w:p>
    <w:p><w:r><w:t>1 student, a.b@example.edu, https://orcid.org/0000-0001-2345-6789</w:t></w:r></w:p>
    <w:p><w:pPr><w:pStyle w:val="toc1"/></w:pPr><w:r><w:t>Contents</w:t></w:r></w:p>
    <w:p><w:pPr><w:pStyle w:val="1"/></w:pPr><w:r><w:t>Custom Data Section</w:t></w:r></w:p>
    <w:p><w:r><w:t>This paragraph explains the dataset structure with enough words for analysis.</w:t></w:r></w:p>
    <w:p><w:r><w:t>Рис.1. Подпись рисунка без пробела после точки.</w:t></w:r></w:p>
    <w:p><w:r><w:t>Table A1. Appendix table caption that should be skipped.</w:t></w:r></w:p>
    <w:p><w:pPr><w:pStyle w:val="1"/></w:pPr><w:r><w:t>List of References</w:t></w:r></w:p>
    <w:p><w:r><w:t>[1] Reference entry that must never enter prose audit.</w:t></w:r></w:p>
  </w:body>
</w:document>"""
        with tempfile.TemporaryDirectory() as td:
            sp = Path(td) / "styled.docx"
            with zipfile.ZipFile(sp, "w") as z:
                z.writestr("word/styles.xml", styles_xml)
                z.writestr("word/document.xml", doc_s_xml)
            secs_s, _ = extract_docx_sections(sp)
            self.assertEqual([s.title for s in secs_s], ["Custom Data Section"])
            joined_s = " ".join(p for s in secs_s for p in s.paragraphs)
            self.assertNotIn("orcid", joined_s)
            self.assertNotIn("Рис.1", joined_s)
            self.assertNotIn("Table A1", joined_s)
            self.assertNotIn("Reference entry", joined_s)
        self.assertFalse(is_section_heading("1. Разработана методика."))
        self.assertFalse(is_section_heading("10 лет назад метод не работал"))
        self.assertTrue(is_section_heading("Результаты и обсуждение"))

        # 5. check_docx_preservation: <w:br/> no false homoglyph, txbxContent no double count, gray borders allowed
        txbx_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:tbl><w:tblPr><w:tblBorders>
      <w:top w:val="single" w:color="D9D9D9"/><w:bottom w:val="single" w:color="B8B8B8"/>
    </w:tblBorders></w:tblPr><w:tr><w:tc><w:p>
      <w:r><w:rPr><w:color w:val="292929"/></w:rPr><w:t>Шум гаммы</w:t><w:br/><w:t>s = 0,4</w:t></w:r>
    </w:p></w:tc></w:tr></w:tbl>
    <w:p><w:r><w:t>Outer </w:t></w:r><w:drawing><w:txbxContent><w:p><w:r><w:t>Box — text</w:t></w:r></w:p></w:txbxContent></w:drawing></w:p>
  </w:body>
</w:document>"""
        with tempfile.TemporaryDirectory() as td:
            tp = Path(td) / "txbx.docx"
            with zipfile.ZipFile(tp, "w") as z:
                z.writestr("word/document.xml", txbx_xml)
            st = extract_docx_state(tp)
            self.assertEqual(st["hygiene"]["homoglyphs"], [])
            self.assertEqual(st["hygiene"]["colored_tables"], [])
            self.assertEqual(st["hygiene"]["em_dashes"], 1)

        # 6. docx_patch: empty bold rPr ignored, nested default xmlns not hoisted, smartTag protected
        edge_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:r><w:rPr><w:b/></w:rPr></w:r><w:r><w:t>Normal text.</w:t></w:r></w:p>
    <w:p><w:r><w:t>Before </w:t></w:r><w:smartTag><w:r><w:t>2024</w:t></w:r></w:smartTag></w:p>
    <w:p><w:r><w:t>Plain</w:t></w:r><svg xmlns="http://www.w3.org/2000/svg"/></w:p>
  </w:body>
</w:document>"""
        with tempfile.TemporaryDirectory() as td:
            es = Path(td) / "edge.docx"
            ee = Path(td) / "edge.json"
            ep = Path(td) / "edge_pat.json"
            eo = Path(td) / "edge_out.docx"
            with zipfile.ZipFile(es, "w") as z:
                z.writestr("word/document.xml", edge_xml)
            run_script("docx_patch.py", "extract", "--input", str(es), "--out", str(ee))
            items = json.loads(ee.read_text(encoding="utf-8"))
            self.assertTrue(items[0]["editable"])
            self.assertFalse(items[1]["editable"])  # w:smartTag
            self.assertFalse(items[2]["editable"])  # nested svg
            ep.write_text(json.dumps({"0": "Updated normal.", "1": "SKIP"}), encoding="utf-8")
            run_script("docx_patch.py", "apply", "--input", str(es), "--patch", str(ep), "--out", str(eo))
            with zipfile.ZipFile(eo) as z:
                ox = z.read("word/document.xml").decode("utf-8")
            self.assertIn("Updated normal.", ox)
            self.assertNotIn("<w:b/", ox)
            self.assertNotIn("<w:b ", ox)
            self.assertNotIn('xmlns="http://www.w3.org/2000/svg"', ox[:ox.find(">", ox.find("<w:document")) + 1])

    def test_round4_audit_fixes(self) -> None:
        import xml.etree.ElementTree as ET
        sys.path.insert(0, str(SCRIPTS))
        from audit_common import (
            _CAPTION_LINE_RE,
            _is_author_header,
            _is_docx_heading,
            _split_sentences_preserve_punct,
            extract_docx_element_text,
            find_homoglyphs,
            is_section_heading,
            load_document,
        )

        # 1. _CAPTION_LINE_RE distinguishes real prose (incl. ranges) from captions (incl. 1a:)
        for prose_ln in (
            "Table 1 summarizes the results across five wells.",
            "Figure 2 illustrates the ablation curves.",
            "Таблица 3 содержит итоговые оценки.",
            "Рис. 2 показывает рост ошибки.",
            "Table 1.2 shows the baseline score.",
            "Рис. 1–3 показывают устойчивость решения.",
            "Table 1-2 compare baseline and proposed methods.",
        ):
            self.assertIsNone(_CAPTION_LINE_RE.match(prose_ln), prose_ln)
        for cap_ln in (
            "Рис.1. Подпись рисунка без пробела.",
            "Рис. 1 — 2D-карта распределения.",
            "Table A1. Appendix caption.",
            "Figure 1a: Distribution of residuals.",
            "Table 2",
        ):
            self.assertIsNotNone(_CAPTION_LINE_RE.match(cap_ln), cap_ln)

        # 2. _split_sentences_preserve_punct keeps exact offsets on double spaces & multi-dot abbreviations
        s_ds = _split_sentences_preserve_punct(
            "А.  И. Петров показал новый результат. Второе предложение тоже важное. Третье предложение завершает абзац."
        )
        self.assertEqual(len(s_ds), 3)
        self.assertTrue(s_ds[-1].endswith("абзац."))
        s_te = _split_sentences_preserve_punct(
            "Это, т. е. описанный выше метод, работает стабильно. Второе предложение идёт дальше."
        )
        self.assertEqual(len(s_te), 2)

        # 3. extract_docx_element_text separates OMML sub/sup/frac and skips drawing/txbxContent
        p_omml = ET.fromstring(
            '<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
            'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
            '<w:r><w:t>Максимальная мощность </w:t></w:r>'
            '<m:oMath><m:sSub><m:e><m:r><m:t>P</m:t></m:r></m:e><m:sub><m:r><m:t>макс</m:t></m:r></m:sub></m:sSub>'
            '<m:f><m:num><m:r><m:t>Q</m:t></m:r></m:num><m:den><m:r><m:t>ср</m:t></m:r></m:den></m:f></m:oMath>'
            '<w:r><w:t> и архитектура модели</w:t></w:r>'
            '<w:r><w:drawing><w:txbxContent><w:p><w:r><w:t>InputLayer</w:t></w:r></w:p></w:txbxContent></w:drawing></w:r>'
            '</w:p>'
        )
        ext_txt = extract_docx_element_text(p_omml)
        self.assertEqual(find_homoglyphs(ext_txt), [])
        self.assertNotIn("InputLayer", ext_txt)
        self.assertNotRegex(ext_txt, r" {2,}")
        p_inline = ET.fromstring(
            '<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
            'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
            '<w:r><w:t>Значение </w:t></w:r><m:oMath><m:r><m:t>x</m:t></m:r></m:oMath>'
            '<w:r><w:t> равно пяти.</w:t></w:r></w:p>'
        )
        self.assertEqual(extract_docx_element_text(p_inline, include_math=False), "Значение равно пяти.")
        p_punct = ET.fromstring(
            '<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
            'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
            '<w:r><w:t>где </w:t></w:r><m:oMath><m:r><m:t>x</m:t></m:r></m:oMath>'
            '<w:r><w:t>, а также</w:t></w:r></w:p>'
        )
        self.assertEqual(extract_docx_element_text(p_punct, include_math=True), "где x, а также")
        # Empty/whitespace OMML & edge-spaced <m:t> produce no synthetic double spaces
        for bad_xml in (
            '<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"><w:r><w:t>a </w:t></w:r><m:oMath/><w:r><w:t> b</w:t></w:r></w:p>',
            '<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"><w:r><w:t>a </w:t></w:r><m:oMath><m:r><m:t> </m:t></m:r></m:oMath><w:r><w:t> b</w:t></w:r></w:p>',
            '<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"><w:r><w:t>a </w:t></w:r><m:oMath><m:r><m:t> x </m:t></m:r></m:oMath><w:r><w:t> b</w:t></w:r></w:p>',
        ):
            self.assertNotRegex(extract_docx_element_text(ET.fromstring(bad_xml)), r" {2,}")
        # Round 7 regression cases: glue before OMML, whitespace-only OMML, multi-space runs, parentheses, oMathPara siblings
        ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"'
        self.assertEqual(
            extract_docx_element_text(ET.fromstring(f'<w:p {ns}><w:r><w:t>Значение</w:t></w:r><m:oMath><m:r><m:t>x</m:t></m:r></m:oMath><w:r><w:t>равно</w:t></w:r></w:p>')),
            "Значение x равно",
        )
        self.assertEqual(
            extract_docx_element_text(ET.fromstring(f'<w:p {ns}><w:r><w:t>Значение</w:t></w:r><m:oMath><m:r><m:t> x </m:t></m:r></m:oMath><w:r><w:t>равно</w:t></w:r></w:p>')),
            "Значение x равно",
        )
        self.assertEqual(
            extract_docx_element_text(ET.fromstring(f'<w:p {ns}><m:oMathPara><m:oMath><m:r><m:t>x=1</m:t></m:r></m:oMath><m:oMath><m:r><m:t>y=2</m:t></m:r></m:oMath></m:oMathPara></w:p>')),
            "x=1 y=2",
        )
        self.assertEqual(
            extract_docx_element_text(ET.fromstring(f'<w:p {ns}><w:r><w:t>слово</w:t></w:r><m:oMath><m:r><m:t> </m:t></m:r></m:oMath><w:r><w:t>дальше</w:t></w:r></w:p>')),
            "слово дальше",
        )
        self.assertEqual(
            extract_docx_element_text(ET.fromstring(f'<w:p {ns}><w:r><w:t>a </w:t></w:r><m:oMath><m:r><m:t> </m:t></m:r><m:r><m:t> </m:t></m:r><m:r><m:t>x</m:t></m:r></m:oMath><w:r><w:t> b</w:t></w:r></w:p>')),
            "a x b",
        )
        self.assertEqual(
            extract_docx_element_text(ET.fromstring(f'<w:p {ns}><w:r><w:t>метод (</w:t></w:r><m:oMath><m:r><m:t>x</m:t></m:r></m:oMath><w:r><w:t>)</w:t></w:r></w:p>')),
            "метод (x)",
        )
        # USD amounts and adjacent $ENV/$VAR tokens must NOT trigger LATEX_LEAK_RE
        from audit_common import LATEX_LEAK_RE
        for clean_usd in (
            "Runs cost $500 and total stayed below $1200, or from $50 to $100.",
            "price is $USD or $10",
            "Prices are listed in $USD and $EUR.",
            "Set $CUDA_VISIBLE_DEVICES and $HF_HOME in the environment.",
            "In Excel, $A$1 and $B$2 are absolute cell references.",
            "Path is $HOME/$USER/bin and $HOME/${USER}/bin.",
            "Use $Basic ($10) or $USD ($-10) or $PATH:$HOME.",
            "Price $USD,$-5",
        ):
            self.assertEqual(LATEX_LEAK_RE.findall(clean_usd), [], clean_usd)
        for bad_tex_leak in (
            "$x$", "$a$", "$x^2$", "$2^n$", "$2^{n}$", "$2^{10}$",
            "$10^{-4}$", "$1_{A}$", "$n$-th", "($10^{-4}$)",
            "costs $500 and $x$", "costs $500 and $10^{-4}$",
            "$p < 0.05$", "$R^2 = 0.95$", "$\\alpha here", "$$x$$",
        ):
            self.assertTrue(LATEX_LEAK_RE.search(bad_tex_leak), bad_tex_leak)
        # Separate space run after skipped math resets skipped_math
        p_sep = ET.fromstring(
            '<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
            'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
            '<w:r><w:t>где </w:t></w:r><m:oMath><m:r><m:t>x</m:t></m:r></m:oMath>'
            '<w:r><w:t> </w:t></w:r><w:r><w:t> равно</w:t></w:r></w:p>'
        )
        self.assertEqual(extract_docx_element_text(p_sep, include_math=False), "где  равно")

        # 4. UTF-8 BOM handled in .md, .txt, standalone .tex, and docx_patch.py patch.json
        with tempfile.TemporaryDirectory() as td:
            md_bom = Path(td) / "bom.md"
            md_bom.write_bytes("\ufeff# Introduction\n\nClean academic paragraph without invisible markers.\n".encode("utf-8"))
            secs_md, _ = load_document(md_bom)[:2]
            self.assertEqual(secs_md[0].title, "Introduction")

            tex_bom = Path(td) / "ch1.tex"
            tex_bom.write_bytes("\ufeffClean standalone chapter text without document wrapper or clichés.\n".encode("utf-8"))
            r_tb = run_script("audit_style_en.py", "--input", str(tex_bom), "--strict", "--json")
            self.assertEqual(r_tb.returncode, 0, r_tb.stdout + r_tb.stderr)

            txt_bom = Path(td) / "note.txt"
            txt_bom.write_bytes("\ufeffClean academic paragraph without invisible markers.\n".encode("utf-8"))
            r_xb = run_script("audit_style_en.py", "--input", str(txt_bom), "--strict", "--json")
            self.assertEqual(r_xb.returncode, 0, r_xb.stdout + r_xb.stderr)

            src_d = Path(td) / "src.docx"
            dst_d = Path(td) / "dst.docx"
            pat_bom = Path(td) / "patch_bom.json"
            with zipfile.ZipFile(src_d, "w") as z:
                z.writestr(
                    "word/document.xml",
                    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                    '<w:body><w:p><w:r><w:t>Old</w:t></m:t></w:r></w:p></w:body></w:document>'.replace("</m:t>", ""),
                )
            pat_bom.write_bytes('\ufeff{"0": "New"}'.encode("utf-8"))
            r_pb = run_script("docx_patch.py", "apply", "--input", str(src_d), "--patch", str(pat_bom), "--out", str(dst_d))
            self.assertEqual(r_pb.returncode, 0, r_pb.stdout + r_pb.stderr)

        # 5. Heading edge cases
        self.assertTrue(is_section_heading("# Introduction."))
        self.assertTrue(is_section_heading("Глава 1 Обзор литературы"))
        self.assertTrue(is_section_heading("Глава 1. Обзор литературы"))
        self.assertTrue(is_section_heading("ГЛАВА 2. МЕТОДЫ ИССЛЕДОВАНИЯ"))
        self.assertTrue(is_section_heading("Chapter 1 Introduction"))
        self.assertTrue(is_section_heading("Chapter 2: Background"))
        self.assertTrue(is_section_heading("Section 3.1 Experimental Setup"))
        self.assertTrue(is_section_heading("Section 3.1.2 Setup"))
        self.assertTrue(is_section_heading("Глава 1.2.3 Подробности"))
        self.assertFalse(is_section_heading("глава 1 обзор с маленькой"))
        self.assertFalse(is_section_heading("#include <QString>"))
        self.assertFalse(is_section_heading("#pragma once"))
        self.assertFalse(is_section_heading("#1. First item."))
        self.assertFalse(is_section_heading("2024 Annual Report"))
        self.assertFalse(is_section_heading("150 Patients Enrolled"))
        self.assertTrue(_is_docx_heading("Protocol Section", "protocol", 0))
        self.assertTrue(_is_author_header("Subtitle", "подзаголовок"))

    def test_pr2_review_fixes_canonical_refs_patterns_and_headings_hygiene(self) -> None:
        sys.path.insert(0, str(SCRIPTS))
        from audit_common import extract_facts

        # 1. Cross-refs canonicalize Russian cases & EN abbreviations so rephrasing does not fail --strict
        self.assertEqual(
            extract_facts("Как показано в таблице 1 и на рисунке 2.", lang="ru")["cross_refs"],
            extract_facts("По данным табл. 1 и рис. 2.", lang="ru")["cross_refs"],
        )
        self.assertEqual(
            extract_facts("Equation (2) and Table 1 show the bound.", lang="en")["cross_refs"],
            extract_facts("Eq. 2 and Tab. 1 show the bound.", lang="en")["cross_refs"],
        )

        # 2. Author-year canonicalizes narrative vs parenthetical forms and skips non-author city/year parens
        self.assertEqual(
            extract_facts("Иванов (2021) показал сходимость.", lang="ru")["author_years"],
            extract_facts("Сходимость показана ранее (Иванов, 2021).", lang="ru")["author_years"],
        )
        self.assertEqual(
            extract_facts("Эксперимент провели в лаборатории (Москва, 2022).", lang="ru")["author_years"],
            set(),
        )

        # 3. Normal scientific definitions/verbs do not trigger false style penalties
        with tempfile.TemporaryDirectory() as td:
            p_ru = Path(td) / "ru_def.txt"
            p_ru.write_text("Модель представляет собой систему дифференциальных уравнений на отрезке.", encoding="utf-8")
            r_ru = run_script("audit_style_ru.py", "--input", str(p_ru), "--genre", "article")
            self.assertNotIn("избегание-связки", r_ru.stdout)

            p_en = Path(td) / "en_sci.txt"
            p_en.write_text("We utilize quantile preprocessing to enhance accuracy and facilitate convergence within this paradigm.", encoding="utf-8")
            r_en = run_script("audit_style_en.py", "--input", str(p_en), "--genre", "article")
            self.assertNotIn("ai-vocab", r_en.stdout)

            # 4. Invisible char inside a section heading is still caught
            p_hd = Path(td) / "hd_zwsp.txt"
            p_hd.write_text("ВВЕДЕНИЕ\u200b\n\nОбычный научный абзац без штампов и с достаточной длиной текста.", encoding="utf-8")
            r_hd = run_script("audit_style_ru.py", "--input", str(p_hd), "--strict")
            self.assertEqual(r_hd.returncode, 1)
            self.assertIn("ZWSP(U+200B)=1", r_hd.stdout)

            # 5. check_docx_preservation excludes thousands separators like 1,200 from decimals
            from check_docx_preservation import extract_docx_state
            d_th = Path(td) / "thousands.docx"
            with zipfile.ZipFile(d_th, "w") as z:
                z.writestr(
                    "word/document.xml",
                    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                    '<w:body><w:p><w:r><w:t>Dataset has 1,200 rows and 3.5 error.</w:t></w:r></w:p></w:body></w:document>',
                )
            st_th = extract_docx_state(d_th)
            self.assertNotIn("1.200", st_th["decimals"])
            self.assertIn("3.5", st_th["decimals"])





if __name__ == "__main__":
    unittest.main()
