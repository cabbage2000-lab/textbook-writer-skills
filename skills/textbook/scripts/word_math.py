"""Render common textbook TeX expressions as editable Office Math."""

import re
from xml.etree import ElementTree as ET

from word_document import name, node

SYMBOLS = dict(zip(
    "alpha beta gamma delta epsilon theta lambda mu pi rho sigma phi omega Delta Sigma Omega".split(),
    "αβγδεθλμπρσφωΔΣΩ",
))
SYMBOLS.update(dict(times="×", cdot="·", le="≤", leq="≤", ge="≥", geq="≥", ne="≠",
                    neq="≠", approx="≈", infty="∞", pm="±", to="→", rightarrow="→",
                    leftarrow="←", in_="∈", langle="⟨", rangle="⟩", ldots="…", cdots="⋯",
                    dots="…", vdots="⋮", ddots="⋱", log="log", ln="ln", sin="sin",
                    cos="cos", tan="tan", det="det", lim="lim", max="max", min="min",
                    sum="∑", prod="∏", div="÷", bmod=" mod ", deg="deg", ll="≪",
                    lceil="⌈", rceil="⌉", lfloor="⌊", rfloor="⌋", lvert="|", rvert="|",
                    Longrightarrow="⟹", longrightarrow="⟶", quad="　", qquad="　　"))
SYMBOLS["in"] = SYMBOLS.pop("in_")


def math_run(value):
    r = ET.Element(name("m:r"))
    node(r, "m:t").text = value
    return r


class Expression:
    def __init__(self, source):
        self.tokens = re.findall(r"\\[a-zA-Z]+|\\.|[^\s]", source)
        self.index = 0

    def peek(self):
        return self.tokens[self.index] if self.index < len(self.tokens) else ""

    def take(self):
        token = self.peek()
        if not token:
            raise ValueError("incomplete formula")
        self.index += 1
        return token

    def atom(self):
        # A braced group is one TeX argument but can contribute several sibling Office Math nodes.
        token = self.take()
        if token == "{":
            group = self.sequence()
            if self.take() != "}":
                raise ValueError("unbalanced formula")
            return group
        if token in (r"\frac", r"\dfrac", r"\tfrac"):
            f = ET.Element(name("m:f"))
            node(f, "m:num").extend(self.atom())
            node(f, "m:den").extend(self.atom())
            return [f]
        if token == r"\sqrt":
            if self.peek() == "[":
                raise ValueError("indexed radical")
            r = ET.Element(name("m:rad"))
            node(node(r, "m:radPr"), "m:degHide", **{"m:val": 1})
            node(r, "m:deg")
            node(r, "m:e").extend(self.atom())
            return [r]
        if token in (r"\left", r"\right"):
            if self.peek() == ".":
                self.take()
                return []
            return self.atom()
        if token.startswith("\\"):
            value = SYMBOLS.get(token[1:], {"\\,": " ", "\\;": " ", "\\!": "", "\\{": "{",
                                            "\\}": "}", "\\%": "%", "\\|": "‖"}.get(token))
            if value is None:
                # Let the exporter retry the complete formula with Pandoc or retain its original TeX.
                raise ValueError(token)
            token = value
        elif token in "}^_&#~":
            raise ValueError(token)
        return [math_run(token)]

    def sequence(self):
        result = []
        while self.peek() not in ("", "}"):
            base = self.atom()
            # TeX accepts scripts in either order. Office Math writes one base followed by subscript and superscript.
            scripts = {}
            while self.peek() in ("^", "_"):
                kind = self.take()
                if kind in scripts:
                    raise ValueError("duplicate script")
                scripts[kind] = self.atom()
            if scripts:
                tag = "sSubSup" if len(scripts) == 2 else ("sSub" if "_" in scripts else "sSup")
                elem = ET.Element(name("m:" + tag))
                node(elem, "m:e").extend(base)
                for mark, child in (("_", "m:sub"), ("^", "m:sup")):
                    if mark in scripts:
                        node(elem, child).extend(scripts[mark])
                base = [elem]
            result.extend(base)
        return result


def equation(source):
    root = ET.Element(name("m:oMath"))
    # Only split rows and cells when a complete supported matrix environment encloses the expression.
    matrix = re.fullmatch(r"\\begin\{(bmatrix|pmatrix|matrix)\}(.*?)\\end\{\1\}", source.strip(), re.S)
    if matrix:
        kind, body = matrix.groups()
        parent = root
        if kind != "matrix":
            delim = node(root, "m:d")
            prop = node(delim, "m:dPr")
            for tag, value in zip(("begChr", "endChr"), "[]" if kind == "bmatrix" else "()"):
                node(prop, "m:" + tag, **{"m:val": value})
            parent = node(delim, "m:e")
        table = node(parent, "m:m")
        width = None
        for row in re.split(r"\\\\", body.strip()):
            cells = row.split("&")
            if width is not None and len(cells) != width:
                raise ValueError("unequal matrix rows")
            width = len(cells)
            tr = node(table, "m:mr")
            for cell in cells:
                node(tr, "m:e").extend(equation(cell))
    else:
        parser = Expression(source)
        root.extend(parser.sequence())
        # Within a group, '}' ends the sequence. At the top level a leftover brace means the formula is incomplete.
        if parser.peek() or not len(root):
            raise ValueError("unbalanced or empty formula")
    return root
