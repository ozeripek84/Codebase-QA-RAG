"""Builds the indexes and answers all questions with each of them, without a model.

uv run python evals/run.py               # everything: about 67 MB model download, some minutes
uv run python evals/run.py --words-only  # what CI runs: no model at all, must give the committed numbers
"""

import json
import random
import shutil
import statistics
import sys
import time

from common import COMMIT, QUESTIONS, RESULTS, ROOT, TUNING, is_right, really_there, repo

from codebase_qa.answer import Answerer, Reply
from codebase_qa.index import Index, local_embedder

STORE = ROOT / ".cache/index"
OLD = f"{COMMIT}~10"


def right_answer(question: dict, reply: Reply) -> bool:
    labels, kind = question["answers"], question["kind"]
    if kind == "absent":
        return reply.kind == "not found"
    if kind == "change":
        return bool(reply.commits) and reply.commits[0]["commit"].startswith(question["commit"])
    if kind == "callers":  # every caller named, and nothing else
        found = [any(is_right(h, [label]) for h in reply.cited) for label in labels]
        return all(found) and all(is_right(h, labels) for h in reply.cited)
    return bool(reply.cited) and is_right(reply.cited[0], labels)


def score(answerer: Answerer, model=None) -> dict:
    kinds: dict[str, dict] = {}
    file_hits = place_hits = asked = cited = cited_right = real = shown = false_not_found = 0
    wrong, replies, lengths = [], [], []
    worded = {"answers": 0, "with_own_place": 0, "own_place_right": 0}  # answers written by a model
    for q in QUESTIONS:
        reply = answerer.ask(q["question"], model)
        ok = right_answer(q, reply)
        entry = kinds.setdefault(q["kind"], {"asked": 0, "right": 0, "right_place_in_top_5": 0})
        entry["asked"] += 1
        entry["right"] += ok
        labels = [a for a in q["answers"] if "::" in a]
        entry["right_place_in_top_5"] += any(is_right(h, labels) for h in reply.hits[:5])
        wrong += [] if ok else [q["id"]]
        shown += len(reply.hits)
        lengths += [h.end - h.start + 1 for h in reply.hits]
        real += sum(map(really_there, reply.hits))
        if q["kind"] in ("describe", "name", "callers"):
            asked += 1
            top = reply.hits[:5]
            file_hits += any(h.path == label.split("::")[0] for h in top for label in q["answers"])
            place_hits += any(is_right(h, q["answers"]) for h in top)
            cited += len(reply.cited)
            cited_right += sum(is_right(h, q["answers"]) for h in reply.cited)
            false_not_found += reply.kind == "not found"
            if model and reply.kind == "code":
                worded["answers"] += 1
                worded["with_own_place"] += reply.model_cited
                worded["own_place_right"] += reply.model_cited and ok
        replies.append({"id": q["id"], "right": ok, "text": reply.text, "cited": [h.place for h in reply.cited]})
    result = {
        "code_questions": asked,
        "right_file_in_top_5": file_hits,
        "right_place_in_top_5": place_hits,
        "wrongly_not_found": false_not_found,
        "answers": {"asked": len(QUESTIONS), "right": len(QUESTIONS) - len(wrong), "wrong_ids": wrong},
        "by_kind": kinds,
        "citations": {"given": cited, "right": cited_right, "rate": round(cited_right / max(cited, 1), 3)},
        "places_checked_against_commit": {"shown": shown, "real": real},
        "median_lines_per_place": statistics.median(lengths),
    }
    return result | ({"worded_by_model": worded, "replies": replies} if model else {})


def tune(index: Index) -> dict:
    """Chooses two settings on the tuning questions, which are not in the test.

    word_weight: how much the word search counts next to the search by meaning.
    least_similarity: below this the answer is "not found".
    """
    known, tried = [t for t in TUNING if t["in_code"]], {}
    for weight in (0.0, 0.25, 0.5, 1.0):
        index.word_weight = weight
        right = [[is_right(h, t["answers"]) for h in index.search(t["question"], [])] for t in known]
        name = f"weight_{round(weight * 100)}"
        tried[name] = {"first": sum(r[0] for r in right), "in_top_5": sum(map(any, right))}
    chosen = max(tried, key=lambda w: (tried[w]["first"] + tried[w]["in_top_5"], int(w.split("_")[1])))
    index.word_weight = int(chosen.split("_")[1]) / 100

    best = [(index.by_meaning(t["question"], 1)[0][1], t["in_code"]) for t in TUNING]

    def mistakes(limit: float) -> int:
        return sum((s >= limit) != in_code for s, in_code in best)

    limit = min((s for s, _ in best), key=lambda s: (mistakes(s), s))
    return {
        "word_weight": index.word_weight,
        "word_weights_tried": tried,
        "known_questions": len(known),
        "least_similarity": round(limit - 0.00005, 4),
        "questions": len(TUNING),
        "mistakes_on_them": mistakes(limit),
    }


