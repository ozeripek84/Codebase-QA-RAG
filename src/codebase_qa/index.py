"""One SQLite file with the pieces of code, a word index, an index by meaning, and the commit history."""

import os
import re
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from codebase_qa import chunks
from codebase_qa.gitrepo import Repo

MODEL = "BAAI/bge-small-en-v1.5"
EMBED_CHARS = 1500  # the model reads at most 512 tokens anyway
STOPWORDS = frozenset(
    "a about all am an and any are as at be by can could did do does for from get gets give had has have here how i if "
    "in into is it its me my of on one or own should so than that the their them then there these they this to was we "
    "were what when where which who whose why will with would you your code function class defined".split()
)
SCHEMA = """
CREATE TABLE IF NOT EXISTS files (path PRIMARY KEY, blob, imports);
CREATE TABLE IF NOT EXISTS pieces (id INTEGER PRIMARY KEY, path, symbol, start, end, text, last_commit, vector BLOB);
CREATE INDEX IF NOT EXISTS pieces_path ON pieces (path);
CREATE TABLE IF NOT EXISTS calls (name, piece INTEGER);
CREATE INDEX IF NOT EXISTS calls_name ON calls (name);
CREATE VIRTUAL TABLE IF NOT EXISTS words USING fts5 (body, tokenize = 'porter unicode61');
CREATE TABLE IF NOT EXISTS commits (id INTEGER PRIMARY KEY, sha, date, subject, files);
CREATE VIRTUAL TABLE IF NOT EXISTS commit_words USING fts5 (body, tokenize = 'porter unicode61');
CREATE TABLE IF NOT EXISTS facts (name PRIMARY KEY, value);
"""

Embed = Callable[[list[str]], np.ndarray]


@dataclass(frozen=True)
class Hit:
    id: int
    path: str
    symbol: str
    start: int
    end: int
    text: str
    last_commit: str

    @property
    def place(self) -> str:
        return f"{self.path}:{self.start}-{self.end}"


def local_embedder(cache: Path = Path(".cache/models")) -> Embed:
    from fastembed import TextEmbedding

    threads = int(os.environ.get("EMBED_THREADS", 0)) or None  # None: all cores
    model = TextEmbedding(MODEL, cache_dir=str(cache), threads=threads)
    return lambda texts: np.array(list(model.embed(texts, batch_size=16)), dtype=np.float32)


def split_names(text: str) -> str:
    """Adds the parts of names: RetryMiddleware also counts as "Retry Middleware"."""
    parts = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|_", " ", text)
    return f"{text}\n{parts}"


def query_words(question: str) -> str:
    found = dict.fromkeys(re.findall(r"[^\W_]+", split_names(question).casefold()))
    return " OR ".join(f'"{w}"' for w in found if w not in STOPWORDS and len(w) > 1)


