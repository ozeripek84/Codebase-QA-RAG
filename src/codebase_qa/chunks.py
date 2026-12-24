"""Cutting source files into pieces: by function and class, or, for comparison, by size."""

import ast
from collections.abc import Iterator
from dataclasses import dataclass, field

Function = ast.FunctionDef | ast.AsyncFunctionDef
SIZE, OVERLAP = 1000, 200  # characters, for the fixed-size cut


@dataclass
class Chunk:
    path: str
    symbol: str  # "Class.method", "function", "<module>"; empty for a fixed-size piece
    start: int  # first and last line, counted from 1
    end: int
    text: str
    calls: set[str] = field(default_factory=set)  # names of everything called inside
    context: str = ""  # first line of the class description, so that a method is not judged alone


def _first_line(node: ast.AST) -> int:
    return min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))])


def _calls(nodes: list[ast.AST]) -> set[str]:
    found = set()
    for node in nodes:
        for n in ast.walk(node):
            if isinstance(n, ast.Call):
                found.add(n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", ""))
    return found - {""}


def _is_overload(node: ast.AST) -> bool:
    names = (getattr(d, "attr", getattr(d, "id", "")) for d in getattr(node, "decorator_list", []))
    return "overload" in names


def by_function(path: str, source: str) -> list[Chunk]:
    lines = source.splitlines()

    def walk(body: list[ast.stmt], prefix: str, context: str = "") -> Iterator[Chunk]:
        """Functions become one piece each, a class becomes its head plus its methods, the rest is grouped."""

        def chunk(symbol: str, start: int, end: int, nodes: list[ast.AST]) -> Chunk:
            return Chunk(path, symbol, start, end, "\n".join(lines[start - 1 : end]), _calls(nodes), context)

        loose: list[ast.stmt] = []
        for node in [*body, None]:
            if node is not None and not isinstance(node, Function | ast.ClassDef):
                loose.append(node)
                continue
            if loose:
                yield chunk(prefix.rstrip(".") or "<module>", _first_line(loose[0]), loose[-1].end_lineno, loose)
                loose = []
            if isinstance(node, Function) and not _is_overload(node):
                yield chunk(prefix + node.name, _first_line(node), node.end_lineno, [node])
            elif isinstance(node, ast.ClassDef):
                inner = [n for n in node.body if isinstance(n, Function | ast.ClassDef)]
                head_end = max(node.lineno, _first_line(inner[0]) - 1) if inner else node.end_lineno
                yield chunk(prefix + node.name, _first_line(node), head_end, [])
                rest = node.body[node.body.index(inner[0]) :] if inner else []
                about = (ast.get_docstring(node) or "").split("\n\n")[0].replace("\n", " ")
                yield from walk(rest, f"{prefix}{node.name}.", about)

    return list(walk(ast.parse(source).body, ""))


def by_size(path: str, source: str) -> list[Chunk]:
    """The usual cut: about SIZE characters, at line ends, with some lines repeated in the next piece."""
    lines, pieces, start = source.splitlines(), [], 0
    while start < len(lines):
        end, length = start, 0
        while end < len(lines) and (length == 0 or length + len(lines[end]) < SIZE):
            length += len(lines[end]) + 1
            end += 1
        pieces.append(Chunk(path, "", start + 1, end, "\n".join(lines[start:end])))
        if end == len(lines):
            break
        back, repeated = end, 0
        while back - 1 > start and repeated + len(lines[back - 1]) < OVERLAP:
            back -= 1
            repeated += len(lines[back]) + 1
        start = back
    return [p for p in pieces if p.text.strip()]


def imports(source: str) -> list[str]:
    tree = ast.parse(source)
    return [ast.unparse(n) for n in ast.walk(tree) if isinstance(n, ast.Import | ast.ImportFrom)]
