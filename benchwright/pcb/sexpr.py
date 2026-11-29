"""Minimal S-expression reader/writer for KiCad files (ported unchanged from carrier-forge, cforge/sexpr.py).

Atoms come back as plain `str`; quoted strings as `Q` (a `str` subclass) so `dumps` can re-quote them.
"""
from __future__ import annotations


class Q(str):
    """A string that was quoted in the source (and is quoted again on output)."""


def parse(text: str) -> list:
    """Parse one or more top-level forms; returns the first form (KiCad files have exactly one)."""
    forms = parse_all(text)
    if len(forms) != 1:
        raise ValueError(f"expected one top-level form, got {len(forms)}")
    return forms[0]


def parse_all(text: str) -> list:
    stack: list[list] = [[]]
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch in " \t\r\n":
            i += 1
        elif ch == "(":
            stack.append([])
            i += 1
        elif ch == ")":
            if len(stack) == 1:
                raise ValueError(f"unbalanced ')' at offset {i}")
            done = stack.pop()
            stack[-1].append(done)
            i += 1
        elif ch == '"':
            i += 1
            buf = []
            while True:
                if i >= n:
                    raise ValueError("unterminated string")
                c = text[i]
                if c == "\\" and i + 1 < n:
                    nxt = text[i + 1]
                    buf.append({"n": "\n", "t": "\t", "r": "\r"}.get(nxt, nxt))
                    i += 2
                elif c == '"':
                    i += 1
                    break
                else:
                    buf.append(c)
                    i += 1
            stack[-1].append(Q("".join(buf)))
        else:
            j = i
            while j < n and text[j] not in ' \t\r\n()"':
                j += 1
            stack[-1].append(text[i:j])
            i = j
    if len(stack) != 1:
        raise ValueError("unbalanced '(' (unterminated form)")
    return stack[0]


def quote(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def dumps(tree, indent: int = 0) -> str:
    """Serialize: one form per line, nested forms indented with tabs; leaf-only forms stay on one line."""
    if not isinstance(tree, list):
        return quote(tree) if isinstance(tree, Q) else str(tree)
    pad = "\t" * indent
    if not any(isinstance(x, list) for x in tree):
        return pad + "(" + " ".join(dumps(x) for x in tree) + ")"
    head = []
    rest = []
    for x in tree:
        if isinstance(x, list) or rest:
            rest.append(x)
        else:
            head.append(dumps(x))
    lines = [pad + "(" + " ".join(head)]
    for x in rest:
        lines.append(dumps(x, indent + 1) if isinstance(x, list) else "\t" * (indent + 1) + dumps(x))
    return "\n".join(lines) + "\n" + pad + ")"


def find(tree: list, key: str) -> list | None:
    """First child form whose head is `key`."""
    for x in tree:
        if isinstance(x, list) and x and x[0] == key:
            return x
    return None


def find_all(tree: list, key: str) -> list[list]:
    return [x for x in tree if isinstance(x, list) and x and x[0] == key]


def value(tree: list, key: str, default: str = "") -> str:
    f = find(tree, key)
    return str(f[1]) if f is not None and len(f) > 1 else default
