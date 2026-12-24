# Codebase-QA-RAG

**Work in progress:** the measurements are running; results will appear here when they are done.

New people in a code base ask where something is done, who uses it, and when it changed; a chat model that has not seen
the code guesses. This project answers from the repository itself, gives file and line for every answer, and says "not
found" when the thing does not exist.

*Independent portfolio work on a public repository; nothing comes from an employer.* The code asked about is
[Scrapy](https://github.com/scrapy/scrapy) {{repository.tag}}, pinned to one commit.
It is downloaded, not copied into this repository.

```mermaid
flowchart LR
    G[(git, pinned commit)] -->|only changed files| P[Cut by function<br/>and class]
    P --> W[Word index] & V[Index by meaning] & C[Who calls whom]
    G --> H[Commit messages]
    Q[Question] --> N{Names a thing<br/>that is not there?}
    N -->|yes| X[Not found]
    N -->|no| R{What is asked?}
    R -->|where, how| S[Both searches,<br/>merged]
    R -->|who calls| C
    R -->|when changed| H
    W & V --> S
    S & C & H --> A[Answer with<br/>file and line]
```

## Run it

```bash
git clone https://github.com/ozeripek84/Codebase-QA-RAG.git && cd Codebase-QA-RAG && uv sync
uv run pytest -q                                 # small tests, no download
uv run python evals/run.py --words-only          # downloads Scrapy, builds the word index, answers 52 questions
```

## Data and licences

[Scrapy](https://github.com/scrapy/scrapy) is published under the BSD-3-Clause licence. The questions in `data/` were
written for this project. Code: MIT.
