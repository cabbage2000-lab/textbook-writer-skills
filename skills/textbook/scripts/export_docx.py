#!/usr/bin/env python3
"""Assemble the reviewed student Markdown files into an editable Word textbook."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from word_document import Document, NS, cell_rows, name, node, paragraph, run
from word_math import equation

PREFACE = "00-前言.md"
ANSWERS = "98-参考答案.md"
TASKS = "99-表现性任务.md"
GLOSSARY = "术语表.md"
LINK = r'(!?)\[([^\]\n]*)\]\((?:<([^>\n]+)>|((?:[^()\n]|\([^()\n]*\))+))\)'
TOKEN = re.compile(r'(?P<code>`+)(?P<literal>.+?)(?P=code)|(?P<link>' + LINK +
                   r')|(?P<bold>\*\*.+?\*\*)|(?P<italic>\*[^*\n]+\*)|(?P<math>\$(?!\s)[^$\n]+?\$)'
                   r'|(?P<br><br\s*/?>)|(?P<escape>\\[\\`*_$|\[\]])', re.I)
LINK_PATTERN = re.compile(LINK)
HEADING = re.compile(r"^(#{1,6})\s+(.+?)(?:\s+#+)?\s*$")
FENCE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
TABLE_DIVIDER = re.compile(r"^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$")
LIST = re.compile(r"^(\s*)([-*+]\s+|\d+[.)]\s+)(.*)$")
TABLE_TOKEN = re.compile(r"\\.|(?P<ticks>`+).*?(?P=ticks)|\$(?:\\.|[^$])*?\$|\|")


def table_cells(line):
    line = line.strip().removeprefix("|")
    cells = []
    start = 0
    for part in TABLE_TOKEN.finditer(line):
        if part.group() == "|":
            cells.append(line[start:part.start()].strip())
            start = part.end()
    if start < len(line):
        cells.append(line[start:].strip())
    return cells


def source_files(project, count, layout):
    if count < 1:
        raise ValueError("章数必须大于零")
    files = [project / PREFACE]
    reserved = {ANSWERS, TASKS, GLOSSARY}
    for number in range(1, count + 1):
        matches = [p for p in project.glob(f"{number:02d}-*.md") if p.name not in reserved]
        if len(matches) != 1:
            raise ValueError(f"第 {number} 章应有一份章稿，找到 {len(matches)} 份：{matches}")
        files.extend(matches)
    if layout == "separate":
        files.append(project / ANSWERS)
    files.extend([project / TASKS, project / GLOSSARY])
    for path in files:
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"缺少定稿源文件或文件为空：{path}")
    return files


def slug(text):
    return re.sub(r"[^\w\- ]", "", text.strip().lower()).replace(" ", "-")


class Book:
    def __init__(self, files, work):
        self.doc = Document()
        self.files = files
        self.work = work
        self.anchors = {p.name: f"part{i}" for i, p in enumerate(files)}
        self.section_ids = {}
        self.bookmarks = 0
        self.pending_links = []
        self.warnings = defaultdict(set)
        self.math_fallbacks = []
        self.mmdc = shutil.which("mmdc")
        self.asset_cache = {}

    def bookmark(self, p, ident):
        self.bookmarks += 1
        node(p, "bookmarkStart", id=self.bookmarks, name=ident)
        node(p, "bookmarkEnd", id=self.bookmarks)

    def target(self, p, label, url):
        parts = urlsplit(url)
        if parts.scheme in ("https", "http", "mailto"):
            rid = f"link{len(self.doc.rels)}"
            self.doc.rels.append((rid, "hyperlink", url, True))
            target = node(p, "w:hyperlink", **{"r:id": rid})
        else:
            literal = unquote(url).removeprefix("./")
            file = literal if literal in self.anchors else unquote(parts.path).removeprefix("./") or self.file.name
            anchor = self.anchors.get(file)
            if not anchor:
                if self.file.name == PREFACE or re.match(r"^\d+-", file) or file == GLOSSARY:
                    raise ValueError(f"{self.file.name} 的链接没有对应的读者文件：{url}")
                run(p, f"{label}（{url}）")
                self.warnings[(self.file.name, "本地来源链接保留为文字")].add(url)
                return
            target = node(p, "hyperlink", anchor=anchor)
            if parts.fragment and literal not in self.anchors:
                self.pending_links.append((target, file, unquote(parts.fragment)))
        run(target, label, link=True)

    def math(self, p, tex):
        try:
            p.append(equation(tex))
        except (ValueError, RecursionError):
            # A locally available Pandoc can render more TeX; batch these after all chapters.
            holder = run(p, tex, code=True)
            self.math_fallbacks.append((self.file.name, p, holder, tex))

    def finish_math(self):
        if not self.math_fallbacks:
            return
        pandoc = shutil.which("pandoc")
        values = list(dict.fromkeys(entry[3] for entry in self.math_fallbacks))
        converted = {}
        if pandoc:
            # JSON input preserves equations containing blank lines or dollar signs.
            version = subprocess.run([pandoc, "-f", "markdown", "-t", "json"], input="",
                                     text=True, capture_output=True, check=True)
            ast = json.loads(version.stdout)
            ast["blocks"] = [{"t": "Para", "c": [{"t": "Math", "c": [{"t": "DisplayMath"}, v]}]}
                             for v in values]
            dest = self.work / "equations.docx"
            subprocess.run([pandoc, "-f", "json", "-t", "docx", "-o", str(dest)],
                           input=json.dumps(ast), text=True, check=True)
            with ZipFile(dest) as z:
                body = ET.fromstring(z.read("word/document.xml")).find("w:body", NS)
            paras = body.findall("w:p", NS)
            if len(paras) == len(values):
                converted = {v: p.find(".//m:oMath", NS) for v, p in zip(values, paras)}
        for file, p, holder, tex in self.math_fallbacks:
            replacement = converted.get(tex)
            if replacement is None:
                self.warnings[(file, "复杂公式保留 TeX 原文")].add(tex[:60])
            else:
                p.insert(list(p).index(holder), replacement)
                p.remove(holder)

    def picture(self, p, label, url):
        path = (self.file.parent / unquote(url)).resolve()
        if not path.is_relative_to(self.file.parent) or not path.is_file():
            raise ValueError(f"{self.file.name} 找不到项目内的插图：{url}")
        if path.suffix.lower() == ".svg":
            self.diagram(path.read_text(encoding="utf-8"), "svg", p)
        else:
            self.doc.image(p, path.read_bytes(), label)

    def inline(self, p, text, **style):
        pos = 0
        for m in TOKEN.finditer(text):
            if pos < m.start():
                run(p, text[pos:m.start()], **style)
            token = m.group()
            if m.group("code"):
                run(p, m.group("literal"), code=True, **style)
            elif m.group("link"):
                image, label, enclosed, plain = LINK_PATTERN.fullmatch(token).groups()
                dest = (enclosed or plain).strip()
                if image:
                    self.picture(p, label, dest)
                else:
                    self.target(p, label, dest)
            elif m.group("bold") or m.group("italic"):
                width = 2 if m.group("bold") else 1
                self.inline(p, token[width:-width], **{**style, "bold" if width == 2 else "italic": True})
            elif m.group("math"):
                self.math(p, token[1:-1])
            else:
                run(p, "\n" if m.group("br") else token[1:], **style)
            pos = m.end()
        if pos < len(text):
            run(p, text[pos:], **style)

    def diagram(self, source, lang, p=None):
        digest = sha256(source.encode()).hexdigest()[:16]
        asset = self.file.parent / "插图" / f"{digest}.png"
        data = self.asset_cache.get(digest)
        if asset.is_file():
            data = asset.read_bytes()
        elif data is None:
            src = self.work / (digest + (".mmd" if lang == "mermaid" else ".svg"))
            out = self.work / (digest + ".png")
            src.write_text(source, encoding="utf-8")
            command = []
            if lang == "mermaid" and self.mmdc:
                command = [self.mmdc, "-i", str(src), "-o", str(out), "-s", "2"]
            elif lang == "svg" and shutil.which("rsvg-convert"):
                command = ["rsvg-convert", "-o", str(out), str(src)]
            if command:
                try:
                    result = subprocess.run(command, capture_output=True, timeout=90)
                except subprocess.TimeoutExpired:
                    result = None
                if result and result.returncode == 0 and out.is_file():
                    data = out.read_bytes()
        if data is not None:
            self.asset_cache[digest] = data
            self.doc.image(paragraph(self.doc.body) if p is None else p, data, lang)
        else:
            self.warnings[(self.file.name, "示意图保留源码，可补对应 PNG")].add(str(asset.relative_to(self.file.parent)))
            run(paragraph(self.doc.body, "Code") if p is None else p, source, code=True)

    def blocks(self, path, index):
        self.file = path
        lines = path.read_text(encoding="utf-8-sig").splitlines()
        first = next((i for i, s in enumerate(lines) if s.strip()), None)
        first_h1 = first is not None and lines[first].startswith("# ")
        title = lines[first][2:].strip() if first_h1 else path.stem
        p = paragraph(self.doc.body, "Heading1", new_page=True)
        self.bookmark(p, self.anchors[path.name])
        self.section_ids[(path.name, slug(title))] = self.anchors[path.name]
        run(p, "前言" if index == 0 else title)
        i = first + 1 if first_h1 else 0
        while i < len(lines):
            line = lines[i]
            i += 1
            # Guided exercises use HTML disclosure blocks; print each hint in order.
            line = re.sub(r"^\s*</?details(?:\s+open)?\s*>", "", line, flags=re.I)
            line = re.sub(r"^\s*<summary>(.*?)</summary>\s*$", r"**\1**", line, flags=re.I)
            if not line.strip() or re.fullmatch(r"\s*(?:-{3,}|\*{3,}|_{3,})\s*", line):
                continue
            fence = FENCE.match(line)
            if fence or line.strip() == "$$":
                end = fence[1] if fence else "$$"
                start = i
                while i < len(lines):
                    marker = lines[i].strip()
                    if marker == end or (fence and len(marker) >= len(end) and set(marker) == {end[0]}):
                        break
                    i += 1
                if i == len(lines):
                    raise ValueError(f"{path.name}:{start} 缺少结束标记 {end}")
                source = "\n".join(lines[start:i])
                i += 1
                if not fence:
                    self.math(paragraph(self.doc.body), source)
                elif fence[2].strip().lower() in ("mermaid", "svg"):
                    self.diagram(source, fence[2].strip().lower())
                else:
                    run(paragraph(self.doc.body, "Code"), source, code=True)
            elif line.lstrip().startswith("<svg"):
                raw = [line]
                while "</svg>" not in raw[-1] and i < len(lines):
                    raw.append(lines[i])
                    i += 1
                if "</svg>" not in raw[-1]:
                    raise ValueError(f"{path.name} 缺少 SVG 结束标记")
                self.diagram("\n".join(raw), "svg")
            elif line.strip().startswith("$$") and line.strip().endswith("$$"):
                self.math(paragraph(self.doc.body), line.strip()[2:-2].strip())
            elif i < len(lines) and "|" in line and TABLE_DIVIDER.match(lines[i]):
                rows = [line]
                i += 1
                while i < len(lines) and "|" in lines[i] and lines[i].strip():
                    rows.append(lines[i])
                    i += 1
                cells = [table_cells(row) for row in rows]
                for p, cell in cell_rows(self.doc.body, cells):
                    self.inline(p, cell)
            elif heading := HEADING.match(line):
                title = heading[2]
                p = paragraph(self.doc.body, f"Heading{len(heading[1])}")
                ident = f"section{self.bookmarks + 1}"
                self.bookmark(p, ident)
                key = slug(title)
                suffix = 1
                while (path.name, key) in self.section_ids:
                    key = f"{slug(title)}-{suffix}"
                    suffix += 1
                self.section_ids[path.name, key] = ident
                self.inline(p, title)
            elif item := LIST.match(line):
                marker = item[2].strip()
                label = marker if marker[0].isdigit() else "•"
                content = item[3]
                if content.startswith(("[ ] ", "[x] ", "[X] ")):
                    label = "☐" if content.startswith("[ ]") else "☑"
                    content = content[4:]
                p = paragraph(self.doc.body)
                node(p[0], "ind", left=360 + len(item[1]) * 100, hanging=240)
                self.inline(p, f"{label}  {content}")
            elif line.lstrip().startswith(">"):
                self.inline(paragraph(self.doc.body, "Quote"), line.lstrip()[1:].lstrip())
            else:
                self.inline(paragraph(self.doc.body), line)

    def write(self, title, output):
        run(paragraph(self.doc.body, "Title"), title)
        for i, path in enumerate(self.files):
            self.blocks(path, i)
        for link, file, section in self.pending_links:
            anchor = self.section_ids.get((file, section)) or self.section_ids.get((file, slug(section)))
            if not anchor:
                raise ValueError(f"没有对应的书内标题：{file}#{section}")
            link.set(name("w:anchor"), anchor)
        self.finish_math()
        self.doc.save(output)


def export(project, title, count, layout):
    project = project.resolve()
    files = source_files(project, count, layout)
    filename = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", title).strip(" .")
    if not filename:
        raise ValueError("教材名不能为空")
    directory = project / "终稿"
    directory.mkdir(exist_ok=True)
    dest = directory / (filename + ".docx")
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        work = Path(temp)
        book = Book(files, work)
        tmp = work / "book.docx"
        book.write(title, tmp)
        tmp.replace(dest)
    for (file, issue), details in book.warnings.items():
        print(f"{file}：{issue}（{'、'.join(sorted(details))}）", file=sys.stderr)
    return dest


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", type=Path, required=True)
    cli.add_argument("--title", required=True)
    cli.add_argument("--chapters", type=int, required=True)
    cli.add_argument("--answer-layout", choices=["inline", "separate"], required=True)
    args = cli.parse_args()
    try:
        print(export(args.project, args.title, args.chapters, args.answer_layout))
    except (ValueError, OSError, ET.ParseError, subprocess.SubprocessError) as exc:
        cli.exit(1, f"Word 导出失败：{exc}\n")
