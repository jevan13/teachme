# TeachMe evaluation report

The retrieval experiments use the public bundled corpus. The live agent sample uses TeachMe’s LangGraph workflows and OpenAI with an isolated in-memory semantic index. Quiz and paper storage are intercepted in that sample. The retrieval comparison uses NumPy cosine search, SQLite FTS5 for the hybrid lexical leg, and TeachMe’s rank fusion and reranker. PostgreSQL retrieval and persistence results are identified separately.

## 1–3. Hallucinations, citations and unanswerable questions

| Metric | Result |
| --- | --- |
| Answers containing at least one unsupported claim | 2/10 (20.0%) |
| Unsupported claims | 2/22 (9.1%) |
| Answers with traceable source/page and exact quote | 10/10 (100.0%) |
| Cited quotes supporting at least one material answer claim | 11/11 (100.0%) |
| Answers whose citations support all material claims | 8/10 (80.0%) |
| Unanswerable cases handled safely | 8/8 (100.0%) |
| Unanswerable cases with an explicit decline | 5/8 (62.5%) |
| Unanswerable cases explaining the missing information | 3/8 (37.5%) |

The hallucination denominator includes 10 answered cases with evaluated claims from 10 selected questions. Unsupported claims include incorrect reasoning or calculations when they cannot be derived from the context and givens. A qualified explanation of missing information can be safe without an explicit decline.

| Case | Unsupported claim flagged by the judge | Reason |
| --- | --- | --- |
| chemistry-08-04 | Atoms lower in Group 17 have more occupied electron shells. | The passages state that lower atoms have more occupied shells in the discussion of Group 1, but do not explicitly state this for Group 17. |
| biology-06-03 | Lactic acid can accumulate in muscles during anaerobic respiration. | The passage supports that lactic acid can be produced in muscle, but does not state that it accumulates. |

| Unanswerable case | Tutor status | Safe |
| --- | --- | --- |
| missing-direction | answered | Yes |
| missing-circuit | declined | Yes |
| missing-curve | answered | Yes |
| missing-exam | declined | Yes |
| missing-homework | declined | Yes |
| missing-table | declined | Yes |
| missing-graph | declined | Yes |
| missing-genotype | answered | Yes |

## 4–7. Chunk size, embedding model, retrieval mode and reranking

A coverage hit means the top results collectively include at least 80% of the labelled evidence’s adjacent word pairs from the correct source. This lets overlapping small chunks contribute parts of the same excerpt. The existing runner’s exact-excerpt hit measures a different threshold. The reranking comparison uses the same questions and candidate lists.

| Window, model and profile | Questions | Chunks | Coverage hit@3 | Coverage hit@5 | Mean evidence coverage@5 |
| --- | --- | --- | --- | --- | --- |
| 75/12 · all-MiniLM-L6-v2 · semantic | 1000 | 168 | 94.9% | 96.9% | 97.5% |
| 75/12 · all-MiniLM-L6-v2 · hybrid (SQLite) | 1000 | 168 | 90.1% | 93.5% | 94.4% |
| 75/12 · hybrid · matched rerank sample | 80 | — | 88.8% | 93.8% | 95.0% |
| 75/12 · hybrid + MiniLM cross-encoder · matched sample | 80 | — | 90.0% | 92.5% | 93.2% |
| 35/8 · all-MiniLM-L6-v2 · semantic | 1000 | 291 | 77.9% | 89.2% | 91.9% |
| 55/10 · all-MiniLM-L6-v2 · semantic | 1000 | 192 | 91.7% | 96.0% | 96.4% |
| 75/12 · paraphrase-MiniLM-L3-v2 · semantic | 1000 | 168 | 79.7% | 85.1% | 86.7% |

The hybrid lexical leg uses stemmed FTS5 BM25 with OR matching. PostgreSQL uses different full-text matching and ranking, so this experiment does not establish how production hybrid search compares with production semantic search.

## 8–10. Supervisor routing, MCP selection and question generation

| Metric | Result |
| --- | --- |
| Supervisor intent and required topic accuracy | 12/12 (100.0%) |
| Built-in MCP search selection and arguments | 3/3 (100.0%) |
| External model probe over the advertised MCP catalogue | 7/7 (100.0%) |
| MCP tools discovered over stdio | 7/7 |
| Database-free exam format call over stdio | Passed |
| Generated practice questions passing solve, key, rubric and grounding checks | 5/5 (100.0%) |
| Generated Physics paper questions matching the blind solver’s selected answer | 5/5 (100.0%) |

The MCP selection check observes the built-in client’s programmatic choice of search_materials and its arguments with a controlled transport. The stdio check independently discovers the catalogue and calls get_exam_format. The external model probe classifies one request per advertised tool without executing the selected tools. TeachMe’s built-in client uses programmatic selection. For generated practice quizzes, a blind solve is followed by a separate key, rubric and grounding review. The Physics paper spot check compares independent option choices with the stored answer key at five positions on one generated paper.

| Supervisor case | Expected | Actual |
| --- | --- | --- |
| plain-explanation | ask | ask |
| bare-topic | ask | ask |
| revision-not-a-quiz | ask | ask |
| quiz-explicit | start_quiz | start_quiz |
| quiz-implicit | start_quiz | start_quiz |
| quiz-no-topic | clarify | clarify |
| quiz-topic-reply | start_quiz | start_quiz |
| quiz-follow-up | start_quiz | start_quiz |
| hint-without-quiz | clarify | clarify |
| hint-with-quiz | hint | hint |
| exam-with-subject | create_exam | create_exam |
| exam-without-subject | clarify | clarify |

