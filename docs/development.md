# TeachMe developer guide

## Web workflows

- **Tutor** lets students filter passages by subject and chapter. Conversation context helps resolve follow-up questions. The app checks quoted excerpts against the current retrieved passages before showing citations.
- **Practice quiz** starts with a command such as “Quiz me on average velocity.” If the topic is missing, TeachMe asks for one. “Give me a hint” uses the active quiz. The local velocity template works when indexed notes contain the formula. Other topics use an examiner and a verifier.
- **Exams** supports Papers 1 and 2 in all five subjects. “Create a Physics exam Paper 1” opens setup from chat. **Resume last paper** restores the generated paper and its grade. The browser keeps an in-progress answer draft.
- **Web chat persistence** restores the latest conversation in the same browser, including messages, quiz context, and filters. TeachMe uses up to five recent answers in the current subject and chapter for follow-ups. If a reply is interrupted, resend the saved message to recover its checkpoint.

| Subjects | Paper 1 | Paper 2 |
| --- | --- | --- |
| Physics, Chemistry, Biology | 40 MCQs, 40 marks, 60 minutes | 70 marks in compulsory Section A and 10 from one of two Section B questions, 105 minutes |
| Mathematics | 26 short-answer questions, 90 marks, 135 minutes | 10 written questions ending in a real-world application, 90 marks, 135 minutes |
| Additional Mathematics | 13 written questions, 90 marks, 135 minutes | 10 written questions, 90 marks, 135 minutes |

