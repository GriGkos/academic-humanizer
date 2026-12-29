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
        self.assertEqual(strip_invisible_for_lm("a\u200bb\u202fc\ue200d"), "abcd")
        r_help_ru = run_script("audit_style_ru.py", "--help")
        r_help_en = run_script("audit_style_en.py", "--help")
        self.assertIn("--curvature", r_help_ru.stdout)
        self.assertIn("--curvature", r_help_en.stdout)
        en_keys = [k for k, _, _ in audit_style_en.DEFAULT_NEURAL_MODELS_EN]
        self.assertEqual(en_keys[:2], ["modernbert-raid", "e5-raid"])


if __name__ == "__main__":
    unittest.main()
