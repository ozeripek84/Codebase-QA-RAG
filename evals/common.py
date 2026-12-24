"""Loads questions and labels. Where a labelled function really is gets looked up in the pinned commit, not the index."""

import ast
import json
import tomllib
from functools import cache
from pathlib import Path

from codebase_qa.gitrepo import Repo
from codebase_qa.index import Hit

EVALS = Path(__file__).parent
ROOT, RESULTS = EVALS.parent, EVALS / "results"
CONFIG = tomllib.loads((ROOT / "data/repo.toml").read_text(encoding="utf-8"))
COMMIT = CONFIG["commit"]


def _lines(name: str) -> list[dict]:
    return [json.loads(line) for line in (ROOT / "data" / name).read_text(encoding="utf-8").splitlines()]


QUESTIONS, TUNING = _lines("questions.jsonl"), _lines("tuning.jsonl")


@cache
def repo() -> Repo:
    return Repo.download(CONFIG["url"], ROOT / ".cache/repo", CONFIG["folder"])


@cache
def source(path: str) -> list[str]:
    return repo().read(COMMIT, path).splitlines()


@cache
def place_of(label: str) -> tuple[str, int, int]:
    """File and lines of "path::Class.method" at the pinned commit. For a class: its head, without the methods."""
    path, _, symbol = label.partition("::")
    body, node = ast.parse("\n".join(source(path))).body, None
    for name in symbol.split("."):
        node = [n for n in body if getattr(n, "name", None) == name][-1]  # the last one: earlier ones are overloads
        body = getattr(node, "body", [])
    end = node.end_lineno
    if isinstance(node, ast.ClassDef):
        methods = [n for n in node.body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]
        if methods:
            end = methods[0].lineno - 1
    return path, node.lineno, end


def is_right(hit: Hit, labels: list[str]) -> bool:
    """The place shows at least three lines of a labelled function (or all of it, if it is shorter)."""
    for path, start, end in map(place_of, labels):
        shared = min(hit.end, end) - max(hit.start, start) + 1
        if hit.path == path and shared >= min(3, end - start + 1):
            return True
    return False


def really_there(hit: Hit) -> bool:
    """Do these lines of this file, at the pinned commit, hold this text and define this symbol?"""
    text = "\n".join(source(hit.path)[hit.start - 1 : hit.end])
    name = hit.symbol.rsplit(".", 1)[-1]
    defined = not hit.symbol or hit.symbol == "<module>" or _defines(hit, name)
    return text == hit.text and defined


def _defines(hit: Hit, name: str) -> bool:
    tree = ast.parse("\n".join(source(hit.path)))
    return any(
        getattr(n, "name", None) == name and n.lineno <= hit.end and n.end_lineno >= hit.start for n in ast.walk(tree)
    )
