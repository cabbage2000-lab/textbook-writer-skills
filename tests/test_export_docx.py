"""Markdown block boundaries in the student Word export."""

import base64
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/textbook/scripts"))
from export_docx import Book
from word_document import image_size, name


BASELINE_JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIs"
    "IxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIy"
    "MjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAACAAMDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAA"
    "AAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAk"
    "M2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKT"
    "lJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QA"
    "HwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdh"
    "cRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hp"
    "anN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk"
    "5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwDxuiiitjI//9k="
)

PROGRESSIVE_JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIs"
    "IxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIy"
    "MjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wgARCAACAAMDASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAA"
    "AAb/xAAUAQEAAAAAAAAAAAAAAAAAAAAC/9oADAMBAAIQAxAAAAGNDH//xAAUEAEAAAAAAAAAAAAAAAAAAAAA/9oA"
    "CAEBAAEFAn//xAAUEQEAAAAAAAAAAAAAAAAAAAAA/9oACAEDAQE/AX//xAAUEQEAAAAAAAAAAAAAAAAAAAAA/9oA"
    "CAECAQE/AX//xAAUEAEAAAAAAAAAAAAAAAAAAAAA/9oACAEBAAY/An//xAAUEAEAAAAAAAAAAAAAAAAAAAAA/9oA"
    "CAEBAAE/IX//2gAMAwEAAgADAAAAEAf/xAAUEQEAAAAAAAAAAAAAAAAAAAAA/9oACAEDAQE/EH//xAAUEQEAAAAA"
    "AAAAAAAAAAAAAAAA/9oACAECAQE/EH//xAAUEAEAAAAAAAAAAAAAAAAAAAAA/9oACAEBAAE/EH//2Q=="
)


class ImageStructureTest(unittest.TestCase):
    def test_complete_baseline_and_progressive_jpegs(self):
        for data in (BASELINE_JPEG, PROGRESSIVE_JPEG):
            with self.subTest(progressive=data is PROGRESSIVE_JPEG):
                self.assertEqual(image_size(data), ("jpeg", 3, 2))
                # An EOI-shaped sequence in metadata belongs to that segment.
                metadata = b"\xff\xe1\x00\x06xx\xff\xd9"
                self.assertEqual(image_size(data[:2] + metadata + data[2:]), ("jpeg", 3, 2))

    def test_truncated_jpegs_are_rejected(self):
        for data in (BASELINE_JPEG, PROGRESSIVE_JPEG):
            for cut in (2, 10, 165, len(data) - 1, len(data) - 2):
                with self.subTest(cut=cut):
                    with self.assertRaises(ValueError):
                        image_size(data[:cut])


class MarkdownBlocksTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.chapter = Path(directory.name) / "01-示例.md"
        self.book = Book([self.chapter], self.chapter.parent)

    def test_adjacent_blocks_consume_only_their_own_lines(self):
        self.chapter.write_text(
            "# 示例\n"
            "~~~~python\n~~~\n## literal\n~~~~~\n"
            "$$\nx\n$$\n"
            "| 标题 |\n|---|\n| 内容 |\n"
            "紧接表格的正文\n",
            encoding="utf-8",
        )
        self.book.blocks(self.chapter, 1)
        blocks = list(self.book.doc.body)
        self.assertEqual([block.tag for block in blocks], [
            name("w:p"), name("w:p"), name("w:p"), name("w:tbl"), name("w:p"),
        ])
        self.assertEqual([list(block.itertext()) for block in blocks], [
            ["示例"], ["~~~", "## literal"], ["x"], ["标题", "内容"], ["紧接表格的正文"],
        ])

    def test_unclosed_block_reports_the_source_location(self):
        for content, message in [
            ("~~~~\n~~~", "01-示例.md:3 缺少结束标记 ~~~~"),
            ("$$\nx\n$$$", "01-示例.md:3 缺少结束标记 $$"),
            ("<svg>\ntext", "01-示例.md 缺少 SVG 结束标记"),
        ]:
            with self.subTest(content=content):
                self.chapter.write_text("# 示例\n\n" + content, encoding="utf-8")
                with self.assertRaises(ValueError) as raised:
                    self.book.blocks(self.chapter, 1)
                self.assertEqual(str(raised.exception), message)

    def test_table_ends_before_following_blocks_containing_pipes(self):
        for following in [
            "## 绝对值 $|x|$",
            "$$|x|$$",
            "<details><summary>提示 | 线索</summary>\n正文\n</details>",
            "```python | example\ncode\n```",
            "- 范围 $|x|$",
            "> 引文 $|x|$",
        ]:
            with self.subTest(following=following):
                self.chapter.write_text(
                    "# 示例\n| 标题 | 值 |\n|---|---|\n"
                    "| $O(|V|+|E|)$ | `A|B` |\n" + following + "\n---\n后续正文",
                    encoding="utf-8",
                )
                book = Book([self.chapter], self.chapter.parent)
                book.blocks(self.chapter, 1)
                table = book.doc.body.find(name("w:tbl"))
                self.assertEqual(len(book.doc.body.findall(name("w:tbl"))), 1)
                self.assertEqual(len(table.findall(name("w:tr"))), 2)
                self.assertEqual(len(list(book.doc.body)), 4 + ("<details>" in following))
                if following.startswith("##"):
                    title = list(book.doc.body)[2]
                    self.assertEqual(
                        title.find(name("w:pPr")).find(name("w:pStyle")).get(name("w:val")),
                        "Heading2",
                    )
