# Codebase-QA-RAG

New people in a code base ask where something is done, who uses it, and when it changed; a chat model that has not seen
the code guesses. This project answers from the repository itself, gives file and line (or the commit), and says "not found"
when a named thing does not exist.

*Independent portfolio work on a public repository; nothing comes from an employer.* The code asked about is
[Scrapy](https://github.com/scrapy/scrapy) {{repository.tag}}, pinned to one commit:
{{search.built.function.files}} Python files, cut into {{search.built.function.pieces}} pieces.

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

{{search.arms.fixed.answers.asked}} questions, each labelled with the right file and function before any code was
written. In this table no language model is involved: the answer is the first place found, so every number can be
repeated.

| | Fixed-size pieces | Function pieces | + who calls whom |
|---|---|---|---|
| **Right answers**, of {{search.arms.fixed.answers.asked}} | {{search.arms.fixed.answers.right}} | {{search.arms.function.answers.right}} | {{search.arms.neighbours.answers.right}} |
| · where or how, described in other words, of {{search.arms.fixed.by_kind.describe.asked}} | {{search.arms.fixed.by_kind.describe.right}} | {{search.arms.function.by_kind.describe.right}} | {{search.arms.neighbours.by_kind.describe.right}} |
| · about a named function or class, of {{search.arms.fixed.by_kind.name.asked}} | {{search.arms.fixed.by_kind.name.right}} | {{search.arms.function.by_kind.name.right}} | {{search.arms.neighbours.by_kind.name.right}} |
| · who calls it, of {{search.arms.fixed.by_kind.callers.asked}} | {{search.arms.fixed.by_kind.callers.right}} | {{search.arms.function.by_kind.callers.right}} | {{search.arms.neighbours.by_kind.callers.right}} |
| · when it changed, of {{search.arms.fixed.by_kind.change.asked}} | {{search.arms.fixed.by_kind.change.right}} | {{search.arms.function.by_kind.change.right}} | {{search.arms.neighbours.by_kind.change.right}} |
| · about things that do not exist, of {{search.arms.fixed.by_kind.absent.asked}} | {{search.arms.fixed.by_kind.absent.right}} | {{search.arms.function.by_kind.absent.right}} | {{search.arms.neighbours.by_kind.absent.right}} |
| Right file among the first five, of {{search.arms.fixed.code_questions}} | {{search.arms.fixed.right_file_in_top_5}} | {{search.arms.function.right_file_in_top_5}} | {{search.arms.neighbours.right_file_in_top_5}} |
| Right function among the first five, of {{search.arms.fixed.code_questions}} | {{search.arms.fixed.right_place_in_top_5}} | {{search.arms.function.right_place_in_top_5}} | {{search.arms.neighbours.right_place_in_top_5}} |
| Cited places that are right | {{search.arms.fixed.citations.rate|pct}} | {{search.arms.function.citations.rate|pct}} | {{search.arms.neighbours.citations.rate|pct}} |
| Lines the reader has to look at per place (median) | {{search.arms.fixed.median_lines_per_place}} | {{search.arms.function.median_lines_per_place}} | {{search.arms.neighbours.median_lines_per_place}} |
| Processor time to build the index, seconds | {{index_cost.fixed.cpu_seconds_for_all}} | {{index_cost.function.cpu_seconds_for_all}} | same index |
| Time per question, ms | {{search.latency_ms.fixed}} | {{search.latency_ms.function}} | {{search.latency_ms.neighbours}} |

**What this says.** Cutting by function helps, but less than its reputation: it finds the right file for
{{search.arms.function.right_file_in_top_5}} instead of {{search.arms.fixed.right_file_in_top_5}} of
{{search.arms.fixed.code_questions}} questions, which is too small a difference for this number of questions to be
sure. The clear gains are elsewhere. A piece that *is* a function has a name, so questions that name it are answered
every time, and the reader gets {{search.arms.function.median_lines_per_place}} lines instead of
{{search.arms.fixed.median_lines_per_place}}. For "Who calls this?" the first place found by search was
never right ({{search.arms.function.by_kind.callers.right}} of {{search.arms.function.by_kind.callers.asked}}), because
the function itself matches better than its callers; that needs the list of calls.

**The weak spot.** When a question describes the code in other words ("Where are small preview versions of downloaded
pictures made?"), the first place is right for only {{search.arms.neighbours.by_kind.describe.right}} of
{{search.arms.neighbours.by_kind.describe.asked}}. The right function is among the first five for
{{search.arms.neighbours.by_kind.describe.right_place_in_top_5}}. So for this kind of question the list of five is
useful, and the single answer is not yet.

### With a small language model

The same questions, with a small local model (`{{model.model}}`) wording the answer and choosing which of the five
places to cite. If it names none, the program adds the best place found.

| | Fixed-size pieces | Function pieces | + who calls whom |
|---|---|---|---|
| Right answers, of {{search.arms.fixed.answers.asked}} | {{model.arms.fixed.answers.right}} | {{model.arms.function.answers.right}} | {{model.arms.neighbours.answers.right}} |
| · described in other words, of {{search.arms.fixed.by_kind.describe.asked}} | {{model.arms.fixed.by_kind.describe.right}} | {{model.arms.function.by_kind.describe.right}} | {{model.arms.neighbours.by_kind.describe.right}} |
| Cited places that are right | {{model.arms.fixed.citations.rate|pct}} | {{model.arms.function.citations.rate|pct}} | {{model.arms.neighbours.citations.rate|pct}} |

The small model adds nothing to the right places. In the last column it worded {{model.arms.neighbours.worded_by_model.answers}}
answers, named a place itself in {{model.arms.neighbours.worded_by_model.with_own_place}}, and was right in
{{model.arms.neighbours.worded_by_model.own_place_right}}; the other right places come from the program. It also explains
things that do not exist: asked where the text of PDF files is extracted, it named an FTP download class. The rule that
the program adds a place was written after I saw that an earlier, stopped run gave most answers without one. "Right"
here is about the place only, not about the sentence. A larger model was not measured.

### Checks on the measurement

- **Every place is real.** Code compares each file and line range with the pinned commit:
  {{search.arms.neighbours.places_checked_against_commit.real}} of
  {{search.arms.neighbours.places_checked_against_commit.shown}} hold exactly the text and define the function shown.
- **A shuffled index fails.** If each search result points to some other piece, described questions drop from
  {{search.arms.neighbours.by_kind.describe.right_place_in_top_5}} to
  {{search.arms.shuffled.by_kind.describe.right_place_in_top_5}} of {{search.arms.shuffled.by_kind.describe.asked}} in
  the first five. Questions that name a function do not use this search and stay right.
- **Things that do not exist.** {{search.arms.neighbours.by_kind.absent.right}} of
  {{search.arms.neighbours.by_kind.absent.asked}} are answered with "not found". The misses are descriptions without a
  name, for example "How does it switch to another proxy when one gets blocked?". A
  similarity limit alone does not separate them. {{search.arms.neighbours.wrongly_not_found}} of {{search.arms.neighbours.code_questions}} questions with
  an answer was wrongly refused.
- **Only changed files are read again.** From commit `{{search.update.from}}` to `{{search.update.to}}`, ten commits
  later, {{search.update.update.files_read}} of {{search.update.update.files}} files were read and
  {{search.update.update.pieces_written}} of {{search.update.update.pieces}} pieces written. The result is identical to
  a full build, and a second run reads {{search.update.second_run_files_read}} files.

## Four answers, as they came out

> **{{examples.where.question}}**
> {{examples.where.answer}}

> **{{examples.callers.question}}**
> {{examples.callers.answer|quote}}

> **{{examples.change.question}}**
> {{examples.change.answer|quote}}

> **{{examples.missing.question}}**
> {{examples.missing.answer}}

## Run it

```bash
git clone https://github.com/ozeripek84/Codebase-QA-RAG.git && cd Codebase-QA-RAG && uv sync
uv run codebase-qa "Who calls curl_to_request_kwargs?"   # the first run builds the index
uv run python evals/run.py                               # the whole table
```

The first question downloads Scrapy and a 67 MB model and then builds the index, which takes about
{{index_cost.function.cpu_seconds_for_all}} seconds of processor time; later questions take a moment.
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

The table "With a small language model" was measured with `{{model.model}}`. The other two ways are tested against a
stand-in server; no hosted model was measured.

## Design decisions, and what did not work

- **Python's own parser, no framework.** The code asked about is Python, so `ast` gives functions, classes, calls and
  line numbers. Everything is stored in one SQLite file, which also holds the word index.
- **Two searches, because each fails alone.** The word index misses questions in other words; the search by meaning
  ({{search.built.function.pieces}} pieces, a 67 MB model) does not know that a name must match exactly.
- **Common words pulled the word search off course.** In the first full run both searches counted the same. I chose a
  smaller weight for words on separate tuning questions, where the first place improved from
  {{search.tuning.function.word_weights_tried.weight_100.first}} to {{search.tuning.function.word_weights_tried.weight_25.first}} of
  {{search.tuning.function.known_questions}}. On the test questions the gain did not hold: the right file is among the
  first five for {{search.arms.function.right_file_in_top_5}}, before it was
  {{search_equal_weights.arms.function.right_file_in_top_5}}. I kept the setting, because choosing it by the test
  result would make the test worthless.
- **Putting the class description in front of each method did not help**: {{tried_and_dropped.class_description.first}}
  instead of {{tried_and_dropped.without.first}} first places on the tuning questions. Removed.
- **Commit messages answer "when did this change".** All {{search.arms.neighbours.by_kind.change.asked}} such questions
  were right, but they are easy: they were written from commit messages, so the wording is close.
- **Clock time was useless for the cost of the index.** On a busy laptop the same work took
  {{search_equal_weights.built.function.seconds.embed_and_store}} seconds in one run and
  {{search.built.function.seconds.embed_and_store}} in another, so the table shows processor time, scaled up from a
  sample.

## Limits

- One repository of {{search.built.function.files}} files, one language. Very large repositories and other languages
  were not measured.
- {{search.arms.fixed.answers.asked}} questions, written with an AI assistant, as was the program. They were
  committed before the first line of code. With so few questions, differences of two or three mean little.
- Calls are matched by name only. Two methods with the same name are not told apart, and calls through variables or
  settings are not seen.
- "Right" means that the place shows the labelled function. Whether the sentence written by a model is true was not
  checked.

## Data and licences

[Scrapy](https://github.com/scrapy/scrapy) {{repository.tag}} is published under the {{repository.licence}} licence. It
is downloaded at run time and not copied into this repository; the saved model answers may quote a few words of it. The embedding model is
[bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) (MIT). Questions and labels were written for this project with an AI
assistant.
Code: MIT.
