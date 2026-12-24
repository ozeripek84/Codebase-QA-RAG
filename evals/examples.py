"""Asks the three example questions of the README and stores the answers as they come. Run evals/run.py first."""

import json

from common import RESULTS, ROOT
from run import STORE, write

from codebase_qa.answer import Answerer
from codebase_qa.index import Index, local_embedder

EXAMPLES = {
    "where": "How is a class loaded when only its dotted path is known as text?",
    "callers": "Who calls _redirect_url?",
    "change": "When was Response.follow_redirect() added?",
    "missing": "What does RedisDupeFilter store?",
}


def main() -> None:
    chosen = json.loads((RESULTS / "search.json").read_text(encoding="utf-8"))["tuning"]["function"]
    index = Index(STORE / "function.db", local_embedder(ROOT / ".cache/models"), chosen["word_weight"])
    answerer = Answerer(index, least_similarity=chosen["least_similarity"])
    answers = {name: {"question": q, "answer": answerer.ask(q).text} for name, q in EXAMPLES.items()}
    write("examples.json", answers)
    print(json.dumps(answers, indent=2))


if __name__ == "__main__":
    main()
