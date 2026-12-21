# TeachMe verification after the corpus and test-file updates

The checks used the local PostgreSQL database `teachme_clean`, with 245 original passages across 74 chapters. The OpenAI checks used the configured TeachMe model. Each prompt in [the chat smoke test](chat-smoke-questions.txt) ran in a separate web API conversation with both filters left open.

## Results

| Feature | Verified result |
| --- | --- |
| Automated regression suite | **76 passed, none skipped** with PostgreSQL integration enabled. Coverage included the seven tools over real MCP stdio, MCP search through FastAPI, checkpoints, interrupted-turn recovery, query rewriting, and marking. |
| Chat smoke test | **10 of 10** live answers matched the references and cited the expected chapter. The osmosis answer also cited the cell structure chapter. |
| Browser walkthrough | Headless Edge loaded the student and admin apps. The chat answer survived reload. Physics Paper 1 rendered all 40 questions, retained a draft choice across reload, and displayed the marked result. |
| Catalogue and filters | The student API listed **5 subjects and 74 chapters**. Differentiation returned **12x²** under A-Math C1 and declined under an unrelated Biology chapter. |
| Conversation history | A walk at **6 m/s east** became **3 m/s east** when the student doubled the time. Reload restored both turns and repeating the same turn ID did not duplicate it. |
| Unanswerable questions | TeachMe declined the flight-ticket question and the speed question that gave a time without a distance. The speed response still used the generic fallback instead of asking for distance. |
| Routing and local practice | “Create a Physics Paper 1 exam” opened the correct exam setup. The local velocity quiz accepted a correct answer for **2/2**. |
| Live AI practice and grading | OpenAI created a plant-cell osmosis question and verified its evidence. The submitted reference answer described the water potential gradient, water leaving the cell, and plasmolysis, and received **3/3**. Repeating the submission returned the saved grade. |
| Whole-subject exam papers | Papers 1 and 2 for all five subjects were generated, checked against the advertised formats, marked using one known correct answer or subpart per paper, and reloaded with the saved grade. |
| Chapter-specific AI exam | OpenAI generated a 10-question A-Math Paper 2 on differentiation and integration. Its first question asked for a derivative and tangent equation. The reference answer `dy/dx = 6x + 2` and `y = 8x − 4` earned **6/6** with the C1 citation. The paper reloaded successfully. |
| PDF upload and administration | A temporary PDF uploaded without being indexed. The admin API required authorization, returned the original bytes, and published it idempotently. TeachMe answered **5 m/s east** with **page 2** cited. Unpublishing and deletion worked independently. An invalid PDF was rejected. |
| Optional FAISS walkthrough | PDF extraction, chunking, embeddings, index build and search all ran with the temporary PDF. Page 2 ranked first. PostgreSQL migration worked twice without duplicating chunks. |
| Retrieval CLI | The chapter command found all 20 Physics chapters. Semantic search, keyword search, and hybrid search with cross-encoder reranking each returned only Kinematics passages when filtered to chapter 02. |
| Automated evaluation | The hybrid run found the labelled excerpt in **868/1,000** top-three results and **943/1,000** top-five results. A five-question live sample scored **1.000** faithfulness, **0.764** answer relevancy, **0.900** context precision, and **1.000** context recall using the pipeline’s graders. |
| Langfuse telemetry | The local exporter captured the supervisor, query rewriting, retrieval, answer verification and OpenAI generation spans. The generation span recorded token usage, and the exported attributes did not contain the test question or answer. Langfuse accepted the configured credentials, but its observation API denied the read, so dashboard visibility remains unverified. |

## Developer guide

The old 15-question benchmark required labelled excerpts from third-party notes. It stopped at the missing surds excerpt on the clean database. The [developer guide](../docs/development.md#run-tests-and-the-benchmark) now runs the benchmark for the bundled notes, which completed all 1,000 cases.

The PDF and FAISS checks used a PDF created temporarily for this run. Test conversations, quizzes, exam records, imports, and uploaded files were removed after the checks. The 10-question text file is the only sample needed for the regular chat smoke test.

## Pre-commit checks

All 76 tests passed again with PostgreSQL and MCP enabled. The dataset validator confirmed 1,000 unique questions across 74 chapters. Python compilation and JavaScript syntax checks passed. All three Mermaid diagrams rendered to SVG, and the four README screenshots and documentation links resolved.
