# TeachMe ground-truth dataset

[`ground-truth.jsonl`](ground-truth.jsonl) contains 1,000 answerable SEC G3 questions. The main unit of coverage is a syllabus chapter. Each subject has 200 questions and chapter totals within a subject differ by at most one.

| Subject | Chapters | Questions | Questions per chapter |
| --- | ---: | ---: | ---: |
| Additional Mathematics | 10 | 200 | 20 |
| Mathematics | 18 | 200 | 11–12 |
| Physics | 20 | 200 | 10 |
| Chemistry | 12 | 200 | 16–17 |
| Biology | 14 | 200 | 14–15 |

Each line gives the question, subject and chapter, expected answer, required details, evidence and difficulty. For longer responses, the required details list records the distinct points to grade. Equivalent units, expressions and wording can still satisfy the reference. Easy questions typically ask for recall or a direct calculation. Medium questions apply a rule to a situation. Hard questions combine steps or ask for an explanation under stated conditions.

The evidence excerpts come from the bundled [TeachMe starter notes](../data/sec-g3-2027/starter-notes.json). The corpus now includes reference material for the 29 chapters that previously had no bundled notes. The question set includes worked numerical variants as well as direct and applied concept questions. Keep records with the same `evidence_group` together when creating a development or holdout split. Nearby variants can otherwise make the holdout easier.

## Validate from the repository root

```powershell
.\.venv\Scripts\python.exe -m evals.validate
```

The validator checks IDs, duplicate questions, syllabus labels, answer fields, difficulty, balance, evidence groups and whether each exact supporting excerpt survives TeachMe's chunking. During authoring, an independent check recomputed or symbolically verified 558 parameterised examples across 125 problem families. The remaining 442 items were individually authored and reviewed against their reference notes. Difficulty levels are editorial judgments.

An existing TeachMe database needs the updated bundled notes before you measure retrieval or answer accuracy against this dataset. From the repository root, refresh those notes using the corpus command. The supplied ground truth is for an evaluation run and should stay out of the search index.

```powershell
.\.venv\Scripts\python.exe -m teachme.sec_corpus .\data\sec-g3-2027 --refresh-starter-notes
```

See the [corpus setup guide](../data/sec-g3-2027/README.md) to build a fresh database.

## Run the evaluation

Run these commands from the repository root. The runner checks that the selected questions' labelled evidence is present in the active PostgreSQL database before it starts. Use a database with the current bundled notes and keep its corpus fixed for the duration of a run.

```powershell
# Compare retrieval settings on the same deterministic 50-question sample, with no OpenAI calls.
.\.venv\Scripts\python.exe -m evals.run --mode rank-only --profile hybrid --limit 50 --output output/evals/hybrid-rank
.\.venv\Scripts\python.exe -m evals.run --mode rank-only --profile hybrid-rerank --limit 50 --output output/evals/reranked-rank

# Score context precision and recall without generating tutor answers.
.\.venv\Scripts\python.exe -m evals.run --mode retrieval --limit 10 --output output/evals/context-baseline

# Measure all four metrics with the normal tutoring graph and PostgreSQL retrieval.
.\.venv\Scripts\python.exe -m evals.run --mode live --limit 5 --output output/evals/live-baseline
```

Each command requires an explicit sample size, one or more `--id` values, or `--all`. `--limit` rotates through the subjects using a reproducible sample controlled by `--seed`. The default run is unfiltered, with the same question available to TeachMe as in a new chat. Add `--scoped` for a separate subject-and-chapter-filtered experiment. The runner defaults to hybrid search with five passages. Use `--profile`, `--top-k`, and `--no-rewrite` to compare settings. In `live` mode, the model can still rewrite during the normal recovery step even with initial rewriting disabled.

The live mode runs the Auto routing and tutoring nodes without starting the web server. It uses the direct PostgreSQL retriever and stops before generating any misrouted quiz or exam. It uses no prior conversation turns. The retrieval mode uses local rewriting and sends the question and retrieved passages to the context judge. The live mode adds OpenAI calls for the chat workflow and up to three judge calls per answered question. Use `--judge-model` to select a structured-output-capable judge and keep that model fixed across comparisons.

| Metric | Calculation |
| --- | --- |
| Faithfulness | Share of distinct factual claims in the answer that the judge can derive from the actual answer context and the question's givens. |
| Answer relevancy | Average cosine similarity between the original question and three questions a judge generates from the answer alone. Scores are clipped to 0–1. A noncommittal answer receives zero when judged. |
| Context precision | Average precision across the ranked passages the judge considers useful for the reference answer. A useful passage at rank 1 contributes more than one buried below irrelevant passages. |
| Context recall | Share of the dataset's required answer details that the judge can derive from the passages together and the question's givens. |

These are project-local implementations based on the Ragas definitions. Context recall uses this dataset's hand-authored required details as the reference claims. The runner also records whether the exact labelled excerpt appears in the first retrieval pass at ranks 3 and 5. In live mode, the four metrics use the last context actually sent to the answer model, including any widened retry. A direct grounded answer uses the passage behind that answer. An empty retrieval scores zero for both context metrics. A declined answer has no faithfulness or answer relevancy score, and the summary separately shows how often TeachMe answered. The metrics and counts include their own denominators. [Ragas metric definitions](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/)

The run directory contains `summary.json`, `results.jsonl`, and a SQLite journal. The summary includes overall, subject, chapter, and difficulty metrics. The detailed report includes retrieved passages, prompts' evidence, citations, judge verdicts, judge models, and judge token usage. The manifest records the dataset and implementation hashes, selected IDs, active database collection fingerprints, and settings. The repository ignores reports under `output/`. The reports can contain excerpts from your active study corpus.

To resume, repeat the exact command with the same directory. Completed capture and judge stages are reused independently. A failed stage is reported and retried on the next invocation. If the data, corpus fingerprint, code, or settings changed, select a new output directory. For a fresh run with the same configuration, also use a new output directory. Compare scores on the same question IDs, and review some judge explanations before treating small score changes as meaningful.

## Extended experiments and Markdown report

The [evaluation report](evaluation-report.md) includes the retrieval comparisons and labelled tutor and agent checks. The extended suite uses all 1,000 questions for the local retrieval experiments and a smaller fixed sample for live tutoring and marking. It keeps the reference scenarios in [agent-cases.json](agent-cases.json). The retrieval experiments keep the tested indexes separate from the application database.

```powershell
.\.venv\Scripts\python.exe -m evals.comprehensive --section all --output output/evals/new-run
.\.venv\Scripts\python.exe -m evals.comprehensive --section report --output output/evals/new-run --report output/evals/new-run/report.md
```

Use one of `retrieval`, `live`, `verification`, `tool-choice`, or `paper-check` to run an individual section. Only the live, external tool-choice, and generated-paper answer checks use OpenAI. The retrieval experiment loads the embedding models and cross-encoder locally after their weights are cached. The live section resumes its individual agent stages from a SQLite journal. Use a fresh output directory after changing the code, inputs, or settings.