def shuffled(index: Index) -> Index:
    """Negative control: every search result points to some other piece."""
    ids = [r[0] for r in index.db.execute("SELECT id FROM pieces ORDER BY id")]
    other = dict(zip(ids, random.Random(7).sample(ids, len(ids)), strict=True))
    words, meaning, copy = index.by_words, index.by_meaning, object.__new__(Index)
    copy.__dict__ = dict(index.__dict__)
    copy.by_words = lambda q, k=30: [other[i] for i in words(q, k)]
    copy.by_meaning = lambda q, k=30: [(other[i], s) for i, s in meaning(q, k)]
    return copy


def latency(answerers: dict[str, Answerer], rounds: int = 5) -> dict:
    """Milliseconds per question; the methods take turns, and the fastest round of each question counts."""
    best: dict[tuple, float] = {}
    for _ in range(rounds):
        for q in QUESTIONS:
            for name, answerer in answerers.items():
                start = time.perf_counter()
                answerer.ask(q["question"])
                took = (time.perf_counter() - start) * 1000
                best[name, q["id"]] = min(took, best.get((name, q["id"]), took))
    return {n: round(statistics.median(v for (m, _), v in best.items() if m == n), 1) for n in answerers}


def pieces(index: Index) -> set[tuple]:
    return set(index.db.execute("SELECT path, symbol, start, end, text, last_commit FROM pieces"))


def write(name: str, data: dict) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def show(name: str, r: dict) -> None:
    print(
        f"{name:<26} file@5 {r['right_file_in_top_5']}/{r['code_questions']}  place@5 {r['right_place_in_top_5']}  "
        f"answers {r['answers']['right']}/{r['answers']['asked']}  "
        + " ".join(f"{k} {v['right']}/{v['asked']}" for k, v in r["by_kind"].items()),
        flush=True,
    )


def main() -> None:
    shutil.rmtree(STORE, ignore_errors=True)
    words = Index(STORE / "words.db", None)
    built = {"words": words.update(repo(), COMMIT)}
    words_result = score(Answerer(words))
    show("words only", words_result)
    write("words_only.json", words_result)
    if "--words-only" in sys.argv:
        checked = words_result["places_checked_against_commit"]
        sys.exit(None if checked["shown"] == checked["real"] else "a cited place does not exist in the pinned commit")

    embed = local_embedder(ROOT / ".cache/models")
    embed(["warm up"])
    fixed, function = Index(STORE / "fixed.db", embed), Index(STORE / "function.db", embed)
    built["fixed"] = fixed.update(repo(), COMMIT, cut="size")
    built["function"] = function.update(repo(), COMMIT)
    print(json.dumps(built), flush=True)
    limits = {"fixed": tune(fixed), "function": tune(function)}
    low = {k: v["least_similarity"] for k, v in limits.items()}
    answerers = {
        "fixed": Answerer(fixed, neighbours=False, least_similarity=low["fixed"]),
        "function": Answerer(function, neighbours=False, least_similarity=low["function"]),
        "neighbours": Answerer(function, least_similarity=low["function"]),
    }
    arms = {name: score(a) for name, a in answerers.items()}
    arms["shuffled"] = score(Answerer(shuffled(function), least_similarity=low["function"]))
    for name, r in arms.items():
        show(name, r)

    step = Index(STORE / "step.db", embed)
    full, update = step.update(repo(), repo().commit(OLD)), step.update(repo(), COMMIT)
    same = pieces(step) == pieces(function)
    again = step.update(repo(), COMMIT)
    write("search.json", {
        "commit": COMMIT, "built": built, "tuning": limits, "arms": arms, "latency_ms": latency(answerers),
        "update": {"from": repo().commit(OLD)[:9], "to": COMMIT[:9], "full": full, "update": update,
                   "same_as_full_index": same, "second_run_files_read": again["files_read"]},
    })  # fmt: skip
    print(json.dumps({"full": full, "update": update, "same": same, "again": again["files_read"], **limits}))


if __name__ == "__main__":
    main()
