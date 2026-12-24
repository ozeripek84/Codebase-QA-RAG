"""From a question to an answer with file and line. The places come from the index; a model only words the answer."""

import re
from dataclasses import dataclass

from codebase_qa.index import Hit, Index
from codebase_qa.models import Model

TOP = 5
CHANGES = re.compile(
    r"\b(when (was|did|were)|(which|what) (commit|change|release)|what (has )?changed|last changed)\b", re.I
)
CALLERS = re.compile(
    r"\b(who|what|which \w+) (calls?|uses?)\b|\bwhere (is|are) .+ (called|used)\b|\bcallers? of\b", re.I
)
SYSTEM = """You explain a code base. Use only the numbered pieces of code below.
Answer in one or two sentences and name the number of the piece that contains the answer, like this: [2]."""


@dataclass(frozen=True)
class Reply:
    kind: str  # "code", "callers", "changes" or "not found"
    text: str
    hits: tuple[Hit, ...] = ()  # the best places, best first
    cited: tuple[Hit, ...] = ()  # the places the answer points to
    commits: tuple[dict, ...] = ()
    model_cited: bool = False  # the model itself named a place that was found


def names_in(question: str) -> list[str]:
    """Words that can only be names from code: with _, with a capital inside, or followed by ()."""
    found = re.findall(r"(?<![\w-])([A-Za-z_]\w*(?:\.\w+)*)(\(\))?(?![\w-])", question)
    return [n for n, call in found if call or "_" in n or "." in n or re.search(r"[a-z][A-Z]|[A-Z]{2,}[a-z]", n)]


class Answerer:
    def __init__(self, index: Index, neighbours: bool = True, least_similarity: float = 0.0):
        self.index, self.neighbours, self.least_similarity = index, neighbours, least_similarity

    def ask(self, question: str, model: Model | None = None) -> Reply:
        names = names_in(question)
        unknown = [n for n in names if not self.index.mentions(n.rsplit(".", 1)[-1])]
        if unknown:
            return Reply("not found", f"Not found: {', '.join(unknown)} does not occur in this code base.")
        if CHANGES.search(question):
            return self._changes(question)
        if self.neighbours and names and CALLERS.search(question):
            return self._callers(names[0])
        meaning = self.index.by_meaning(question, 1)
        if not names and meaning and meaning[0][1] < self.least_similarity:
            return Reply("not found", "Not found: nothing in this code base is close enough to the question.")
        hits = self.index.search(question, names, TOP)
        if not hits:
            return Reply("not found", "Not found.")
        if model is None:
            return Reply("code", self._describe(hits[0]), tuple(hits), (hits[0],))
        text = model(SYSTEM, f"{self._context(hits)}\n\nQuestion: {question}")
        numbers = [int(n) for n in re.findall(r"\[(\d+)\]", text)]
        cited = tuple(hits[n - 1] for n in dict.fromkeys(numbers) if 1 <= n <= len(hits))
        if not cited:  # no answer without a place: fall back on the best one found
            text += f"\nBest place found: {self._describe(hits[0])}"
        return Reply("code", text, tuple(hits), cited or (hits[0],), model_cited=bool(cited))

    def _describe(self, hit: Hit) -> str:
        name = f"{hit.symbol} in " if hit.symbol else ""
        return f"{name}{hit.place} (last changed in {hit.last_commit[:9]})"

    def _callers(self, name: str) -> Reply:
        hits = self.index._hits(self.index.callers(name.rsplit(".", 1)[-1]))
        if not hits:
            return Reply("callers", f"{name} exists, but nothing in this code base calls it by name.")
        text = f"{name} is called in:\n" + "\n".join(f"- {self._describe(h)}" for h in hits)
        return Reply("callers", text, tuple(hits), tuple(hits))

    def _changes(self, question: str) -> Reply:
        commits = self.index.changes(question)
        if not commits:
            return Reply("not found", "Not found: no commit message matches.")
        first = commits[0]
        text = f"{first['commit'][:9]} ({first['date']}): {first['subject']}\n" + "\n".join(first["files"][:5])
        return Reply("changes", text, commits=tuple(commits))

    def _context(self, hits: list[Hit]) -> str:
        blocks = []
        for n, hit in enumerate(hits, 1):
            block = f"[{n}] {hit.place} {hit.symbol}\n{hit.text[:1200]}"
            if self.neighbours and n == 1 and hit.symbol:
                callers = self.index._hits(self.index.callers(hit.symbol.rsplit(".", 1)[-1], 3))
                block += "\nCalled by: " + (", ".join(f"{c.symbol} ({c.path})" for c in callers) or "nothing by name")
                block += "\nImports of this file: " + self.index.imports_of(hit.path).replace("\n", "; ")[:400]
            blocks.append(block)
        return "\n\n".join(blocks)
