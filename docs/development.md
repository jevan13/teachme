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

Open [TeachMe Admin](http://127.0.0.1:8001/docs) and use **Authorize** with `TEACHME_ADMIN_TOKEN` from the project’s `.env`. The student app accepts PDFs up to 20 MB. Publishing requires a readable text layer.

### Manual PDF test

Choose a text-based PDF you have permission to index. Pick a fact in it and note its page number before uploading.

| Endpoint | Purpose |
| --- | --- |
| `GET /uploads`, `POST /uploads` | List uploads or save a PDF for review. |
| `GET /uploads/{document_id}`, `DELETE /uploads/{document_id}` | Download or delete the saved file. |
| `GET /indexed-documents`, `PUT /indexed-documents/{document_id}` | List published documents or publish an upload to search. |
| `DELETE /indexed-documents/{document_id}` | Unpublish a document from search. |

Upload your PDF and verify it stays out of search until published. Repeating the publish request should leave one collection. Select that collection in Chat, ask about the fact you chose, and check the answer and page citation. Unpublish the collection before deleting the saved PDF to test both actions.

## Query rewriting

TeachMe maps common spellings of standalone power-rule questions to one search form. For example, “how to differentiate x^3” and “What is the derivative of x cubed?” search for the same differentiation rule. The answer prompt keeps the question as typed so the tutor can apply the retrieved rule to the original example.

For a follow-up, the tutor asks the selected model for a standalone question and a short search query in one call. Search uses the query and the answer model uses the standalone question. For example, after a differentiation question, “What about x^4?” can become “What is the derivative of x^4?” The chat still displays the wording the student typed.

An explicit comparison preserves the student's wording, including which case they describe as faster. When a follow-up refers back to the cases, TeachMe carries forward the cases and the latest conditions. The powder-versus-chips follow-up keeps the equal masses, complete reaction, and excess acid so the tutor can compare the final amounts of gas.

For simple single-term derivatives with the local tutor, TeachMe calculates the result when a retrieved passage gives the general power rule. It cites that passage. Other follow-ups use the normal answer generation and citation checks.

## Run the tutor on vLLM

With Docker Desktop running on the WSL 2 backend and NVIDIA GPU access enabled, start the inference server in PowerShell. This uses port 8002 on your PC and stores the downloaded model in a Docker volume.

```powershell
docker run -d --name teachme-vllm --gpus all --shm-size 1g `
  -p 127.0.0.1:8002:8000 `
  -v teachme-hf-cache:/root/.cache/huggingface `
  -e VLLM_NO_USAGE_STATS=1 `
  vllm/vllm-openai:v0.11.2 Qwen/Qwen2.5-1.5B-Instruct `
  --max-model-len 4096 --gpu-memory-utilization 0.65 --enforce-eager
```

Watch startup with `docker logs -f teachme-vllm`. Once the API is running, `Invoke-RestMethod http://127.0.0.1:8002/v1/models` lists the served model. For an existing container, use `docker start teachme-vllm` and `docker stop teachme-vllm`.

In TeachMe's local `.env`, select the tutor provider and restart the app.

```dotenv
TEACHME_LLM_PROVIDER=vllm
TEACHME_VLLM_BASE_URL=http://127.0.0.1:8002/v1
TEACHME_VLLM_MODEL=Qwen/Qwen2.5-1.5B-Instruct
```

Set `TEACHME_LLM_PROVIDER=openai` to switch back. If you configure authentication on vLLM, set `TEACHME_VLLM_API_KEY` to the corresponding server token. TeachMe uses its existing passage retrieval and citation checks with either provider. AI quiz generation, chapter exam generation, and AI marking still use OpenAI.

In a fresh chat, ask “Why can molten sodium chloride conduct electricity?” The bundled notes should support an explanation that mobile ions carry charge. Langfuse identifies local requests with `vllm-answer`, `vllm-rewrite`, or `vllm-routing` spans when those steps run.

## Inspect a study turn in Langfuse

Set `LANGFUSE_TRACING_ENABLED=true` in `.env` alongside the Langfuse project credentials, then start or restart TeachMe. Open **Tracing → Observations** in the Langfuse project and find `teachme-study-turn`. Its child observations show the steps the workflow actually ran, such as supervisor routing, query rewriting, retrieval, and answer generation.

For a grounded example, ask “How do I differentiate x^3?” with all subjects selected. Then try it in a new chat scoped to an unrelated Biology chapter. Compare the retrieval count, whether the search widened, and the answer verification outcome. TeachMe's observation fields contain control-flow labels, counts, elapsed time, model names, and token usage. Langfuse can add SDK metadata such as a project identifier. Hide the Metadata column when sharing a screenshot of the project.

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

Set `$pdf` to your own text-based PDF and `$question` to a question it can answer. These commands extract the text, embed it, build and search a local FAISS index, and optionally migrate the index to PostgreSQL.

```powershell
$pdf = "C:\path\to\your-notes.pdf"
$question = "A question your notes can answer"
$embeddings = Join-Path $env:TEMP "teachme-embeddings.json"
$index = ".\indexes\my-notes"

& $python -m teachme.pdf_ingestion $pdf
& $python -m teachme.chunking $pdf --chunk-size 40 --overlap 10
& $python -m teachme.embeddings $pdf --chunk-size 40 --overlap 10 |
    Set-Content -Encoding UTF8 $embeddings
& $python -m teachme.vector_store build $embeddings $index
& $python -m teachme.vector_store search $index $question
# Optional: import the FAISS index into PostgreSQL.
& $python -m teachme.postgres_store migrate $index my-notes
```

FAISS uses inner product on normalized vectors for cosine similarity. Keep `index.faiss` and `chunks.json` together. The optional FAISS build command creates its output directory on demand. An identical PostgreSQL import is safe to repeat. Use a new collection name for changed content. To use another PostgreSQL server, set `TEACHME_DATABASE_URL` and run `teachme.postgres_store init` with a role that can create tables and enable pgvector.

## Run tests and the benchmark

For a quick manual chat check, start the student app and try the [10 smoke-test questions](../tests/chat-smoke-questions.txt). They use the bundled notes. [Current verification results](../tests/current-verification.md)

Run the suite with the OpenAI provider selected for its existing model mocks. The vLLM tests use their own controlled responses.

```powershell
$env:TEACHME_LLM_PROVIDER = "openai"
& $python -m unittest discover -s tests -v
$env:TEACHME_TEST_POSTGRES = "1"
& $python -m unittest discover -s tests -v
Remove-Item Env:\TEACHME_TEST_POSTGRES
Remove-Item Env:\TEACHME_LLM_PROVIDER
& $python -m evals.run --mode rank-only --profile hybrid --no-rewrite --all --output .\output\evals\clean-hybrid
```

The PostgreSQL tests remove their own chat, quiz, and checkpoint records. The rank-only run checks the 1,000 labelled questions against the bundled notes without calling OpenAI. Choose a fresh output directory after changing the corpus or run settings. See the [evaluation guide](../evals/README.md) for report files and live answer scoring. The older [15-question benchmark](../data/sec-g3-2027/retrieval-benchmark.json) uses evidence from the extended third-party corpus.

## Stop local services

Press **Ctrl+C** in the terminal running the TeachMe launcher, or in each terminal running an app or MCP Inspector separately. To identify a background server, check the listener and its command line.

The launcher starts PostgreSQL and the existing `teachme-vllm` container by default. Use `-SkipVllm` for an OpenAI-only session. On normal exit, Ctrl+C, or a startup error, its cleanup stops containers that were stopped before launch and leaves previously running containers alone. Keep the terminal open for the session. Force-closing the terminal or terminating PowerShell can prevent cleanup, so check `docker ps` afterwards.

```powershell
Get-NetTCPConnection -LocalPort 6274,6275,6278,8000,8001,8002,55432 -State Listen -ErrorAction SilentlyContinue |
    Select-Object LocalPort, OwningProcess
Get-CimInstance Win32_Process -Filter "ProcessId = <PID>" |
    Select-Object ProcessId, ParentProcessId, CommandLine
```

For a confirmed background TeachMe app or MCP Inspector listener, use `taskkill /PID <PID> /T /F`. Stop the vLLM container if you started it, and stop PostgreSQL to release its port while preserving its data.

```powershell
docker stop teachme-vllm
docker compose stop postgres
docker ps --filter name=teachme
```

Langfuse Cloud needs no local shutdown.
