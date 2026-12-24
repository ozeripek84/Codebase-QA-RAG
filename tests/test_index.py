"""Uses a tiny repository made on the spot, and a stand-in for the embedding model."""

import subprocess

import numpy as np
import pytest

from codebase_qa.answer import Answerer, names_in
from codebase_qa.gitrepo import Repo
from codebase_qa.index import Index


def fake_embed(texts):
    vectors = np.zeros((len(texts), 64), dtype=np.float32)
    for row, text in zip(vectors, texts, strict=True):
        for word in text.casefold().split():
            row[sum(map(ord, word)) % 64] += 1
    return vectors + 0.01


@pytest.fixture
def repo(tmp_path):
    def git(*args):
        subprocess.run(["git", "-C", str(tmp_path / "r"), *args], check=True, capture_output=True)

    def save(message, **files):
        for name, text in files.items():
            (tmp_path / "r/app" / f"{name}.py").write_text(text)
        git("add", "-A")
        git("-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-qm", message)

    (tmp_path / "r/app").mkdir(parents=True)
    git("init", "-q", "-b", "main")
    save("Add greeting", a="def greet(name):\n    return 'hello ' + name\n", b="LIMIT = 1\n")
    save("Use the greeting twice", b="from app.a import greet\n\n\ndef twice(n):\n    return greet(n) * 2\n")
    return Repo(tmp_path / "r", "app")


@pytest.fixture
def index(repo, tmp_path):
    made = Index(tmp_path / "i.db", fake_embed)
    made.update(repo, repo.commit("main"))
    return made


def rows(index):
    return set(index.db.execute("SELECT path, symbol, start, end, text, last_commit FROM pieces"))


def test_only_changed_files_are_read_and_the_result_is_the_same(repo, tmp_path, index):
    step = Index(tmp_path / "step.db", fake_embed)
    assert step.update(repo, repo.commit("main~1"))["files_read"] == 2
    kept = step.db.execute("SELECT id FROM pieces WHERE path = 'app/a.py'").fetchall()
    assert step.update(repo, repo.commit("main"))["files_read"] == 1
    assert step.db.execute("SELECT id FROM pieces WHERE path = 'app/a.py'").fetchall() == kept
    assert rows(step) == rows(index)
    assert step.update(repo, repo.commit("main"))["files_read"] == 0


def test_a_deleted_file_disappears(repo, index, tmp_path):
    (tmp_path / "r/app/a.py").unlink()
    git = ["git", "-C", str(tmp_path / "r"), "-c", "user.name=t", "-c", "user.email=t@example.org"]
    subprocess.run([*git, "commit", "-qam", "Drop greeting"], check=True)
    assert index.update(repo, repo.commit("main"))["files_removed"] == 1
    assert not index.named("greet")


def test_each_piece_knows_the_commit_that_last_changed_it(repo, index):
    last = dict(index.db.execute("SELECT symbol, last_commit FROM pieces"))
    assert last["greet"] == repo.commit("main~1")
    assert last["twice"] == repo.commit("main")


def test_answers_name_file_and_line(index):
    ask = Answerer(index).ask
    assert ask("What does greet() do?").hits[0].place == "app/a.py:1-2"
    assert [h.symbol for h in ask("Who calls greet()?").cited] == ["twice"]
    assert "nothing in this code base calls it" in ask("Who calls twice()?").text
    assert ask("Which commit added the greeting?").commits[0]["subject"] == "Add greeting"


def test_an_unknown_name_is_not_found(index):
    reply = Answerer(index).ask("What does send_letter do?")
    assert reply.kind == "not found" and "send_letter" in reply.text and not reply.hits


def test_a_model_can_only_cite_places_that_were_found(index):
    reply = Answerer(index).ask("What does greet() do?", lambda system, user: "It greets [1], see also [9].")
    assert [h.symbol for h in reply.cited] == ["greet"]


def test_no_answer_without_a_place(index):
    reply = Answerer(index).ask("What does greet() do?", lambda system, user: "It greets.")
    assert not reply.model_cited and reply.cited == reply.hits[:1]
    assert "app/a.py:1-2" in reply.text


def test_names_are_recognised():
    assert names_in("Who calls get_config or HttpError.reason in Scrapy, or run()?") == [
        "get_config",
        "HttpError.reason",
        "run",
    ]
    assert names_in("How are JSON files written?") == []
