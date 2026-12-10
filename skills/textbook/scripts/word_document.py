"""Small WordprocessingML writer for the student edition (Python standard library)."""

from pathlib import Path
import struct
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
}
for prefix, uri in NS.items():
    ET.register_namespace(prefix, uri)
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
TYPES = "http://schemas.openxmlformats.org/package/2006/content-types"
PAGE_WIDTH = 9026  # A4 text width in twips after two 1-inch margins.


def name(tag):
    prefix, local = tag.split(":")
    return f"{{{NS[prefix]}}}{local}"


def node(parent, tag, **attrs):
    if ":" not in tag:
        tag = "w:" + tag
        attrs = {"w:" + key: value for key, value in attrs.items()}
    return ET.SubElement(parent, name(tag), {
        name(k) if ":" in k else k: str(v) for k, v in attrs.items()
    })


def xml(element):
    return ET.tostring(element, encoding="utf-8", xml_declaration=True)


def paragraph(parent, style="Normal", new_page=False):
    p = node(parent, "p")
    prop = node(p, "pPr")
    node(prop, "pStyle", val=style)
    if new_page:
        node(prop, "pageBreakBefore")
    return p


def run(parent, text, *, bold=False, italic=False, code=False, link=False):
    r = node(parent, "r")
    prop = node(r, "rPr")
    if code:
        node(prop, "rFonts", ascii="Consolas", hAnsi="Consolas")
    if bold:
        node(prop, "b")
    if italic:
        node(prop, "i")
    if link:
        node(prop, "color", val="1F4E79")
        node(prop, "u", val="single")
    for i, line in enumerate(text.split("\n")):
        if i:
            node(r, "br")
        t = node(r, "t")
        t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        t.text = line
    return r


def styles():
    root = ET.Element(name("w:styles"))
    def style(key, label, size, *, heading=0, align=None, color="222222", before=0):
        s = node(root, "style", type="paragraph", styleId=key)
        node(s, "name", val=label)
        if key != "Normal":
            node(s, "basedOn", val="Normal")
        p = node(s, "pPr")
        if heading:
            node(p, "keepNext")
            node(p, "keepLines")
        node(p, "spacing", before=before, after=100, line=330, lineRule="auto")
        if align:
            node(p, "jc", val=align)
        if heading:
            node(p, "outlineLvl", val=heading - 1)
        r = node(s, "rPr")
        node(r, "rFonts", ascii="Calibri", hAnsi="Calibri", eastAsia="微软雅黑")
        if heading or key in ("Title", "TableHeader"):
            node(r, "b")
        node(r, "color", val=color)
        node(r, "sz", val=size)
        return s

    style("Normal", "Normal", 22).set(name("w:default"), "1")
    style("Title", "Title", 52, align="center", color="1F4E79", before=2400)
    for level, size in enumerate((36, 30, 26, 24, 22, 22), 1):
        style(f"Heading{level}", f"heading {level}", size, heading=level,
              color="1F4E79", before=240 if level == 1 else 160)
    style("TableHeader", "Table Header", 21, color="FFFFFF")
    style("TableText", "Table Text", 20)
    style("Quote", "Quote", 22, color="46586A")
    style("Code", "Source Code", 19)
    style("Footer", "Footer", 18, align="center")
    return root