Local written papers award marks for supported results and short responses by subpart. Blank compulsory parts earn zero. Chapter-filtered exam requests and previously saved AI-generated written papers can use OpenAI. [SEAB 2027 G3 syllabuses](https://www.seab.gov.sg/secondary-education-certificate-sec/g3-syllabuses-for-school-candidates-2027/)

## Student API

With PostgreSQL running, launch the student app on its own from the repository root.

```powershell
.\.venv\Scripts\python.exe -m uvicorn teachme.api:app --reload --reload-dir teachme --host 127.0.0.1 --port 8000
```

The [student API docs](http://127.0.0.1:8000/docs) provide the request schemas while the app is running.

| Endpoint | Purpose |
| --- | --- |
| `GET /documents`, `POST /documents` | List searchable collections or upload a PDF in the multipart `file` field for review. |
| `POST /ask`, `POST /study` | Ask a grounded question or use automatic routing, practice generation, or marking. |
| `POST /conversations`, `GET /conversations/{conversation_id}` | Start or reopen a web conversation. |
| `POST /conversations/{conversation_id}/turns` | Send a message with a client-generated UUID. Retry an interrupted turn with the same message and UUID. |
| `GET /exams/formats`, `POST /exams` | Inspect paper formats or generate a paper. |
| `GET /exams/{exam_id}`, `POST /exams/{exam_id}/mark` | Restore or mark a paper. Submit option letters for MCQs and objects keyed by part label for structured questions. |

## Publish PDFs with the admin API

Start PostgreSQL using the [setup instructions](../README.md#run-locally) and run this in a separate PowerShell terminal.

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -m teachme.config
& $python -m uvicorn teachme.admin_api:app --host 127.0.0.1 --port 8001
```

Open [TeachMe Admin](http://127.0.0.1:8001/docs) and use **Authorize** with `TEACHME_ADMIN_TOKEN` from the project’s `.env`. The student app accepts PDFs up to 20 MB. Publishing requires a readable text layer. Use the [test PDF](../tests/fixtures/teachme-integration-test.pdf) to verify the workflow.

| Endpoint | Purpose |
| --- | --- |
| `GET /uploads`, `POST /uploads` | List uploads or save a PDF for review. |
| `GET /uploads/{document_id}`, `DELETE /uploads/{document_id}` | Download or delete the saved file. |
| `GET /indexed-documents`, `PUT /indexed-documents/{document_id}` | List published documents or publish an upload to search. |
| `DELETE /indexed-documents/{document_id}` | Unpublish a document from search. |

Upload the test PDF and verify it stays out of search until published. Repeating the publish request should leave one collection. Select that collection in Chat and ask “What is the average velocity if the displacement is 20 m east in 4 s?” Expect **5 m/s east** with page 1 cited. Follow up with “Which quantity is divided by which?” Expect **displacement divided by elapsed time**. Unpublish it before deleting the saved file to verify both actions independently.

## Query rewriting

TeachMe maps common spellings of standalone power-rule questions to one search form. For example, “how to differentiate x^3” and “What is the derivative of x cubed?” search for the same differentiation rule. The answer prompt keeps the question as typed so the tutor can apply the retrieved rule to the original example.

## Inspect a study turn in Langfuse

Set `LANGFUSE_TRACING_ENABLED=true` in `.env` alongside the Langfuse project credentials, then start or restart TeachMe. Open **Tracing → Observations** in the Langfuse project and find `teachme-study-turn`. Its child observations show the steps the workflow actually ran, such as supervisor routing, query rewriting, retrieval, and answer generation.

For a grounded example, ask “How do I differentiate x^3?” with all subjects selected. Then try it in a new chat scoped to an unrelated Biology chapter. Compare the retrieval count, whether the search widened, and the answer verification outcome. The trace records control-flow labels, counts, elapsed time, model names, and token usage. Student messages, prompts, retrieved text, answers, credentials, and exception messages stay out of the exported observations.

The web tutor uses the selected syllabus subject and chapter as hints when it asks the model to rewrite a query. If the first answer is unsupported, it searches once more within the same scope with a wider passage limit and includes the selected chapter’s starter notes when available. It combines new evidence with the original passages. If the retry finds the same evidence, TeachMe keeps the insufficient-evidence result. Successful earlier answers supply follow-up context, with the latest relevant turn taking precedence. The answer still needs a verified citation.

## CLI and retrieval

Run these commands from the repository root using the app’s virtual environment.

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -m teachme.postgres_store chapters sec-2027-physics
& $python -m teachme.postgres_store search sec-2027-physics "velocity graph gradient" --chapter 02 --mode hybrid --rerank
& $python -m teachme.chat --collection sec-2027-physics --chapter 02 --mode hybrid
```

PostgreSQL supports collection, chapter, source, and page filters. Source matches a filename or URL and PDF pages are one-based. Semantic search uses cosine similarity, keyword search uses PostgreSQL full-text matching, and hybrid search uses reciprocal rank fusion. Add `--rerank` to score candidates with a local cross-encoder. The CLI keeps up to five exchanges during a session and supports `/clear` and `/exit`. Use `--rewrite` to rewrite the first query as well as relevant follow-ups.

### Build or migrate a local FAISS index

Use any text-based PDF you can index. The [Physics sources](../data/sec-g3-2027/README.md#local-physics-pdf-references) describe the optional sample below.

```powershell
$pdf = ".\data\sec-g3-2027\physicslens-graphs-of-motion.pdf"
$embeddings = Join-Path $env:TEMP "teachme-embeddings.json"
$index = ".\indexes\physics-motion"

& $python -m teachme.pdf_ingestion $pdf
& $python -m teachme.chunking $pdf --chunk-size 40 --overlap 10
& $python -m teachme.embeddings $pdf --chunk-size 40 --overlap 10 |
    Set-Content -Encoding UTF8 $embeddings
& $python -m teachme.vector_store build $embeddings $index
& $python -m teachme.vector_store search $index "How do I find acceleration from a velocity-time graph?"
& $python -m teachme.postgres_store migrate $index my-notes
```

FAISS uses inner product on normalized vectors for cosine similarity. Keep `index.faiss` and `chunks.json` together. The optional FAISS build command creates its output directory on demand. An identical PostgreSQL import is safe to repeat. Use a new collection name for changed content. To use another PostgreSQL server, set `TEACHME_DATABASE_URL` and run `teachme.postgres_store init` with a role that can create tables and enable pgvector.

## Run tests and the benchmark

```powershell
& $python -m unittest discover -s tests -v
$env:TEACHME_TEST_POSTGRES = "1"
& $python -m unittest discover -s tests -v
Remove-Item Env:\TEACHME_TEST_POSTGRES
& $python -m teachme.benchmark --top-k 3
```

The PostgreSQL tests remove their own chat, quiz, and checkpoint records. The [15-question benchmark](../data/sec-g3-2027/retrieval-benchmark.json) requires the labelled passages from the extended local corpus. It reports Hit@1, Hit@k, and MRR@k. Add `--profile hybrid --profile hybrid-rerank` to compare those profiles or `--json` for individual results. [Agent test log](../tests/agent-test-results.md)

## Stop local services

Press **Ctrl+C** in each terminal running a TeachMe Uvicorn server. To identify a background server, check the listener and its command line.

```powershell
Get-NetTCPConnection -LocalPort 8000,8001 -State Listen -ErrorAction SilentlyContinue |
    Select-Object LocalPort, OwningProcess
Get-CimInstance Win32_Process -Filter "ProcessId = <PID>" |
    Select-Object ProcessId, ParentProcessId, CommandLine
```

For a confirmed background TeachMe listener, use `taskkill /PID <PID> /T /F`. Then stop PostgreSQL while preserving its data.

```powershell
docker compose stop postgres
docker compose ps -a
```
