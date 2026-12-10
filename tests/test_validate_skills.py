#!/usr/bin/env python3
"""validate_skills.py 的单元测试。用临时目录构造好/坏结构，验证校验逻辑。"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from validate_skills import (  # noqa: E402
    SUITE_SKILLS,
    WORD_RUNTIME,
    validate,
    validate_manifests,
    validate_repo_health,
    validate_skill_versions,
    validate_subject_profiles,
)

GOOD_DESC = (
    "Use when generating verified STEM exercises with Bloom-level tags "
    "— e.g. 出几道练习题. Not for essay questions."
)
FILLER = "实质内容。" * 100
# 一份合法档案：四节齐全，第 2 节表头固定、验证手段列填满
GOOD_PROFILE = """# 学科档案：demo

## 1 适用范围与判定

适用于演示学科。

## 2 题型集与验证方式

| 题型 | 示例 | 验证手段 | 无法验证时的降级 |
| ------ | ------ | ---------- | ---------------- |
| 计算 | 求和 | 用独立路径复算并比对 | 手算两遍交叉核对 |

## 3 认知动词、层级示例与章内分布

补充动词：计算、求解。

## 4 章内段义与载体扩展

四段标题照内核模板。
"""


def make_profile_layer(root: Path, profiles: dict[str, str],
                       index_ids: list[str] | None = None) -> None:
    """造出档案层：textbook/references/{subject-profile-spec.md, profiles/*.md}。

    index_ids 显式给出时与实际文件解耦，用来测「登记了没文件 / 有文件没登记」。
    """
    ref = root / "textbook" / "references"
    (ref / "profiles").mkdir(parents=True, exist_ok=True)
    ids = list(profiles) if index_ids is None else index_ids
    rows = "\n".join(f"| `{i}` | 演示学科 | [{i}.md](profiles/{i}.md) |" for i in ids)
    (ref / "subject-profile-spec.md").write_text(
        "# 学科档案规格\n\n## 5 档案索引\n\n"
        "| id | 适用学科 | 档案 |\n| ---- | ---- | ---- |\n" + rows + "\n",
        encoding="utf-8",
    )
    for name, content in profiles.items():
        (ref / "profiles" / f"{name}.md").write_text(content, encoding="utf-8")


def make_skill(root: Path, name: str, *, frontmatter_name: str | None = None,
               description: str = GOOD_DESC, body: str = "# 正文\n内容充实。\n",
               extra_frontmatter: str = "",
               refs: dict[str, str] | None = None) -> Path:
    d = root / name
    (d / "references").mkdir(parents=True, exist_ok=True)
    fm_name = frontmatter_name if frontmatter_name is not None else name
    (d / "SKILL.md").write_text(
        f"---\nname: {fm_name}\ndescription: {description}\n"
        f"{extra_frontmatter}---\n\n{body}",
        encoding="utf-8",
    )
    for ref_name, ref_content in (refs or {}).items():
        (d / "references" / ref_name).write_text(ref_content, encoding="utf-8")
    return d


CODEX_INTERFACE = {
    "displayName": "Demo",
    "shortDescription": "演示",
    "longDescription": "演示 plugin 的长描述。",
    "developerName": "demo-dev",
    "category": "Productivity",
    "capabilities": ["Read"],
    "defaultPrompt": ["写一本教材"],
}


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def make_manifests(root: Path, *, plugin: dict | None = None,
                   marketplace: dict | None = None,
                   codex_plugin: dict | None = None,
                   codex_marketplace: dict | None = None,
                   codebuddy_plugin: dict | None = None,
                   codebuddy_marketplace: dict | None = None) -> None:
    """造齐三宿主六份清单：默认全部同源一致（各测试再按需污染其中一份）。"""
    if plugin is None:
        plugin = {"name": "demo", "version": "0.1.0", "description": "演示 plugin"}
    if marketplace is None:
        marketplace = {"name": "demo-market", "plugins": [dict(plugin)]}
    if codex_plugin is None:
        codex_plugin = dict(
            plugin, skills="./skills/", interface=dict(CODEX_INTERFACE))
    if codex_marketplace is None:
        codex_marketplace = {
            "name": "demo-market",
            "plugins": [{
                "name": plugin["name"],
                "source": {"source": "local", "path": "./"},
                "policy": {"installation": "AVAILABLE", "authentication": "ON_USE"},
            }],
        }
    if codebuddy_plugin is None:
        codebuddy_plugin = dict(plugin)
    if codebuddy_marketplace is None:
        codebuddy_marketplace = {
            "name": "demo-market",
            "owner": {"name": "demo-dev"},
            "plugins": [dict(plugin, source="./")],
        }
    _write_json(root / ".claude-plugin" / "plugin.json", plugin)
    _write_json(root / ".claude-plugin" / "marketplace.json", marketplace)
    _write_json(root / ".codex-plugin" / "plugin.json", codex_plugin)
    _write_json(root / ".agents" / "plugins" / "marketplace.json", codex_marketplace)
    _write_json(root / ".codebuddy-plugin" / "plugin.json", codebuddy_plugin)
    _write_json(root / ".codebuddy-plugin" / "marketplace.json", codebuddy_marketplace)


class TempDirTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()


class ValidateSkillsTest(TempDirTest):
    def test_valid_skill_passes(self):
        make_skill(self.root, "good-skill",
                   body="# 说明\n详见 [规范](references/style.md)。\n",
                   refs={"style.md": "# 规范\n" + "实质内容。" * 100})
        self.assertEqual(validate(self.root), [])

    def test_missing_skill_md(self):
        (self.root / "empty-skill").mkdir()
        errors = validate(self.root)
        self.assertTrue(any("缺少 SKILL.md" in e for e in errors))

    def test_frontmatter_name_mismatch(self):
        make_skill(self.root, "skill-a", frontmatter_name="skill-b")
        errors = validate(self.root)
        self.assertTrue(any("与目录名不一致" in e for e in errors))

    def test_short_description_rejected(self):
        make_skill(self.root, "skill-a", description="太短")
        errors = validate(self.root)
        self.assertTrue(any("description" in e for e in errors))

    def test_overlong_description_rejected(self):
        make_skill(self.root, "skill-a", description="长" * 1025)
        errors = validate(self.root)
        self.assertTrue(any("超长" in e for e in errors))

    def test_unknown_frontmatter_key_rejected(self):
        make_skill(self.root, "skill-a", extra_frontmatter="trigger: always\n")
        errors = validate(self.root)
        self.assertTrue(any("未知字段" in e for e in errors))

    def test_oversized_skill_md_rejected(self):
        make_skill(self.root, "skill-a", body="# 正文\n" + "一行。\n" * 501)
        errors = validate(self.root)
        self.assertTrue(any("超出预算" in e for e in errors))

    def test_placeholder_detected(self):
        make_skill(self.root, "skill-a", body="# 正文\nTODO: 这里尚未完成。\n")
        errors = validate(self.root)
        self.assertTrue(any("占位符" in e for e in errors))

    def test_broken_reference_link(self):
        make_skill(self.root, "skill-a", body="见 [不存在](references/nope.md)。\n")
        errors = validate(self.root)
        self.assertTrue(any("nope.md" in e for e in errors))

    def test_cross_skill_reference_resolved(self):
        make_skill(self.root, "skill-a",
                   body="见 [邻居](../skill-b/references/core.md)。\n")
        make_skill(self.root, "skill-b",
                   refs={"core.md": "# 核心\n" + "实质内容。" * 100})
        self.assertEqual(validate(self.root), [])

    def test_thin_reference_rejected(self):
        make_skill(self.root, "skill-a", refs={"thin.md": "薄"})
        errors = validate(self.root)
        self.assertTrue(any("过短" in e for e in errors))

    def test_thin_reference_in_subdir_rejected(self):
        """references/ 的子目录（如 profiles/）同样受 500 字节约束。"""
        skill = make_skill(self.root, "skill-a")
        (skill / "references" / "profiles").mkdir(parents=True)
        (skill / "references" / "profiles" / "thin.md").write_text("薄", encoding="utf-8")
        errors = validate(self.root)
        self.assertTrue(any("profiles/thin.md" in e and "过短" in e for e in errors))

    def test_broken_link_inside_reference_detected(self):
        """引用完整性覆盖 references 之间的互引，不只 SKILL.md。"""
        make_skill(self.root, "skill-a",
                   refs={"core.md": "见 [邻居](../../skill-b/references/gone.md)。" + FILLER})
        make_skill(self.root, "skill-b")
        errors = validate(self.root)
        self.assertTrue(any("gone.md" in e for e in errors))

    def test_sibling_links_resolve_anchors_and_ignore_book_templates(self):
        skill = make_skill(self.root, "skill-a", refs={"存在 文件.md": FILLER})
        doc = skill / "references" / "guide.md"
        # 正文链接指向随技能安装的文件，围栏中的章稿链接则留给作者在教材项目中生成。
        text = ("[相邻资源](存在%20文件.md#小节)\n"
                "```markdown\n[未来章](01-正文.md)\n```\n" + FILLER)
        doc.write_text(text, encoding="utf-8")
        self.assertEqual(validate(self.root), [])
        doc.write_text(text.replace("存在%20文件", "已遗漏"), encoding="utf-8")
        self.assertTrue(any("已遗漏.md" in error for error in validate(self.root)))

    def test_deep_relative_link_resolved(self):
        """多级 ../ 的跨 skill 引用（档案层用得到）能被正确解析。"""
        skill = make_skill(self.root, "skill-a")
        (skill / "references" / "profiles").mkdir(parents=True)
        (skill / "references" / "profiles" / "p.md").write_text(
            "见 [邻居](../../../skill-b/references/core.md)。" + FILLER, encoding="utf-8")
        make_skill(self.root, "skill-b", refs={"core.md": "# 核心\n" + FILLER})
        self.assertEqual(validate(self.root), [])


class ValidateSubjectProfilesTest(TempDirTest):
    """学科档案层：四节齐全 + 验证手段非空（红线的机械保障）+ 索引与文件一一对应。"""

    def test_valid_profile_passes(self):
        make_profile_layer(self.root, {"demo": GOOD_PROFILE})
        self.assertEqual(validate_subject_profiles(self.root), [])

    def test_no_profile_layer_skipped(self):
        """显式传入的任意 skills 目录未必有档案层，静默跳过而不是报错。"""
        make_skill(self.root, "skill-a")
        self.assertEqual(validate_subject_profiles(self.root), [])

    def test_missing_section_rejected(self):
        broken = GOOD_PROFILE.replace("## 3 认知动词、层级示例与章内分布", "## 3 动词表")
        make_profile_layer(self.root, {"demo": broken})
        errors = validate_subject_profiles(self.root)
        self.assertTrue(any("认知动词、层级示例与章内分布" in e for e in errors))

    def test_empty_verification_column_rejected(self):
        """档案不能定义「是否需要验证」——空的验证手段列即红线违规。"""
        broken = GOOD_PROFILE.replace(
            "| 计算 | 求和 | 用独立路径复算并比对 | 手算两遍交叉核对 |",
            "| 论述 | 谈谈看法 |  | 无 |")
        make_profile_layer(self.root, {"demo": broken})
        errors = validate_subject_profiles(self.root)
        self.assertTrue(any("验证手段为空" in e and "论述" in e for e in errors))

    def test_escaped_math_pipes_preserve_verification_column(self):
        # 保持绝对值示例相同，只切换验证手段，确认两种结果都由第三列决定。
        for method in ("", "独立复算"):
            with self.subTest(method=method):
                profile = GOOD_PROFILE.replace("求和 | 用独立路径复算并比对", rf"求 \|x\| | {method}")
                make_profile_layer(self.root, {"demo": profile})
                errors = validate_subject_profiles(self.root)
                if method:
                    self.assertEqual(errors, [])
                else:
                    self.assertTrue(any("验证手段为空" in error for error in errors))

    def test_unescaped_extra_column_is_rejected(self):
        profile = GOOD_PROFILE.replace("求和 |", "求和 | 多出一列 |")
        make_profile_layer(self.root, {"demo": profile})
        self.assertTrue(any("需要四列" in error for error in validate_subject_profiles(self.root)))

    def test_none_as_verification_rejected(self):
        broken = GOOD_PROFILE.replace("用独立路径复算并比对", "无")
        make_profile_layer(self.root, {"demo": broken})
        errors = validate_subject_profiles(self.root)
        self.assertTrue(any("验证手段为空" in e for e in errors))

    def test_wrong_table_header_rejected(self):
        broken = GOOD_PROFILE.replace(
            "| 题型 | 示例 | 验证手段 | 无法验证时的降级 |", "| 题型 | 示例 | 验证方式 |")
        make_profile_layer(self.root, {"demo": broken})
        errors = validate_subject_profiles(self.root)
        self.assertTrue(any("表头" in e for e in errors))

    def test_table_without_rows_rejected(self):
        broken = GOOD_PROFILE.replace(
            "| 计算 | 求和 | 用独立路径复算并比对 | 手算两遍交叉核对 |\n", "")
        make_profile_layer(self.root, {"demo": broken})
        errors = validate_subject_profiles(self.root)
        self.assertTrue(any("没有任何题型" in e for e in errors))

    def test_unlisted_profile_rejected(self):
        make_profile_layer(self.root, {"demo": GOOD_PROFILE}, index_ids=[])
        errors = validate_subject_profiles(self.root)
        self.assertTrue(any("未登记" in e for e in errors))

    def test_indexed_but_missing_file_rejected(self):
        make_profile_layer(self.root, {"demo": GOOD_PROFILE},
                           index_ids=["demo", "ghost"])
        errors = validate_subject_profiles(self.root)
        self.assertTrue(any("ghost" in e for e in errors))


class ValidateManifestsTest(TempDirTest):
    def test_consistent_manifests_pass(self):
        make_manifests(self.root)
        self.assertEqual(validate_manifests(self.root), [])

    def test_missing_manifest_reported(self):
        errors = validate_manifests(self.root)
        self.assertTrue(any("plugin.json" in e for e in errors))

    def test_version_drift_detected(self):
        plugin = {"name": "demo", "version": "0.2.0", "description": "演示 plugin"}
        market_entry = {"name": "demo", "version": "0.1.0", "description": "演示 plugin"}
        make_manifests(self.root, plugin=plugin,
                       marketplace={"name": "m", "plugins": [market_entry]})
        errors = validate_manifests(self.root)
        self.assertTrue(any("version 不一致" in e for e in errors))

    def test_license_drift_detected(self):
        plugin = {"name": "demo", "version": "0.1.0",
                  "description": "演示 plugin", "license": "MIT"}
        market_entry = dict(plugin, license="Apache-2.0")
        make_manifests(self.root, plugin=plugin,
                       marketplace={"name": "m", "plugins": [market_entry]})
        errors = validate_manifests(self.root)
        self.assertTrue(any("license 不一致" in e for e in errors))

    def test_missing_marketplace_entry_detected(self):
        make_manifests(self.root, marketplace={"name": "m", "plugins": []})
        errors = validate_manifests(self.root)
        self.assertTrue(any("找不到" in e for e in errors))

    def test_invalid_json_reported(self):
        make_manifests(self.root)
        (self.root / ".claude-plugin" / "plugin.json").write_text(
            "{broken", encoding="utf-8")
        errors = validate_manifests(self.root)
        self.assertTrue(any("解析失败" in e for e in errors))


class ValidateCodexManifestsTest(TempDirTest):
    """Codex 侧两份清单：与 Claude 侧同源 + Codex 专有的摄取要求。"""

    def test_missing_codex_manifest_reported(self):
        make_manifests(self.root)
        (self.root / ".codex-plugin" / "plugin.json").unlink()
        errors = validate_manifests(self.root)
        self.assertTrue(any(".codex-plugin/plugin.json" in e for e in errors))

    def test_cross_host_version_drift_detected(self):
        plugin = {"name": "demo", "version": "0.2.0", "description": "演示 plugin"}
        codex = dict(plugin, version="0.1.0", skills="./skills/",
                     interface=dict(CODEX_INTERFACE))
        make_manifests(self.root, plugin=plugin, codex_plugin=codex)
        errors = validate_manifests(self.root)
        self.assertTrue(any("跨宿主 plugin 清单的 version 不一致" in e for e in errors))

    def test_wrong_skills_pointer_detected(self):
        plugin = {"name": "demo", "version": "0.1.0", "description": "演示 plugin"}
        codex = dict(plugin, skills="./.codex-plugin/skills/",
                     interface=dict(CODEX_INTERFACE))
        make_manifests(self.root, plugin=plugin, codex_plugin=codex)
        errors = validate_manifests(self.root)
        self.assertTrue(any("skills 指针" in e for e in errors))

    def test_incomplete_interface_detected(self):
        plugin = {"name": "demo", "version": "0.1.0", "description": "演示 plugin"}
        interface = {k: v for k, v in CODEX_INTERFACE.items()
                     if k != "longDescription"}
        codex = dict(plugin, skills="./skills/", interface=interface)
        make_manifests(self.root, plugin=plugin, codex_plugin=codex)
        errors = validate_manifests(self.root)
        self.assertTrue(any("longDescription" in e for e in errors))

    def test_missing_interface_detected(self):
        plugin = {"name": "demo", "version": "0.1.0", "description": "演示 plugin"}
        make_manifests(self.root, plugin=plugin,
                       codex_plugin=dict(plugin, skills="./skills/"))
        errors = validate_manifests(self.root)
        self.assertTrue(any("缺少 interface 块" in e for e in errors))

    def test_codex_marketplace_entry_missing_detected(self):
        make_manifests(self.root, codex_marketplace={"name": "m", "plugins": []})
        errors = validate_manifests(self.root)
        self.assertTrue(any(".agents/plugins/marketplace.json" in e for e in errors))

    def test_codex_marketplace_source_shape_checked(self):
        make_manifests(self.root, codex_marketplace={
            "name": "m",
            "plugins": [{
                "name": "demo",
                "source": "./",  # Claude 版的写法，Codex 要对象
                "policy": {"installation": "AVAILABLE"},
            }],
        })
        errors = validate_manifests(self.root)
        self.assertTrue(any("source=" in e for e in errors))

    def test_codex_marketplace_policy_checked(self):
        make_manifests(self.root, codex_marketplace={
            "name": "m",
            "plugins": [{
                "name": "demo",
                "source": {"source": "local", "path": "./"},
                "policy": {"installation": "UNAVAILABLE"},
            }],
        })
        errors = validate_manifests(self.root)
        self.assertTrue(any("AVAILABLE" in e for e in errors))


class ValidateCodebuddyManifestsTest(TempDirTest):
    """WorkBuddy（CodeBuddy 内核）侧两份清单：结构与 Claude 版同构，另放一个目录。"""

    def test_missing_codebuddy_manifest_reported(self):
        make_manifests(self.root)
        (self.root / ".codebuddy-plugin" / "marketplace.json").unlink()
        errors = validate_manifests(self.root)
        self.assertTrue(
            any(".codebuddy-plugin/marketplace.json" in e for e in errors))

    def test_cross_host_description_drift_detected(self):
        plugin = {"name": "demo", "version": "0.1.0", "description": "演示 plugin"}
        make_manifests(self.root, plugin=plugin,
                       codebuddy_plugin=dict(plugin, description="改过的描述"))
        errors = validate_manifests(self.root)
        self.assertTrue(any(
            ".codebuddy-plugin/plugin.json" in e and "description" in e
            for e in errors))

    def test_missing_owner_detected(self):
        plugin = {"name": "demo", "version": "0.1.0", "description": "演示 plugin"}
        make_manifests(self.root, plugin=plugin, codebuddy_marketplace={
            "name": "m", "plugins": [dict(plugin, source="./")],
        })
        errors = validate_manifests(self.root)
        self.assertTrue(any("owner.name" in e for e in errors))

    def test_wrong_source_detected(self):
        plugin = {"name": "demo", "version": "0.1.0", "description": "演示 plugin"}
        make_manifests(self.root, plugin=plugin, codebuddy_marketplace={
            "name": "m",
            "owner": {"name": "demo-dev"},
            "plugins": [dict(plugin, source="./plugins/demo")],
        })
        errors = validate_manifests(self.root)
        self.assertTrue(any("必须是 './'" in e for e in errors))


class ValidateRepoHealthTest(TempDirTest):
    def test_clean_gitignore_passes(self):
        (self.root / ".gitignore").write_text(
            ".DS_Store\n.claude/\n", encoding="utf-8")
        make_profile_layer(self.root / "skills", {"demo": GOOD_PROFILE})
        for name in SUITE_SKILLS:
            make_skill(self.root / "skills", name)
        for relative in WORD_RUNTIME:
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# script\n", encoding="utf-8")
        self.assertEqual(validate_repo_health(self.root), [])

    def test_distribution_requires_every_skill_and_word_extractor(self):
        for name in SUITE_SKILLS:
            if name != "textbook-init":
                make_skill(self.root / "skills", name)
        errors = validate_repo_health(self.root)
        for path in ("skills/textbook-init/SKILL.md", *WORD_RUNTIME):
            self.assertTrue(any(path in error for error in errors))
        # 校验独立的 skills 目录时允许只有部分技能，完整套件的入口清单由仓库级检查核对。
        self.assertEqual(validate(self.root / "skills"), [])

    def test_missing_profile_spec_rejected(self):
        """档案规格缺失 = 四个可变点重新弥散回各 skill，必须拦住。"""
        (self.root / "skills").mkdir()
        errors = validate_repo_health(self.root)
        self.assertTrue(any("subject-profile-spec.md" in e for e in errors))

    def test_empty_profile_dir_rejected(self):
        make_profile_layer(self.root / "skills", {})
        errors = validate_repo_health(self.root)
        self.assertTrue(any("没有任何档案" in e for e in errors))

    def test_ignoring_claude_plugin_rejected(self):
        (self.root / ".gitignore").write_text(
            ".claude/\n.claude-plugin\n", encoding="utf-8")
        errors = validate_repo_health(self.root)
        self.assertTrue(any(".claude-plugin" in e for e in errors))

    def test_ignoring_claude_plugin_with_slash_rejected(self):
        (self.root / ".gitignore").write_text(
            ".claude-plugin/\n", encoding="utf-8")
        errors = validate_repo_health(self.root)
        self.assertTrue(any(".claude-plugin" in e for e in errors))

    def test_ignoring_other_manifest_dirs_rejected(self):
        (self.root / ".gitignore").write_text(
            ".codex-plugin/\n.agents\n.codebuddy-plugin\n", encoding="utf-8")
        errors = validate_repo_health(self.root)
        self.assertTrue(any(".codex-plugin" in e for e in errors))
        self.assertTrue(any(".agents" in e for e in errors))
        self.assertTrue(any(".codebuddy-plugin" in e for e in errors))

    def test_skills_inside_manifest_dir_rejected(self):
        """skills/ 塞进清单目录：插件装得上、但一个 skill 都加载不到。"""
        (self.root / ".codex-plugin" / "skills" / "demo").mkdir(parents=True)
        (self.root / ".codex-plugin" / "plugin.json").write_text(
            "{}", encoding="utf-8")
        errors = validate_repo_health(self.root)
        self.assertTrue(any("只放清单文件" in e for e in errors))


class ValidateSkillVersionsTest(TempDirTest):
    """SkillHub 把 version 读在每个 SKILL.md 里，漏升一处就会静默停在旧版本。"""

    PLUGIN = {"name": "demo", "version": "0.6.0", "description": "演示 plugin"}

    def _make_skills(self, versions: dict[str, str | None]) -> None:
        skills_root = self.root / "skills"
        for name, version in versions.items():
            extra = "" if version is None else f"version: {version}\n"
            make_skill(skills_root, name, extra_frontmatter=extra)

    def test_matching_versions_pass(self):
        self._make_skills({"alpha": "0.6.0", "beta": "0.6.0"})
        self.assertEqual(validate_skill_versions(self.root, self.PLUGIN), [])

    def test_drifted_skill_version_detected(self):
        self._make_skills({"alpha": "0.6.0", "beta": "0.5.0"})
        errors = validate_skill_versions(self.root, self.PLUGIN)
        self.assertTrue(any("beta/SKILL.md" in e and "0.5.0" in e for e in errors))
        self.assertFalse(any("alpha" in e for e in errors))

    def test_missing_skill_version_detected(self):
        self._make_skills({"alpha": None})
        errors = validate_skill_versions(self.root, self.PLUGIN)
        self.assertTrue(any("alpha/SKILL.md" in e for e in errors))

    def test_absent_skills_dir_is_not_an_error(self):
        self.assertEqual(validate_skill_versions(self.root, self.PLUGIN), [])


if __name__ == "__main__":
    unittest.main()
