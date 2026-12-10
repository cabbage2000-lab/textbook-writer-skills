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
# Consume escapes, code spans and formulas whole so pipes in expressions like |V| stay in the cell.
TABLE_TOKEN = re.compile(r"\\.|(?P<ticks>`+).*?(?P=ticks)|\$(?:\\.|[^$])*?\$|\|")
TABLE_INTERRUPTION = re.compile(
    r"^\s*(?:#{1,6}\s|[-*+]\s|\d+[.)]\s|>|`{3,}|~{3,}|\$\$"
    r"|<svg\b|</?details\b|<summary\b)", re.I
)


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
    # In a long book the appendix prefixes (98 and 99) can also be chapter numbers.
    reserved = {ANSWERS, TASKS, GLOSSARY}
    for number in range(1, count + 1):
        matches = [p for p in project.glob(f"{number:02d}-*.md") if p.name not in reserved]
        if len(matches) != 1:
            raise ValueError(f"第 {number} 章应有一份章稿，找到 {len(matches)} 份：{matches}")
        files.extend(matches)
    # An inline project can still contain an old answer file. The layout determines what goes to readers.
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
        # File bookmarks are known from the reading order. Heading bookmarks are discovered while rendering.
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
            # A chapter filename may itself contain '#'. Try its full name before interpreting a fragment.
            literal = unquote(url).removeprefix("./")
            file = literal if literal in self.anchors else unquote(parts.path).removeprefix("./") or self.file.name
            anchor = self.anchors.get(file)
            if not anchor:
                # A broken contents or chapter link blocks delivery. Other local citations retain their path in print.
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
            # Recover formulas by position only if every input has an output paragraph.
            # Otherwise keep the TeX in place rather than attach an equation to the wrong exercise.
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
        # Resolve symlinks as well as '..' before deciding whether the asset belongs to this project.
        path = (self.file.parent / unquote(url)).resolve()
        if not path.is_relative_to(self.file.parent) or not path.is_file():
            raise ValueError(f"{self.file.name} 找不到项目内的插图：{url}")
        if path.suffix.lower() == ".svg":
            self.diagram(path.read_text(encoding="utf-8"), "svg", p)
        else:
            try:
                self.doc.image(p, path.read_bytes(), label)
            except ValueError as exc:
                raise ValueError(f"{self.file.name} 的插图 {url} 不可用：{exc}") from exc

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
        # The digest is also the filename reported to the author. A supplied PNG can be reused on the next export.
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

    def _write_part_title(self, lines, index):
        first = next((i for i, line in enumerate(lines) if line.strip()), None)
        # The opening H1 supplies the part title. Consume it here to avoid a duplicate entry in Word's outline.
        first_h1 = first is not None and lines[first].startswith("# ")
        title = lines[first][2:].strip() if first_h1 else self.file.stem
        p = paragraph(self.doc.body, "Heading1", new_page=True)
        anchor = self.anchors[self.file.name]
        self.bookmark(p, anchor)
        self.section_ids[self.file.name, slug(title)] = anchor
        run(p, "前言" if index == 0 else title)
        return first + 1 if first_h1 else 0

    def _write_fenced_block(self, lines, content_start, fence):
        # Consume the entire block before inline parsing so Markdown in a code sample remains literal.
        end = fence[1] if fence else "$$"
        for closing_line in range(content_start, len(lines)):
            marker = lines[closing_line].strip()
            if marker == end:
                break
            if fence and len(marker) >= len(end) and set(marker) == {end[0]}:
                break
        else:
            raise ValueError(f"{self.file.name}:{content_start} 缺少结束标记 {end}")

        source = "\n".join(lines[content_start:closing_line])
        language = fence[2].strip().lower() if fence else None
        if language is None:
            self.math(paragraph(self.doc.body), source)
        elif language in ("mermaid", "svg"):
            self.diagram(source, language)
        else:
            run(paragraph(self.doc.body, "Code"), source, code=True)
        return closing_line + 1

    def _write_svg_block(self, opening_line, lines, next_line):
        svg_lines = [opening_line]
        while "</svg>" not in svg_lines[-1]:
            if next_line == len(lines):
                raise ValueError(f"{self.file.name} 缺少 SVG 结束标记")
            svg_lines.append(lines[next_line])
            next_line += 1
        self.diagram("\n".join(svg_lines), "svg")
        return next_line

    def _write_table(self, header, lines, divider_line):
        cells = [table_cells(header)]
        next_line = divider_line + 1
        while next_line < len(lines) and "|" in lines[next_line]:
            if TABLE_INTERRUPTION.match(lines[next_line]):
                break
            cells.append(table_cells(lines[next_line]))
            next_line += 1
        for p, cell in cell_rows(self.doc.body, cells):
            self.inline(p, cell)
        return next_line

    def _write_heading(self, heading):
        title = heading[2]
        p = paragraph(self.doc.body, f"Heading{len(heading[1])}")
        ident = f"section{self.bookmarks + 1}"
        self.bookmark(p, ident)
        # Repeated headings within one file get distinct fragment names, e.g. summary and summary-1.
        base_key = slug(title)
        key = base_key
        suffix = 1
        while (self.file.name, key) in self.section_ids:
            key = f"{base_key}-{suffix}"
            suffix += 1
        self.section_ids[self.file.name, key] = ident
        self.inline(p, title)

    def _write_list_item(self, item):
        indentation, marker, content = item.groups()
        marker = marker.strip()
        label = marker if marker[0].isdigit() else "•"
        if content.startswith(("[ ] ", "[x] ", "[X] ")):
            label = "☐" if content.startswith("[ ]") else "☑"
            content = content[4:]
        p = paragraph(self.doc.body)
        node(p[0], "ind", left=360 + len(indentation) * 100, hanging=240)
        self.inline(p, f"{label}  {content}")

    def blocks(self, path, index):
        self.file = path
        lines = path.read_text(encoding="utf-8-sig").splitlines()
        next_line = self._write_part_title(lines, index)
        while next_line < len(lines):
            line = lines[next_line]
            next_line += 1
            starts_block = TABLE_INTERRUPTION.match(line)
            # Guided exercises use HTML disclosure blocks; print each hint in order.
            line = re.sub(r"^\s*</?details(?:\s+open)?\s*>", "", line, flags=re.I)
            line = re.sub(r"^\s*<summary>(.*?)</summary>\s*$", r"**\1**", line, flags=re.I)
            stripped = line.strip()
            if not stripped or re.fullmatch(r"(?:-{3,}|\*{3,}|_{3,})", stripped):
                continue
            fence = FENCE.match(line)
            if fence or stripped == "$$":
                next_line = self._write_fenced_block(lines, next_line, fence)
            elif line.lstrip().startswith("<svg"):
                next_line = self._write_svg_block(line, lines, next_line)
            elif stripped.startswith("$$") and stripped.endswith("$$"):
                self.math(paragraph(self.doc.body), stripped[2:-2].strip())
            elif (not starts_block and next_line < len(lines)
                  and "|" in line and TABLE_DIVIDER.match(lines[next_line])):
                next_line = self._write_table(line, lines, next_line)
            elif heading := HEADING.match(line):
                self._write_heading(heading)
            elif item := LIST.match(line):
                self._write_list_item(item)
            elif line.lstrip().startswith(">"):
                self.inline(paragraph(self.doc.body, "Quote"), line.lstrip()[1:].lstrip())
            else:
                self.inline(paragraph(self.doc.body), line)

    def write(self, title, output):
        run(paragraph(self.doc.body, "Title"), title)
        for i, path in enumerate(self.files):
            self.blocks(path, i)
        # A link in the preface can point to a heading in the last appendix.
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
    # Stage on the destination filesystem. Only a fully written and checked book replaces the previous edition.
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
