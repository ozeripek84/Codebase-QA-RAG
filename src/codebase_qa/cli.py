"""codebase-qa "Where is robots.txt checked?"   (the examined repository: data/repo.toml)"""

import argparse
import json
import tomllib
from pathlib import Path

from codebase_qa import models
from codebase_qa.answer import Answerer
from codebase_qa.gitrepo import Repo
from codebase_qa.index import Index, local_embedder


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question")
    parser.add_argument("--commit", help="bring the index to this commit first; only changed files are read")
    args = parser.parse_args()

    config = tomllib.loads(Path("data/repo.toml").read_text(encoding="utf-8"))
    repo = Repo.download(config["url"], Path(".cache/repo"), config["folder"])
    chosen = json.loads(Path("evals/results/search.json").read_text(encoding="utf-8"))["tuning"]["function"]
    index = Index(Path(".cache/index/cli.db"), local_embedder(), chosen["word_weight"])
    done = index.db.execute("SELECT value FROM facts WHERE name = 'commit'").fetchone()
    wanted = repo.commit(args.commit or (done[0] if done else config["commit"]))
    if not done or done[0] != wanted:
        report = index.update(repo, wanted)
        print(f"index: read {report['files_read']} of {report['files']} files\n")

    reply = Answerer(index, least_similarity=chosen["least_similarity"]).ask(args.question, models.load())
    print(reply.text)
    if reply.kind == "code":
        print("\nplaces:")
        for hit in reply.hits:
            print(f"  {hit.place}  {hit.symbol}  (last changed in {hit.last_commit[:9]})")


if __name__ == "__main__":
    main()
