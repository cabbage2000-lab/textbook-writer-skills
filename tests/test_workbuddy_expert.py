"""Exercise the real expert ZIP, including use outside the source checkout."""

import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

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
        xml = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
               f'<w:body><w:p><w:r><w:t>教材素材</w:t>{text_box}</w:r></w:p>'
               f'<w:tbl><w:tr><w:tc><w:p><w:r><w:t>数据表格</w:t>{text_box}</w:r></w:p>'
               '</w:tc></w:tr></w:tbl></w:body></w:document>')
        with zipfile.ZipFile(document, "w") as bundle:
            bundle.writestr("word/document.xml", xml)
        script = self.installed / "skills/textbook/references/extract_docx.py"
        result = subprocess.run([sys.executable, "-B", str(script), str(document)],
                                cwd=workspace, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "[P1] 教材素材\n[T1R1C1] 数据表格\n")
        self.assertFalse((workspace / ".progress.json").exists())
        for name, content in self.files.items():
            self.assertEqual((self.installed / name).read_bytes(), content)

    def test_missing_resources_are_rejected(self):
        for path in ("skills/textbook/SKILL.md", "skills/textbook/references/handoff-contract.md",
                     "skills/textbook-lesson-plan/SKILL.md", "skills/textbook-lesson-plan/references/lesson-format.md",
                     "skills/textbook/references/profiles/economics.md",
                     "skills/textbook/references/extract_docx.py", "avatars/expert.png"):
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
