#!/usr/bin/env python3
"""Build the WorkBuddy expert ZIP locally, using only the Python standard library."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import struct
import subprocess
from urllib.parse import unquote, urlsplit
import zipfile

from validate_skills import validate, validate_manifests, validate_subject_profiles

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ("textbook", "textbook-outline", "textbook-chapter", "textbook-exercises", "textbook-init")
SKILL_FIELDS = ("name", "description", "display_name", "display_name_en", "description_zh",
                "description_en", "version", "author")


def split_frontmatter(text: str) -> tuple[dict, str]:
    """Parse our flat scalar/JSON-valued headers; preserve the body byte-for-byte."""
    match = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
    if not match:
        raise ValueError("Missing frontmatter")
    fields = {}
    for line in match[1].splitlines():
        if not line.strip():
            continue
        key, separator, value = line.partition(":")
        if not separator or line[0].isspace() or key in fields:
            raise ValueError(f"Unsupported or duplicate frontmatter: {line}")
        value = value.strip()
        fields[key] = json.loads(value) if value.startswith(('"', "[", "{")) else value
    return fields, text[match.end():]


def tracked_resources(root: Path) -> list[Path]:
    result = subprocess.run(["git", "ls-files", "-z", "--", "skills/"], cwd=root,
                            capture_output=True, check=True)
    paths = sorted(Path(name.decode("utf-8")) for name in result.stdout.split(b"\0") if name)
    for relative in paths:
        path = root / relative
        if (not path.is_file() or any(part.is_symlink() for part in (path, *path.parents))
                or any(p.startswith(".") or p == "__pycache__" for p in relative.parts)
                or path.suffix in {".pyc", ".pyo"}):
            raise ValueError(f"Invalid skill resource: {relative}")
    return paths


def require_text(value, label: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing text: {label}")


def require_bilingual(value, label: str) -> None:
    if not isinstance(value, dict):
        raise ValueError(f"Expected bilingual object: {label}")
    for lang in ("zh", "en"):
        require_text(value.get(lang), f"{label}.{lang}")


def validate_expert(plugin: dict, files: dict[str, bytes]) -> None:
    """Validate market metadata and the actual self-contained payload."""
    for key in ("name", "version", "description", "agentName", "avatar", "license", "homepage"):
        require_text(plugin.get(key), key)
    if not re.fullmatch(r"[a-z]+(?:-[a-z]+)*", plugin["name"]):
        raise ValueError("Invalid expert name")
    if not re.fullmatch(r"\d+\.\d+\.\d+", plugin["version"]):
        raise ValueError("Invalid version")
    if (plugin.get("expertType") != "agent" or "teamInfo" in plugin
            or plugin.get("plugin") != plugin["name"] or "tools" in plugin):
        raise ValueError("Expected one Agent expert without a tools override")
    author = plugin.get("author", {})
    require_text(author.get("name"), "author.name")
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", author.get("email", "")):
        raise ValueError("Missing author contact email")
    for key in ("displayName", "profession", "displayDescription", "defaultInitPrompt"):
        require_bilingual(plugin.get(key), key)
    if not 40 <= len(plugin["displayDescription"]["zh"]) <= 50:
        raise ValueError("Chinese description must contain 40–50 characters")
    for key in ("tags", "quickPrompts"):
        items = plugin.get(key)
        if not isinstance(items, list) or len(items) != 3:
            raise ValueError(f"Expected three {key}")
        for item in items:
            require_bilingual(item, key)
    if plugin["defaultInitPrompt"] != plugin["quickPrompts"][0]:
        raise ValueError("Default prompt differs from the first quick prompt")
    if plugin.get("categoryId") != "15-Education":
        raise ValueError("Expected Education category")

    agent_path = f"agents/{plugin['agentName']}.md"
    if plugin.get("agents") != [f"./{agent_path}"] or agent_path not in files:
        raise ValueError("Agent name/path mismatch")
    agent, _ = split_frontmatter(files[agent_path].decode("utf-8"))
    if agent.get("name") != plugin["agentName"] or "tools" in agent:
        raise ValueError("Invalid Agent frontmatter")
    require_text(agent.get("description"), "Agent description")
    for key in ("displayName", "profession"):
        if agent.get(key) != plugin[key]:
            raise ValueError(f"Agent/plugin mismatch: {key}")
    expected = {f"skills/{name}/SKILL.md" for name in SKILLS}
    if ({path for path in files if path.endswith("/SKILL.md")} != expected
            or plugin.get("skills") != [f"./skills/{name}" for name in SKILLS]
            or agent.get("skills") != list(SKILLS)):
        raise ValueError("Expected the five bundled skills in plugin and Agent")
    for path in expected:
        header, _ = split_frontmatter(files[path].decode("utf-8"))
        for key in SKILL_FIELDS:
            require_text(header.get(key), f"{path}: {key}")
        if header["name"] != PurePosixPath(path).parent.name or header["version"] != plugin["version"]:
            raise ValueError(f"Skill identity/version mismatch: {path}")

    avatar = files.get(plugin["avatar"], b"")
    if (len(avatar) < 24 or len(avatar) > 500_000 or avatar[:8] != b"\x89PNG\r\n\x1a\n"
            or struct.unpack(">II", avatar[16:24]) != (512, 512)):
        raise ValueError("Avatar must be a 512x512 PNG under 500 KB")
    for path, content in files.items():
        if PurePosixPath(path).is_absolute() or ".." in PurePosixPath(path).parts:
            raise ValueError(f"Unsafe archive path: {path}")
        if not path.endswith(".md"):
            continue
        for link in re.findall(r"\]\(([^)]+)\)", content.decode("utf-8")):
            parsed = urlsplit(link)
            if parsed.scheme or parsed.netloc or not parsed.path:
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(path), unquote(parsed.path)))
            # Chapter-template links to future textbook outputs are runtime examples.
            required = ("references/" in parsed.path or "scripts/" in parsed.path or "profiles/" in parsed.path
                        or parsed.path.endswith("SKILL.md") or parsed.path == "LICENSE")
            if required and target not in files:
                raise ValueError(f"Broken bundled resource: {path} -> {link}")


def build(output: Path, root: Path = ROOT) -> dict:
    root = root.resolve()
    errors = validate(root / "skills") + validate_subject_profiles(root / "skills") + validate_manifests(root)
    if errors:
        raise ValueError("\n".join(errors))
    source = root / "packaging/workbuddy"
    core = json.loads((root / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
    plugin = json.loads((source / "expert.json").read_text(encoding="utf-8"))
    catalog = json.loads((source / "skills.json").read_text(encoding="utf-8"))
    if set(catalog) != set(SKILLS) or plugin["name"] != core["name"]:
        raise ValueError("Expert/catalog does not match the suite")
    plugin.update(version=core["version"], license=core["license"], homepage=core["homepage"],
                  skills=[f"./skills/{name}" for name in SKILLS], defaultInitPrompt=plugin["quickPrompts"][0])
    files = {}
    for relative in tracked_resources(root):
        content = (root / relative).read_bytes()
        if relative.name == "SKILL.md":
            original, body = split_frontmatter(content.decode("utf-8"))
            name = relative.parent.name
            if name not in SKILLS or original["name"] != name or original["version"] != core["version"]:
                raise ValueError(f"Skill identity/version mismatch: {relative}")
            metadata = {"name": name, "description": original["description"],
                        "display_name": original["displayName"], **catalog[name],
                        "version": core["version"], "author": plugin["author"]["name"]}
            header = "\n".join(f"{key}: {json.dumps(value, ensure_ascii=False)}" for key, value in metadata.items())
            content = f"---\n{header}\n---\n{body}".encode("utf-8")
        files[relative.as_posix()] = content
    for relative in ("agents/textbook-writer.md", "avatars/expert.png", "README.md"):
        files[relative] = (source / relative).read_bytes()
    files["LICENSE"] = (root / "LICENSE").read_bytes()
    files[".codebuddy-plugin/plugin.json"] = (json.dumps(plugin, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    validate_expert(plugin, files)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    dirty = bool(subprocess.check_output(
        ["git", "status", "--porcelain", "--", "skills", "packaging/workbuddy", "scripts/package_workbuddy_expert.py",
         "LICENSE", ".claude-plugin/plugin.json"], cwd=root, text=True).strip())
    output.mkdir(parents=True, exist_ok=True)
    archive = output / f"{plugin['name']}-expert-{plugin['version']}.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for path, content in sorted(files.items()):
            info = zipfile.ZipInfo(f"{plugin['name']}/{path}", (2020, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            bundle.writestr(info, content)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    manifest = {"file": archive.name, "version": plugin["version"], "bytes": archive.stat().st_size,
                "files": len(files), "sha256": digest, "source_commit": revision,
                "source_worktree_dirty": dirty, "upload_status": "not_uploaded", "expert": plugin,
                "contents": {path: hashlib.sha256(data).hexdigest() for path, data in sorted(files.items())}}
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output / "SHA256SUMS.txt").write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist/workbuddy-expert")
    args = parser.parse_args()
    result = build(args.output)
    print(f"{args.output / result['file']}: {result['bytes']} bytes, {result['files']} files")
    print(f"SHA256: {result['sha256']}")
    print("One expert with five skills prepared locally; not uploaded.")


if __name__ == "__main__":
    main()
