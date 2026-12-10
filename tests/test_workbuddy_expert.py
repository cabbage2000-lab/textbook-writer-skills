"""Exercise the real expert ZIP, including use outside the source checkout."""

import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import package_workbuddy_expert as packager


class WorkBuddyExpertTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.directory = Path(cls.temp.name)
        cls.manifest = packager.build(cls.directory / "output")
        cls.archive = cls.directory / "output" / cls.manifest["file"]
        with zipfile.ZipFile(cls.archive) as bundle:
            if bundle.testzip() is not None:
                raise AssertionError("Corrupt expert ZIP")
            cls.members = bundle.namelist()
            cls.files = {name.split("/", 1)[1]: bundle.read(name) for name in cls.members}
            bundle.extractall(cls.directory / "installed")
        cls.installed = cls.directory / "installed/textbook-writer"

    def test_archive_integrity_and_distribution_boundary(self):
        self.assertEqual(len(self.members), len(set(self.members)))
        self.assertEqual(len(self.files), self.manifest["files"])
        self.assertTrue(all(name.startswith("textbook-writer/") for name in self.members))
        self.assertFalse(any(".." in Path(name).parts for name in self.members))
        self.assertEqual(hashlib.sha256(self.archive.read_bytes()).hexdigest(), self.manifest["sha256"])
        self.assertEqual({path: hashlib.sha256(data).hexdigest() for path, data in self.files.items()},
                         self.manifest["contents"])
        self.assertEqual(self.manifest["upload_status"], "not_uploaded")
        plugin = json.loads(self.files[".codebuddy-plugin/plugin.json"])
        self.assertEqual(plugin, self.manifest["expert"])
        packager.validate_expert(plugin, self.files)
        expected = {p.as_posix() for p in packager.tracked_resources(packager.ROOT)} | {
            "agents/textbook-writer.md", "avatars/expert.png", "README.md", "LICENSE",
            ".codebuddy-plugin/plugin.json",
        }
        self.assertEqual(set(self.files), expected)
        self.assertFalse(any("__pycache__" in name or ".DS_Store" in name for name in self.files))

    def test_original_behavior_and_resource_bytes_are_preserved(self):
        for relative in packager.tracked_resources(packager.ROOT):
            original = (packager.ROOT / relative).read_bytes()
            packaged = self.files[relative.as_posix()]
            with self.subTest(path=str(relative)):
                # Market metadata changes the entry file's header. The body and all other resources must survive exactly.
                if relative.name == "SKILL.md":
                    source_header, source_body = packager.split_frontmatter(original.decode("utf-8"))
                    header, body = packager.split_frontmatter(packaged.decode("utf-8"))
                    self.assertEqual(body, source_body)
                    for key in ("name", "description", "version"):
                        self.assertEqual(header[key], source_header[key])
                    self.assertEqual(header["display_name"], source_header["displayName"])
                else:
                    self.assertEqual(packaged, original)
        self.assertEqual(self.files["LICENSE"], (packager.ROOT / "LICENSE").read_bytes())
        self.assertEqual(packager.validate_subject_profiles(self.installed / "skills"), [])

    def test_extracted_docx_script_runs_from_user_workspace(self):
        workspace = self.directory / "user-project"
        workspace.mkdir(exist_ok=True)
        document = workspace / "lecture.docx"
        text_box = ('<w:drawing><w:txbxContent><w:p><w:r><w:t>框内旁注</w:t></w:r></w:p>'
                    '</w:txbxContent></w:drawing>')
        xml = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
               'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
               f'<w:body><w:p><w:r><w:t>教材素材</w:t>{text_box}</w:r></w:p>'
               f'<w:tbl><w:tr><w:tc><w:p><w:r><w:t>数据表格</w:t>{text_box}</w:r></w:p>'
               '</w:tc></w:tr></w:tbl>'
               '<w:p><m:oMath><m:r><m:t>8</m:t></m:r></m:oMath></w:p>'
               '</w:body></w:document>')
        with zipfile.ZipFile(document, "w") as bundle:
            bundle.writestr("word/document.xml", xml)
        script = self.installed / "skills/textbook/references/extract_docx.py"
        result = subprocess.run([sys.executable, "-B", str(script), str(document)],
                                cwd=workspace, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout,
            "[P1] 教材素材\n[T1R1C1] 数据表格\n"
            "[P2] 【⚠️ 需作者确认：原生公式未提取，请核对原 Word】\n",
        )
        self.assertIn("原生公式", result.stderr)
        self.assertFalse((workspace / ".progress.json").exists())
        for name, content in self.files.items():
            self.assertEqual((self.installed / name).read_bytes(), content)

    def test_export_student_word_from_installed_suite(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory).resolve()
            sources = {
                "00-前言.md": "# 测试教材\n## 目录\n[第一章](<01-甲 乙.md>) · [术语](术语表.md#符号)",
                "01-甲 乙.md": "# 第一章\n**章内例题** $x^2$\n"
                              "<details><summary>提示一</summary>\n提示内容\n</details>\n"
                              "| 项 | 值 |\n|---|---|\n| $O(|V|+|E|)$ | `A|B` |\n"
                              "## 绝对值 $|x|$\n"
                              "```python\nprint('**literal**')\n```\n![示意](图.png)",
                "02-结语.md": "# 第二章\n- [ ] 能完成迁移任务",
                "98-参考答案.md": "# 参考答案\n独立习题解答位置",
                "99-表现性任务.md": "# 表现性任务\n提交作品",
                "术语表.md": "# 术语表\n## 符号\n变量",
                "00-教材设计.md": "内部设计标记",
                ".progress.json": "只允许主技能读取",
            }
            for key, value in sources.items():
                (project / key).write_text(value, encoding="utf-8")
            (project / "图.png").write_bytes(base64.b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAoAAAAKCAIAAAACUFjqAAAAFUlEQVR4nGOU96tkwA2Y"
                "8MgxjFxpACG/APp0Rp3vAAAAAElFTkSuQmCC"))
            script = self.installed / "skills/textbook/scripts/export_docx.py"
            def invoke(layout):
                # Hide optional renderers so this test exercises the standard-library export on every machine.
                return subprocess.run([sys.executable, "-B", str(script), "--project", str(project),
                                       "--title", "甲/乙", "--chapters", "2", "--answer-layout", layout],
                                      cwd=project, env=dict(os.environ, PATH=""), capture_output=True, text=True)

            separate = invoke("separate")
            self.assertEqual(separate.returncode, 0, separate.stderr)
            dest = project / "终稿/甲_乙.docx"
            self.assertEqual(Path(separate.stdout.strip()), dest)
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
                  "m": "http://schemas.openxmlformats.org/officeDocument/2006/math"}
            with zipfile.ZipFile(dest) as z:
                self.assertIsNone(z.testzip())
                body = ET.fromstring(z.read("word/document.xml"))
                self.assertIn("word/media/image1.png", z.namelist())
                self.assertIsNotNone(body.find(".//m:sSup", ns))
                rows = body.findall(".//w:tbl/w:tr", ns)
                self.assertEqual([len(row.findall("w:tc", ns)) for row in rows], [2, 2])
                absolute_heading = [
                    p for p in body.findall(".//w:p", ns)
                    if "".join(p.itertext()) == "绝对值 |x|"
                ]
                self.assertEqual(len(absolute_heading), 1)
                self.assertEqual(
                    absolute_heading[0].find("w:pPr/w:pStyle", ns).get(f"{{{ns['w']}}}val"),
                    "Heading2",
                )
                anchors = {v.get("{%s}name" % ns["w"]) for v in body.findall(".//w:bookmarkStart", ns)}
                links = [v.get("{%s}anchor" % ns["w"]) for v in body.findall(".//w:hyperlink", ns)]
                self.assertEqual(len(links), 2)
                self.assertTrue(set(links) <= anchors)
                text = "".join(body.itertext())
                self.assertIn("print('**literal**')", text)
                self.assertIn("提示一", text)
                self.assertNotIn("<details>", text)
                self.assertNotIn("内部设计标记", text)
                self.assertLess(text.index("第二章"), text.index("独立习题解答位置"))
            for key, value in sources.items():
                self.assertEqual((project / key).read_text(encoding="utf-8"), value)
            # The missing image fails during rendering. The missing answer file below fails during input selection.
            # In both cases the previous successful DOCX must remain byte-for-byte intact.
            old = dest.read_bytes()
            chapter = project / "02-结语.md"
            chapter.write_text("# 第二章\n![插图](缺图.png)", encoding="utf-8")
            self.assertNotEqual(invoke("separate").returncode, 0)
            self.assertEqual(dest.read_bytes(), old)
            png = (project / "图.png").read_bytes()
            for data in (
                png[:24], png[:-12], png[:40] + bytes([png[40] ^ 1]) + png[41:],
                b"\xff\xd8\xff\xe1\x00\x10short",
            ):
                with self.subTest(image=data[:16]):
                    (project / "损坏图.png").write_bytes(data)
                    chapter.write_text("# 第二章\n![插图](损坏图.png)", encoding="utf-8")
                    failed = invoke("separate")
                    self.assertNotEqual(failed.returncode, 0)
                    self.assertIn("损坏图.png", failed.stderr)
                    self.assertEqual(dest.read_bytes(), old)
            chapter.write_text(sources[chapter.name], encoding="utf-8")
            # Older inline projects can still have an unrelated/stale answer file.
            self.assertEqual(invoke("inline").returncode, 0)
            with zipfile.ZipFile(dest) as z:
                self.assertNotIn("独立习题解答位置", z.read("word/document.xml").decode())
            old = dest.read_bytes()
            (project / "98-参考答案.md").unlink()
            missing = invoke("separate")
            self.assertNotEqual(missing.returncode, 0)
            self.assertIn("98-参考答案.md", missing.stderr)
            self.assertEqual(dest.read_bytes(), old)
            self.assertEqual(invoke("inline").returncode, 0)
            with zipfile.ZipFile(dest) as z:
                self.assertNotIn("独立习题解答位置", z.read("word/document.xml").decode())

    def test_missing_resources_are_rejected(self):
        for path in ("skills/textbook/SKILL.md", "skills/textbook/references/handoff-contract.md",
                     "skills/textbook/agents/textbook-reviewer.md",
                     "skills/textbook-lesson-plan/SKILL.md", "skills/textbook-lesson-plan/references/lesson-format.md",
                     "skills/textbook/references/profiles/economics.md",
                     *packager.WORD_RUNTIME, "avatars/expert.png"):
            with self.subTest(path=path):
                files = dict(self.files)
                del files[path]
                with self.assertRaises(ValueError):
                    packager.validate_expert(self.manifest["expert"], files)

    def test_same_directory_link_is_checked_in_the_packaged_body(self):
        files = dict(self.files)
        contract = "skills/textbook/references/handoff-contract.md"
        files[contract] += b"\n[workflow](missing-material-workflow.md#section)\n"
        with self.assertRaisesRegex(ValueError, "missing-material-workflow"):
            packager.validate_expert(self.manifest["expert"], files)

    def test_invalid_market_metadata_is_rejected(self):
        for field, value in (
            ("expertType", "team"), ("agentName", "missing"), ("skills", []),
            ("author", {"name": "Author", "email": ""}),
            ("displayDescription", {"zh": "太短", "en": "Too short"}),
            ("defaultInitPrompt", {"zh": "另一条", "en": "Different prompt"}),
            ("tags", [{"zh": "教材", "en": "Textbooks"}]),
        ):
            with self.subTest(field=field):
                plugin = copy.deepcopy(self.manifest["expert"])
                plugin[field] = value
                with self.assertRaises(ValueError):
                    packager.validate_expert(plugin, self.files)

    def test_reproducible_build(self):
        second = packager.build(self.directory / "rebuilt")
        self.assertEqual(second, self.manifest)
        self.assertEqual((self.directory / "rebuilt" / second["file"]).read_bytes(), self.archive.read_bytes())


if __name__ == "__main__":
    unittest.main()
