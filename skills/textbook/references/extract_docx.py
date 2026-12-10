#!/usr/bin/env python3
"""Extract locatable text from a .docx file using only the Python standard library."""

import argparse
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Iterator
from pathlib import Path


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
EQUATION_NOTICE = "【⚠️ 需作者确认：原生公式未提取，请核对原 Word】"
MAX_DOCUMENT_XML_BYTES = 20 * 1024 * 1024


def paragraph_text(paragraph: ET.Element) -> str:
    """Read text in document order and mark equations that need the original."""
    parts = []
    pending = [paragraph]
    while pending:
        node = pending.pop()
        if node.tag == M + "oMath":
            # Flattening m:t would lose fractions, scripts and matrix structure.
            parts.append(EQUATION_NOTICE)
        elif node.tag == W + "t":
            parts.append(node.text or "")
        elif node.tag == W + "tab":
            parts.append("\t")
        elif node.tag in (W + "br", W + "cr"):
            parts.append("\n")
        else:
            pending.extend(reversed(node))
    return "".join(parts).strip()


def _table_lines(table: ET.Element, table_number: int) -> Iterator[str]:
    for row_number, row in enumerate(table.findall(W + "tr"), 1):
        for cell_number, cell in enumerate(row.findall(W + "tc"), 1):
            # All paragraphs under this cell share its T/R/C locator and retain their reading order.
            paragraphs = (paragraph_text(p) for p in cell.iter(W + "p"))
            value = " / ".join(text for text in paragraphs if text)
            if value:
                yield f"[T{table_number}R{row_number}C{cell_number}] {value}"


def extract_docx(path: Path) -> str:
    """Return body paragraphs and table cells with stable structural locators."""
    try:
        with zipfile.ZipFile(path) as archive:
            info = archive.getinfo("word/document.xml")
            # The XML is parsed in memory, so the limit applies to the uncompressed entry size.
            if info.file_size > MAX_DOCUMENT_XML_BYTES:
                raise ValueError("document.xml is too large to extract safely")
            root = ET.fromstring(archive.read(info))
    except (zipfile.BadZipFile, KeyError, ET.ParseError, RuntimeError) as exc:
        raise ValueError("not a readable .docx document") from exc

    body = root.find(W + "body")
    if body is None:
        raise ValueError(".docx document has no body")

    # Text boxes can contain their own paragraphs, even inside a table cell.
    # Exclude their contents before either paragraph traversal.
    for text_box in body.findall(".//" + W + "txbxContent"):
        text_box.clear()

    lines = []
    paragraph_number = 0
    table_number = 0
    # Count source positions even when empty text produces no output, so citations keep their original locators.
    for block in body:
        if block.tag == W + "p":
            paragraph_number += 1
            value = paragraph_text(block)
            if value:
                lines.append(f"[P{paragraph_number}] {value}")
        elif block.tag == W + "tbl":
            table_number += 1
            lines.extend(_table_lines(block, table_number))
    if not lines:
        raise ValueError(".docx body contains no extractable text")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="local .docx file")
    parser.add_argument("--output", type=Path, help="save extracted UTF-8 text")
    args = parser.parse_args()
    try:
        content = extract_docx(args.source)
        if EQUATION_NOTICE in content:
            print(
                f"DOCX extraction warning: {args.source} 含原生公式；"
                "请按输出中的 P/T 定位及公式缺失标记核对原 Word。",
                file=sys.stderr,
            )
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(content, encoding="utf-8")
        else:
            sys.stdout.write(content)
    except (OSError, ValueError) as exc:
        print(f"DOCX extraction failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
