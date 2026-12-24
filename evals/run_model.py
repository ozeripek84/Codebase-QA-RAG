"""The same questions, with a real model wording the answer and choosing which of the found places to cite.

    MODEL=openai:<name> OPENAI_BASE_URL=... OPENAI_API_KEY=... uv run --group models python evals/run_model.py

Run evals/run.py first: this uses the indexes it leaves behind.
"""

import json
import os
import statistics
import time

from common import QUESTIONS, RESULTS, ROOT
from run import STORE, score, show, write

from codebase_qa import models
from codebase_qa.answer import Answerer
from codebase_qa.index import Index, local_embedder


def main() -> None:
    setting = os.environ["MODEL"]
    model, seconds = models.load(setting), []

    def timed(system: str, user: str) -> str:
        start = time.perf_counter()
        text = model(system, user)
        seconds.append(time.perf_counter() - start)
        return text

    embed = local_embedder(ROOT / ".cache/models")
    limits = json.loads((RESULTS / "search.json").read_text(encoding="utf-8"))["tuning"]
    fixed = Index(STORE / "fixed.db", embed, limits["fixed"]["word_weight"])
    function = Index(STORE / "function.db", embed, limits["function"]["word_weight"])
    low = {k: v["least_similarity"] for k, v in limits.items()}
    answerers = {
        "fixed": Answerer(fixed, neighbours=False, least_similarity=low["fixed"]),
        "function": Answerer(function, neighbours=False, least_similarity=low["function"]),
        "neighbours": Answerer(function, least_similarity=low["function"]),
    }
    results = {"model": setting.removeprefix("openai:"), "questions": len(QUESTIONS), "arms": {}}
    for name, answerer in answerers.items():
        results["arms"][name] = score(answerer, timed)
        results["calls"], results["median_seconds"] = len(seconds), round(statistics.median(seconds), 1)
        write("model.json", results)
        show(name, results["arms"][name])


if __name__ == "__main__":
    main()
