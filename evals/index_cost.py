"""What does it cost to build the index with each cut? Measured in processor time, on a sample of the files.

    uv run python evals/index_cost.py

Clock time was useless on a shared machine: the same work took between two and nine minutes. Processor time counts only
the work of this program. The two cuts take turns on the same files, and the result is scaled up to all pieces.
"""

import random
import statistics
import time

from common import COMMIT, ROOT, repo, source
from run import write

from codebase_qa.chunks import by_function, by_size
from codebase_qa.index import EMBED_CHARS, local_embedder

SAMPLE, ROUNDS = 60, 3  # pieces per round


def main() -> None:
    embed = local_embedder(ROOT / ".cache/models")
    embed(["warm up"])
    pieces = {"fixed": [], "function": []}
    for path in repo().files(COMMIT):
        text = "\n".join(source(path))
        pieces["fixed"] += [f"{c.path} \n{c.text}"[:EMBED_CHARS] for c in by_size(path, text)]
        pieces["function"] += [f"{c.path} {c.symbol}\n{c.text}"[:EMBED_CHARS] for c in by_function(path, text)]
    rng, per_piece = random.Random(7), {"fixed": [], "function": []}
    for _ in range(ROUNDS):
        for cut, texts in pieces.items():
            sample = rng.sample(texts, SAMPLE)
            start = time.process_time()
            embed(sample)
            per_piece[cut].append((time.process_time() - start) / SAMPLE)
    result = {
        cut: {
            "pieces": len(texts),
            "characters": sum(map(len, texts)),
            "cpu_ms_per_piece": round(statistics.median(per_piece[cut]) * 1000),
            "cpu_seconds_for_all": round(statistics.median(per_piece[cut]) * len(texts)),
        }
        for cut, texts in pieces.items()
    }
    write("index_cost.json", result)
    print(result)


if __name__ == "__main__":
    main()
