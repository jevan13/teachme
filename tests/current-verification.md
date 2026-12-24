# TeachMe verification

## Study notebook UI and launcher commit checks

- All 83 regression tests passed with PostgreSQL and MCP integration enabled, with no skips. The run used `TEACHME_LLM_PROVIDER=openai`, matching the documented test setup. Model calls were mocked.
- The launcher parsed successfully. Four simulated readiness cases passed for a ready vLLM service, model-loading retries, container exit, and startup timeout.
- All three frontend JavaScript files passed syntax checks. Git whitespace checks passed.
- Desktop and mobile browser checks during the redesign covered example prompts, four cited chat answers, four paper previews, and draft recovery for multiple-choice and written answers.
- The refreshed student screenshots and 20-second recording replay sample responses in the real frontend. They are presentation checks, and do not establish live model quality.
- All local documentation file targets resolved. Existing Mermaid diagrams were unchanged by the redesign.
- The credential pattern scan found no matches among 103 commit-candidate files. The local `.env` remains ignored. New media contain only the sample study content.

The first test attempt inherited the local vLLM provider and failed because the model server had been stopped for cleanup. The explicit test-provider rerun passed. The earlier claim that the Python interpreter was missing came from sandbox access restrictions. The installed interpreter worked for this run.

## vLLM and follow-up checks

See the [provider comparison](provider-comparison.md) for the paired Qwen and OpenAI prompts, scores, latency, GPU memory, and Langfuse verification status.

| Check | Observed result |
| --- | --- |
| Regression suite | **83 tests passed with none skipped** after four overlapping tests were removed. The suite ran with PostgreSQL and MCP integration enabled. Coverage includes giving a hint without the answer and keeping a new comparison separate from the preceding topic. |
| Model serving | vLLM 0.11.2 served Qwen2.5-1.5B-Instruct on the RTX 4060. A direct velocity question returned **5 m/s east**. |
| Earlier provider smoke test | Both Qwen and OpenAI answered why molten sodium chloride conducts electricity and cited K324 03. Qwen declined the same warm-up in the later provider comparison. |
| Differentiation follow-ups | After asking for the derivative of x³, the user could ask “what about 3x²?” and “what about x⁴?” The replies gave **6x** and **4x³**, with K341 C1 citations. |
| Reaction rate and yield | Qwen explained that calcium carbonate powder reacted faster because of its larger exposed surface area. With either the reaction-rates chapter selected or all subjects open, the follow-up correctly reported the **same final amount of carbon dioxide** after both equal samples reacted completely with excess acid. The tutor widened retrieval when the first citation check failed and cited K324 10 in the verified reply. |
| Dataset validation | The validator checked **1,000 questions across 74 chapters** after the reaction-rates passage was added. |
| Hybrid retrieval | The rank-only rerun found the labelled evidence in the top three for **868/1,000** cases and in the top five for **943/1,000** cases. |
| First-time setup | The corpus command indexed **246 passages across 74 chapters** in a fresh database. The student API listed all five subjects, returned a cited formula, and reopened a generated paper. The admin API enforced authentication. |
| README | All eight images and internal links resolved, and all three Mermaid diagrams rendered. Four paper previews fit in one row at both tested widths. The Langfuse screenshot uses an opaque mask over Metadata. |

Earlier Qwen checks passed the xylem-to-phloem follow-up and a switch from Biology to Maths. The same sample found a wrong answer on a successive-percentage follow-up and a decline on a changed-time Physics follow-up. The checks above verify selected cases and the provider switch.

## Corpus baseline

The checks used the local PostgreSQL database `teachme_clean`, with 245 original passages across 74 chapters. The OpenAI checks used the configured TeachMe model. Each prompt in [the chat smoke test](chat-smoke-questions.txt) ran in a separate web API conversation with both filters left open.

### Results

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
| Langfuse telemetry | The local exporter captured the supervisor, query rewriting, retrieval, answer verification and OpenAI generation spans. The generation span recorded token usage, and the exported attributes did not contain the test question or answer. The observation API denied read access during this baseline. |

### Developer guide

The old 15-question benchmark required labelled excerpts from third-party notes. It stopped at the missing surds excerpt on the clean database. The [developer guide](../docs/development.md#run-tests-and-the-benchmark) now runs the benchmark for the bundled notes, which completed all 1,000 cases.

The PDF and FAISS checks used a PDF created temporarily for this run. Test conversations, quizzes, exam records, imports, and uploaded files were removed after the checks. The 10-question text file is the only sample needed for the regular chat smoke test.

### Baseline release checks

All 76 tests passed again with PostgreSQL and MCP enabled. The dataset validator confirmed 1,000 unique questions across 74 chapters. Python compilation and JavaScript syntax checks passed. All three Mermaid diagrams rendered to SVG, and the four README screenshots and documentation links resolved.