class Index:
    def __init__(self, path: Path, embed: Embed | None, word_weight: float = 1.0):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db, self.embed, self.word_weight = sqlite3.connect(path), embed, word_weight
        self.db.executescript(SCHEMA)
        self._matrix: tuple[np.ndarray, np.ndarray] | None = None

    def update(self, repo: Repo, commit: str, cut: str = "function") -> dict:
        """Bring the index to `commit`. Files whose content hash is known are not opened, parsed or embedded again."""
        begin, wanted = time.perf_counter(), repo.files(commit)
        known = dict(self.db.execute("SELECT path, blob FROM files"))
        changed = [p for p, blob in wanted.items() if known.get(p) != blob]
        removed = [p for p in known if p not in wanted]
        new: list[tuple[chunks.Chunk, str]] = []
        with self.db:
            for path in changed + removed:
                old = "SELECT id FROM pieces WHERE path = ?"
                self.db.execute(f"DELETE FROM words WHERE rowid IN ({old})", (path,))
                self.db.execute(f"DELETE FROM calls WHERE piece IN ({old})", (path,))
                self.db.execute("DELETE FROM pieces WHERE path = ?", (path,))
                self.db.execute("DELETE FROM files WHERE path = ?", (path,))
            for path in changed:
                source = repo.read(commit, path)
                blame = repo.blame(commit, path)
                cutter = chunks.by_function if cut == "function" else chunks.by_size
                for c in cutter(path, source):
                    new.append((c, max(blame[c.start - 1 : c.end])[1]))
                row = (path, wanted[path], "\n".join(chunks.imports(source)))
                self.db.execute("INSERT INTO files VALUES (?, ?, ?)", row)
            parsed = time.perf_counter()
            texts = [f"{c.path} {c.symbol}\n{c.text}"[:EMBED_CHARS] for c, _ in new]
            vectors = self.embed(texts) if self.embed and texts else [None] * len(texts)
            for (c, last), vector in zip(new, vectors, strict=True):
                blob = None if vector is None else (vector / np.linalg.norm(vector)).astype(np.float32).tobytes()
                row = (c.path, c.symbol, c.start, c.end, c.text, last, blob)
                piece = self.db.execute(
                    "INSERT INTO pieces (path, symbol, start, end, text, last_commit, vector) VALUES (?,?,?,?,?,?,?)",
                    row,
                ).lastrowid
                words = split_names(f"{c.path} {c.symbol} {c.text}")
                self.db.execute("INSERT INTO words (rowid, body) VALUES (?, ?)", (piece, words))
                self.db.executemany("INSERT INTO calls VALUES (?, ?)", [(name, piece) for name in c.calls])
            self._store_history(repo, commit)
            self.db.execute("INSERT OR REPLACE INTO facts VALUES ('commit', ?)", (commit,))
        self._matrix = None
        return {
            "files": len(wanted),
            "files_read": len(changed),
            "files_removed": len(removed),
            "pieces_written": len(new),
            "pieces": self.db.execute("SELECT count(*) FROM pieces").fetchone()[0],
            "seconds": {
                "read_parse_blame": round(parsed - begin, 1),
                "embed_and_store": round(time.perf_counter() - parsed, 1),
            },
        }

    def _store_history(self, repo: Repo, commit: str) -> None:
        self.db.execute("DELETE FROM commits")
        self.db.execute("DELETE FROM commit_words")
        for i, c in enumerate(repo.history(commit), 1):
            files = "\n".join(c["files"])
            self.db.execute(
                "INSERT INTO commits VALUES (?, ?, ?, ?, ?)", (i, c["commit"], c["date"], c["subject"], files)
            )
            self.db.execute("INSERT INTO commit_words (rowid, body) VALUES (?, ?)", (i, split_names(c["subject"])))

    # ------------------------------------------------------------------ search
    def _hits(self, ids: list[int]) -> list[Hit]:
        found = {}
        for i in ids:
            row = self.db.execute(
                "SELECT id, path, symbol, start, end, text, last_commit FROM pieces WHERE id = ?", (i,)
            ).fetchone()
            found[i] = Hit(*row)
        return [found[i] for i in ids]

    def by_words(self, question: str, k: int = 30) -> list[int]:
        query = query_words(question)
        if not query:
            return []
        return [r[0] for r in self.db.execute(
            "SELECT rowid FROM words WHERE words MATCH ? ORDER BY bm25(words), rowid LIMIT ?", (query, k)
        )]  # fmt: skip

    def by_meaning(self, question: str, k: int = 30) -> list[tuple[int, float]]:
        if self._matrix is None:
            rows = self.db.execute("SELECT id, vector FROM pieces WHERE vector IS NOT NULL ORDER BY id").fetchall()
            self._matrix = (
                np.array([r[0] for r in rows]),
                np.array([np.frombuffer(r[1], dtype=np.float32) for r in rows]),
            )
        ids, matrix = self._matrix
        if not len(ids) or self.embed is None:
            return []
        vector = self.embed([f"Represent this sentence for searching relevant passages: {question}"])[0]
        scores = matrix @ (vector / np.linalg.norm(vector))
        best = np.argsort(-scores, kind="stable")[:k]
        return [(int(ids[i]), float(scores[i])) for i in best]

    def named(self, name: str) -> list[int]:
        """Pieces that define `name`; "Class.method" and "method" both work."""
        return [r[0] for r in self.db.execute(
            "SELECT id FROM pieces WHERE symbol = ? OR symbol LIKE ? ESCAPE '\\' ORDER BY length(symbol), path, start",
            (name, "%." + name.replace("_", r"\_")),
        )]  # fmt: skip

    def mentions(self, name: str) -> bool:
        """Does this name occur anywhere in the code, as a whole word?"""
        likely = self.db.execute("SELECT text, path, symbol FROM pieces WHERE text LIKE ?", (f"%{name}%",))
        return any(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", f"{t} {p} {s}", re.I) for t, p, s in likely)

    def callers(self, name: str, k: int = 10) -> list[int]:
        """Pieces that call something of this name. Names only: two methods with the same name are not told apart."""
        return [r[0] for r in self.db.execute(
            "SELECT piece FROM calls JOIN pieces ON pieces.id = piece WHERE name = ? AND symbol != ? "
            "AND symbol NOT LIKE ? ORDER BY path, start LIMIT ?",
            (name, name, f"%.{name}", k),
        )]  # fmt: skip

    def search(self, question: str, names: list[str], k: int = 5) -> list[Hit]:
        """Exact names first, then both searches merged by rank (reciprocal rank fusion)."""
        points: dict[int, float] = {}
        meaning = [i for i, _ in self.by_meaning(question)]
        for ranking, weight in ((self.by_words(question), self.word_weight if meaning else 1), (meaning, 1)):
            for rank, i in enumerate(ranking):
                points[i] = points.get(i, 0) + weight / (60 + rank)
        merged = sorted(points, key=lambda i: (-points[i], i))
        exact = [i for name in names for i in self.named(name)[:3]]
        return self._hits(list(dict.fromkeys(exact + merged))[:k])

    def imports_of(self, path: str) -> str:
        return self.db.execute("SELECT imports FROM files WHERE path = ?", (path,)).fetchone()[0]

    def changes(self, question: str, k: int = 5) -> list[dict]:
        rows = self.db.execute(
            "SELECT sha, date, subject, files FROM commit_words JOIN commits ON commits.id = commit_words.rowid "
            "WHERE commit_words MATCH ? ORDER BY bm25(commit_words), commits.id LIMIT ?",
            (query_words(question) or '""', k),
        )
        return [{"commit": r[0], "date": r[1], "subject": r[2], "files": r[3].split("\n")} for r in rows]