def cell_rows(body, rows):
    table = node(body, "tbl")
    props = node(table, "tblPr")
    node(props, "tblW", w=PAGE_WIDTH, type="dxa")
    borders = node(props, "tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        node(borders, side, val="single", sz=4, color="CAD6DE")
    grid = node(table, "tblGrid")
    cols = max(map(len, rows))
    width = PAGE_WIDTH // cols
    for _ in range(cols):
        node(grid, "gridCol", w=width)
    for i, row in enumerate(rows):
        tr = node(table, "tr")
        if i == 0:
            node(node(tr, "trPr"), "tblHeader")
        for j in range(cols):
            cell = node(tr, "tc")
            prop = node(cell, "tcPr")
            node(prop, "tcW", w=width, type="dxa")
            if i == 0:
                node(prop, "shd", fill="1F4E79", val="clear")
            yield paragraph(cell, "TableHeader" if i == 0 else "TableText"), row[j] if j < len(row) else ""


def relationships(entries):
    root = ET.Element("Relationships", xmlns=REL)
    for ident, kind, target, external in entries:
        rel = ET.SubElement(root, "Relationship", Id=ident, Type=f"{NS['r']}/{kind}", Target=target)
        if external:
            rel.set("TargetMode", "External")
    return root


def image_size(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n") and data[12:16] == b"IHDR":
        return "png", *struct.unpack(">II", data[16:24])
    if data.startswith(b"\xff\xd8"):
        pos = 2
        while pos + 4 < len(data) and data[pos] == 0xff:
            marker = data[pos + 1]
            if marker == 0xff:
                pos += 1
                continue
            length = int.from_bytes(data[pos + 2:pos + 4], "big")
            if marker in (0xc0, 0xc1, 0xc2, 0xc3):
                height, width = struct.unpack(">HH", data[pos + 5:pos + 9])
                return "jpeg", width, height
            if length < 2 or marker in (0xda, 0xd9):
                break
            pos += 2 + length
    raise ValueError("插图需要 PNG 或 JPEG 格式")


class Document:
    def __init__(self):
        self.root = ET.Element(name("w:document"))
        self.body = node(self.root, "body")
        self.rels = [("styles", "styles", "styles.xml", False),
                     ("footer", "footer", "footer1.xml", False)]
        self.media = {}

    def image(self, p, data, alt):
        ext, w, h = image_size(data)
        if not w or not h:
            raise ValueError("插图尺寸为零")
        idx = len(self.media) + 1
        path = f"media/image{idx}.{ext}"
        ident = f"image{idx}"
        self.media[path] = data
        self.rels.append((ident, "image", path, False))
        factor = min(9525, PAGE_WIDTH * 635 / w, 8200000 / h)
        extent = dict(cx=round(w * factor), cy=round(h * factor))
        frame = node(node(node(p, "r"), "drawing"), "wp:inline")
        node(frame, "wp:extent", **extent)
        node(frame, "wp:docPr", id=idx, name=ident, descr=alt)
        graphic = node(node(frame, "a:graphic"), "a:graphicData", uri=NS["pic"])
        pic = node(graphic, "pic:pic")
        props = node(pic, "pic:nvPicPr")
        node(props, "pic:cNvPr", id=idx, name=ident, descr=alt)
        node(props, "pic:cNvPicPr")
        fill = node(pic, "pic:blipFill")
        node(fill, "a:blip", **{"r:embed": ident})
        node(node(fill, "a:stretch"), "a:fillRect")
        shape = node(pic, "pic:spPr")
        transform = node(shape, "a:xfrm")
        node(transform, "a:off", x=0, y=0)
        node(transform, "a:ext", **extent)
        node(node(shape, "a:prstGeom", prst="rect"), "a:avLst")

    def save(self, path: Path):
        section = node(self.body, "sectPr")
        node(section, "w:footerReference", **{"w:type": "default", "r:id": "footer"})
        node(section, "pgSz", w=11906, h=16838)
        node(section, "pgMar", top=1440, bottom=1440, left=1440, right=1440,
             header=720, footer=720, gutter=0)
        footer = ET.Element(name("w:ftr"))
        run(node(paragraph(footer, "Footer"), "fldSimple", instr="PAGE"), "1")
        types = ET.Element("Types", xmlns=TYPES)
        for ext, ctype in (("rels", "application/vnd.openxmlformats-package.relationships+xml"),
                           ("xml", "application/xml"), ("png", "image/png"), ("jpeg", "image/jpeg")):
            ET.SubElement(types, "Default", Extension=ext, ContentType=ctype)
        for file, kind in (("document", "document.main"), ("styles", "styles"), ("footer1", "footer")):
            ET.SubElement(types, "Override", PartName=f"/word/{file}.xml",
                          ContentType=f"application/vnd.openxmlformats-officedocument.wordprocessingml.{kind}+xml")
        parts = {"[Content_Types].xml": types, "_rels/.rels": relationships([
            ("book", "officeDocument", "word/document.xml", False)]),
            "word/document.xml": self.root, "word/styles.xml": styles(), "word/footer1.xml": footer,
            "word/_rels/document.xml.rels": relationships(self.rels)}
        with ZipFile(path, "w", ZIP_DEFLATED) as archive:
            for key, root in parts.items():
                archive.writestr(key, xml(root))
            for key, data in self.media.items():
                archive.writestr("word/" + key, data)
        with ZipFile(path) as archive:
            if archive.testzip():
                raise ValueError("Word 文件完整性校验失败")
            for key in parts:
                ET.fromstring(archive.read(key))
