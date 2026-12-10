"""DOCX extraction covers the content and locators used by source mapping."""

import sys
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "textbook" / "references"))
from extract_docx import EQUATION_NOTICE, extract_docx  # noqa: E402


# Both the body paragraph and a table cell contain a text box. Only their surrounding
# text counts toward the source locator, including the text inside the hyperlink.
DOCUMENT = """<?xml version="1.0" encoding="UTF-8"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:body>
  <w:p><w:r><w:t>矩阵</w:t><w:drawing><w:txbxContent>
    <w:p><w:r><w:t>浮动旁注</w:t></w:r></w:p></w:txbxContent></w:drawing></w:r>
    <w:hyperlink><w:r><w:t>乘法</w:t></w:r></w:hyperlink></w:p>
  <w:tbl><w:tr>
    <w:tc><w:p><w:r><w:t>行</w:t><w:pict><w:txbxContent>
      <w:p><w:r><w:t>框内旧值</w:t></w:r></w:p></w:txbxContent></w:pict></w:r></w:p></w:tc>
    <w:tc><w:p><w:r><w:t>列</w:t></w:r></w:p></w:tc>
  </w:tr></w:tbl>
  <w:p><w:r><w:t>核对</w:t></w:r><w:r><w:tab/></w:r><w:r><w:t>答案</w:t><w:br/><w:t>结束</w:t></w:r></w:p>
</w:body></w:document>"""


class ExtractDocxTest(unittest.TestCase):
    def test_equations_mark_their_original_locations_and_warn_from_cli(self):
        formula = "<m:oMath><m:f><m:num><m:r><m:t>8</m:t></m:r></m:num>" \
                  "<m:den><m:r><m:t>2</m:t></m:r></m:den></m:f></m:oMath>"
        xml = (
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
            'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"><w:body>'
            f"<w:p/><w:p><m:oMathPara>{formula}</m:oMathPara></w:p>"
            f"<w:tbl><w:tr><w:tc><w:p>{formula}</w:p></w:tc></w:tr></w:tbl>"
            f"<w:p><w:r><w:t>结果为</w:t></w:r>{formula}<w:r><w:t>，请核对。</w:t>"
            f"<w:txbxContent><w:p>{formula}</w:p></w:txbxContent></w:r></w:p>"
            "</w:body></w:document>"
        )
        expected = f"[P2] {EQUATION_NOTICE}\n[T1R1C1] {EQUATION_NOTICE}\n" \
                   f"[P3] 结果为{EQUATION_NOTICE}，请核对。\n"
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "formula.docx"
            with zipfile.ZipFile(source, "w") as archive:
                archive.writestr("word/document.xml", xml)
            self.assertEqual(extract_docx(source), expected)
            script = Path(__file__).resolve().parents[1] / "skills/textbook/references/extract_docx.py"
            output = Path(directory) / "extracted.txt"
            result = subprocess.run(
                [sys.executable, "-B", str(script), str(source), "--output", str(output)],
                capture_output=True, text=True, cwd=directory,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("原生公式", result.stderr)
            self.assertEqual(output.read_text(encoding="utf-8"), expected)

    def test_extracts_body_paragraphs_and_table_cells(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "source.docx"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("word/document.xml", DOCUMENT)
            self.assertEqual(
                extract_docx(path),
                "[P1] 矩阵乘法\n[T1R1C1] 行\n[T1R1C2] 列\n[P2] 核对\t答案\n结束\n",
            )

    def test_rejects_unreadable_docx(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "source.docx"
            path.write_text("not a docx", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "not a readable"):
                extract_docx(path)


if __name__ == "__main__":
    unittest.main()
