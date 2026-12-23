"""Reads one plain GraphQL query into a tree and writes it back.

This is a gate as much as a parser. A mutation, a second operation, an alias, a fragment or a
directive gives None, and what gives None is never sent."""

import re

_TOKEN = re.compile(
    r'(?P<skip>[\s,\ufeff]+|\#[^\n\r]*)'
    r'|(?P<string>"""(?:\\"""|(?!""")[\s\S])*"""|"(?:\\.|[^"\\\n\r])*")'
    r'|(?P<word>[A-Za-z_][A-Za-z0-9_]*)'
    r'|(?P<number>-?[0-9][0-9A-Za-z.+-]*)'
    r'|(?P<mark>\.\.\.|[!$&()\[\]{}:=@|])'
)
_DEEPEST = 25


class _NotPlain(Exception):
    pass


def _tokens(doc):
    found, at = [], 0
    while at < len(doc):
        hit = _TOKEN.match(doc, at)
        if hit is None:
            raise _NotPlain
        if hit.lastgroup != "skip":
            found.append((hit.lastgroup, hit.group(), hit.start(), hit.end()))
        elif hit.group().startswith("#"):
            found.append(("comment", "", hit.start(), hit.end()))
        at = hit.end()
    return found


class _Reader:
    def __init__(self, doc):
        marks = _tokens(doc)
        for kind, _, start, end in reversed(marks):
            if kind == "comment":   # a comment could swallow a brace once the text is on one line
                doc = doc[:start] + " " + doc[end:]
        self.doc = doc
        self.items = _tokens(doc)
        self.at = 0

    def peek(self):
        return self.items[self.at][1] if self.at < len(self.items) else ""

    def take(self):
        if self.at >= len(self.items):
            raise _NotPlain
        self.at += 1
        return self.items[self.at - 1]

    def brackets(self):
        """The raw text of one (...) group, brackets included."""
        start, depth = self.items[self.at][2], 0
        while True:
            kind, value, _, end = self.take()
            if kind == "mark":
                depth += (value == "(") - (value == ")")
            if depth == 0:
                return self.doc[start:end]

    def selection(self, depth=0):
        if depth > _DEEPEST:
            raise _NotPlain
        self.take()   # the opening brace
        nodes = []
        while self.peek() != "}":
            kind, name, _, _ = self.take()
            if kind != "word":
                raise _NotPlain
            given = self.brackets() if self.peek() == "(" else ""
            if self.peek() in (":", "@"):
                raise _NotPlain
            nodes.append((name, given, self.selection(depth + 1) if self.peek() == "{" else None))
        self.take()
        if not nodes:
            raise _NotPlain
        return nodes


def split_document(doc):
    """(text before the first brace, nodes) or None. A node is (field, arguments, children)."""
    try:
        reader = _Reader(str(doc or ""))
        if reader.peek() != "query":
            return None
        while reader.peek() != "{":
            if reader.peek() == "(":
                reader.brackets()
            elif reader.take()[0] != "word":
                return None
        header = reader.doc[:reader.items[reader.at][2]].strip()
        nodes = reader.selection()
        return (header, nodes) if reader.at == len(reader.items) else None
    except _NotPlain:
        return None


def operation_name(doc):
    parsed = split_document(doc)
    found = re.match(r"query\s+([A-Za-z_][A-Za-z0-9_]*)", parsed[0]) if parsed else None
    return found.group(1) if found else ""


def render(nodes):
    return " ".join(name + given + (f" {{ {render(children)} }}" if children else "")
                    for name, given, children in nodes)