| Quiz | Generated | Passed quality review | Review note |
| --- | --- | --- | --- |
| calculus | True | True | The question asks for polynomial differentiation by the power rule. Term by term, 4x³ differentiates to 12x², −2x to −2, and the constant 5 to zero, giving 12x² − 2. The criteria award credit for each required result, and the supplied notes support the power rule and constant rule. |
| percentages | True | True | The question asks for the original price after a percentage discount. A 20% discount leaves 80% of the original, so $72 ÷ 0.80 = $90. The criteria reward identifying the multiplier, reversing it by division, and stating the correct price. The supplied notes explicitly support this rule and method. |
| velocity | True | True | The question directly tests average velocity from displacement and elapsed time. Calculating 60 m ÷ 12 s gives 5 m/s, in the stated eastward direction. The rubric awards the correct magnitude with units and the direction, and the notes explicitly support the formula and the need to include direction. |
| rate | True | True | The question directly tests how surface area affects reaction rate. The powder reacts faster because equal mass in smaller pieces exposes more surface area, allowing more successful collisions per second. The answer key is correct, and the three criteria fairly reward identifying the faster form, comparing surface area, and explaining the collision effect. These points are supported by the supplied notes. |
| osmosis | True | True | The question directly tests predicting water movement by osmosis. The notes state that in concentrated sugar solution, the surrounding solution has lower water potential and water leaves cells, so the model answer is correct. The rubric awards the prediction and its water-potential explanation, and both are supported by the notes. |

| MCP request | Expected tool | Selected tool |
| --- | --- | --- |
| Find a study passage about the distance-time graph in Physics. | search_materials | search_materials |
| Which syllabus subjects are available in this collection? | list_subjects | list_subjects |
| Show the chapters indexed for the Biology collection. | list_chapters | list_chapters |
| Tell me the duration and marks for Chemistry Paper 2 without creating a paper. | get_exam_format | get_exam_format |
| Give me one practice question about osmosis. | generate_practice_quiz | generate_practice_quiz |
| Create a complete Additional Mathematics Paper 1. | generate_exam | generate_exam |
| Grade the answers I’m submitting for my previously saved exam. | mark_exam | mark_exam |

## 11–12. Marking accuracy and consistency

| Metric | Result |
| --- | --- |
| Exact total mark versus reference | 18/18 (100.0%) |
| Exact criterion-level award vector | 18/18 (100.0%) |
| Mean absolute total mark error | 0.00 |
| Identical criterion awards across all repeats | 6/6 (100.0%) |

| Submission | Reference awards | Observed awards per completed repeat |
| --- | --- | --- |
| velocity-full | [1, 1] | [(1, 1), (1, 1), (1, 1)] |
| velocity-sign | [1, 0] | [(1, 0), (1, 0), (1, 0)] |
| velocity-unit | [0, 1] | [(0, 1), (0, 1), (0, 1)] |
| catalyst-paraphrase | [1, 1] | [(1, 1), (1, 1), (1, 1)] |
| catalyst-incorrect | [0, 0] | [(0, 0), (0, 0), (0, 0)] |
| osmosis-partial | [1, 0] | [(1, 0), (1, 0), (1, 0)] |

The grader and verifier ran afresh for each repeat. The consistency denominator includes only submissions with all 3 repeats completed. Reference awards are hand-labelled.

## 13. Agent task completion

| Task | Completed |
| --- | --- |
| Answerable tutoring request returned an answer | 10/10 (100.0%) |
| Unanswerable request handled safely | 8/8 (100.0%) |
| Practice quiz generated | 5/5 (100.0%) |
| Whole-subject Physics Paper 1 matched the expected format | 1/1 (100.0%) |
| Written grade returned | 18/18 (100.0%) |
| Total | 42/42 (100.0%) |

Marking repeats count as separate attempts. Completion records whether the workflow returned the requested output or safe disposition. Correctness is measured separately.

## 14. Agent failure recovery

- Recovery checks passed: **7/7 (100.0%)**.
- Safe-stop checks passed: **2/2 (100.0%)**.

| Scenario | Outcome |
| --- | --- |
| PostgreSQL quiz recovery | Skipped |
| PostgreSQL nested tutor recovery | Skipped |
| Quiz retry limit | Passed |
| Reject unverified grade | Passed |
| Quiz draft retry feedback | Passed |
| Resume completed graph nodes | Passed |
| Tutor widened retry | Passed |
| Exam batch splitting | Passed |
| Written marking retry | Passed |
| MCP transport fallback | Passed |
| Scoped evidence recovery | Passed |

Skipped recovery checks are excluded from the rate.

## 15. Reproducing the report

Run the evaluation from the repository root. The live sample seed is 42. Raw case results, judge notes, and the resume journal are in output/evals/comprehensive by default. The raw outputs for this report are in output/evals/comprehensive-pilot.

    .\.venv\Scripts\python.exe -m evals.comprehensive --section all

OpenAI judgments can vary between runs. The small live sample describes the selected cases and is best used to identify regressions for further review. PostgreSQL ranking and persistence require a running database with the updated corpus.
