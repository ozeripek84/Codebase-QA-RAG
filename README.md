# Codebase-QA-RAG

New people in a code base ask where something is done, who uses it, and when it changed; a chat model that has not seen
the code guesses. This project answers from the repository itself, gives file and line (or the commit), and says "not found"
when a named thing does not exist.

*Independent portfolio work on a public repository; nothing comes from an employer.* The code asked about is
[Scrapy](https://github.com/scrapy/scrapy) 2.20.0, pinned to one commit:
199 Python files, cut into 2599 pieces.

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

## Results

**The model is small, on purpose.** The 33 of 52 are the work of the search and the list of callers; no language model is needed for them. `qwen2.5-coder:0.5b`, a very small model that runs on a laptop, added nothing to the right places. A larger model was not measured. I expect better sentences from one, but not better places where the search itself fails, as in questions that describe the code in other words.

52 questions, each labelled with the right file and function before any code was
written. In this table no language model is involved: the answer is the first place found, so every number can be
repeated.

| | Fixed-size pieces | Function pieces | + who calls whom |
|---|---|---|---|
| **Right answers**, of 52 | 23 | 27 | 33 |
| · where or how, described in other words, of 22 | 6 | 6 | 6 |
| · about a named function or class, of 8 | 4 | 8 | 8 |
| · who calls it, of 6 | 0 | 0 | 6 |
| · when it changed, of 6 | 6 | 6 | 6 |
| · about things that do not exist, of 10 | 7 | 7 | 7 |
| Right file among the first five, of 36 | 25 | 27 | 30 |
| Right function among the first five, of 36 | 23 | 26 | 29 |
| Cited places that are right | 31% | 40% | 60% |
| Lines the reader has to look at per place (median) | 26.0 | 14.5 | 15 |
| Processor time to build the index, seconds | 713 | 637 | same index |
| Time per question, ms | 38.8 | 34.8 | 32.4 |

**What this says.** Cutting by function helps, but less than its reputation: it finds the right file for
27 instead of 25 of
36 questions, which is too small a difference for this number of questions to be
sure. The clear gains are elsewhere. A piece that *is* a function has a name, so questions that name it are answered
every time, and the reader gets 14.5 lines instead of
26.0. For "Who calls this?" the first place found by search was
never right (0 of 6), because
the function itself matches better than its callers; that needs the list of calls.

**The weak spot.** When a question describes the code in other words ("Where are small preview versions of downloaded
pictures made?"), the first place is right for only 6 of
22. The right function is among the first five for
15. So for this kind of question the list of five is
useful, and the single answer is not yet.

### With a small language model

The same questions, with a small local model (`qwen2.5-coder:0.5b`) wording the answer and choosing which of the five
places to cite. If it names none, the program adds the best place found.

| | Fixed-size pieces | Function pieces | + who calls whom |
|---|---|---|---|
| Right answers, of 52 | 22 | 24 | 32 |
| · described in other words, of 22 | 5 | 3 | 5 |
| Cited places that are right | 29% | 31% | 58% |

The small model adds nothing to the right places. In the last column it worded 29
answers, named a place itself in 5, and was right in
1; the other right places come from the program. It also explains
things that do not exist: asked where the text of PDF files is extracted, it named an FTP download class. The rule that
the program adds a place was written after I saw that an earlier, stopped run gave most answers without one. "Right"
here is about the place only, not about the sentence. A larger model was not measured.

### Checks on the measurement

- **Every place is real.** Code compares each file and line range with the pinned commit:
  169 of
  169 hold exactly the text and define the function shown.
- **A shuffled index fails.** If each search result points to some other piece, described questions drop from
  15 to
  0 of 22 in
  the first five. Questions that name a function do not use this search and stay right.
- **Things that do not exist.** 7 of
  10 are answered with "not found". The misses are descriptions without a
  name, for example "How does it switch to another proxy when one gets blocked?". A
  similarity limit alone does not separate them. 1 of 36 questions with
  an answer was wrongly refused.
- **Only changed files are read again.** From commit `ae4c0cee1` to `4a421e451`, ten commits
  later, 30 of 199 files were read and
  774 of 2599 pieces written. The result is identical to
  a full build, and a second run reads 0 files.

## Four answers, as they came out

> **How is a class loaded when only its dotted path is known as text?**
> load_object in scrapy/utils/misc.py:64-96 (last changed in 58d85282c)

> **Who calls _redirect_url?**
> _redirect_url is called in:  
> - RedirectMiddleware.process_response in scrapy/downloadermiddlewares/redirect.py:225-263 (last changed in f0f6fd523)  
> - Response.follow_redirect in scrapy/http/response/__init__.py:310-333 (last changed in b1849344d)

> **When was Response.follow_redirect() added?**
> 540dd1386 (2026-10-16): Add Response.follow_redirect() (#8331)  
> scrapy/downloadermiddlewares/redirect.py  
> scrapy/http/response/__init__.py  
> scrapy/utils/url.py

> **What does RedisDupeFilter store?**
> Not found: RedisDupeFilter does not occur in this code base.

## Run it

```bash
git clone https://github.com/ozeripek84/Codebase-QA-RAG.git && cd Codebase-QA-RAG && uv sync
uv run codebase-qa "Who calls curl_to_request_kwargs?"   # the first run builds the index
uv run python evals/run.py                               # the whole table
```

The first question downloads Scrapy and a 67 MB model and then builds the index, which takes about
637 seconds of processor time; later questions take a moment.
`uv run python evals/run.py --words-only` needs no model and takes about a minute; CI runs it and compares the numbers.

## Bring your own model

No key is in this repository. The first table needs no language model: the answer is the place in the code. A model can word the answer. Copy `.env.example` to `.env` and fill in one of these:

```bash
# a local model with Ollama, free: this one was measured
LLM_PROVIDER=ollama
LLM_MODEL=qwen2.5-coder:0.5b

# OpenAI, or any service or server that speaks its format
LLM_PROVIDER=openai
LLM_MODEL=<model name>
OPENAI_BASE_URL=https://<host>/v1
OPENAI_API_KEY=<your key>

# Anthropic
LLM_PROVIDER=anthropic
LLM_MODEL=<model name>
ANTHROPIC_API_KEY=<your key>
```

```bash
uv run --env-file .env --group models codebase-qa "How is a class loaded when only its dotted path is known?"
uv run --env-file .env --group models python evals/run_model.py   # the table for your model
```

The table "With a small language model" was measured with `qwen2.5-coder:0.5b`. The other two ways are tested against a
stand-in server; no hosted model was measured.

## Design decisions, and what did not work

- **Python's own parser, no framework.** The code asked about is Python, so `ast` gives functions, classes, calls and
  line numbers. Everything is stored in one SQLite file, which also holds the word index.
- **Two searches, because each fails alone.** The word index misses questions in other words; the search by meaning
  (2599 pieces, a 67 MB model) does not know that a name must match exactly.
- **Common words pulled the word search off course.** In the first full run both searches counted the same. I chose a
  smaller weight for words on separate tuning questions, where the first place improved from
  5 to 8 of
  20. On the test questions the gain did not hold: the right file is among the
  first five for 27, before it was
  29. I kept the setting, because choosing it by the test
  result would make the test worthless.
- **Putting the class description in front of each method did not help**: 5
  instead of 8 first places on the tuning questions. Removed.
- **Commit messages answer "when did this change".** All 6 such questions
  were right, but they are easy: they were written from commit messages, so the wording is close.
- **Clock time was useless for the cost of the index.** On a busy laptop the same work took
  207.0 seconds in one run and
  670.2 in another, so the table shows processor time, scaled up from a
  sample.

## Limits

- One repository of 199 files, one language. Very large repositories and other languages
  were not measured.
- 52 questions, written with an AI assistant, as was the program. They were
  committed before the first line of code. With so few questions, differences of two or three mean little.
- Calls are matched by name only. Two methods with the same name are not told apart, and calls through variables or
  settings are not seen.
- "Right" means that the place shows the labelled function. Whether the sentence written by a model is true was not
  checked.

## Data and licences

[Scrapy](https://github.com/scrapy/scrapy) 2.20.0 is published under the BSD-3-Clause licence. It
is downloaded at run time and not copied into this repository; the saved model answers may quote a few words of it. The embedding model is
[bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) (MIT). Questions and labels were written for this project with an AI
assistant.
Code: MIT.
