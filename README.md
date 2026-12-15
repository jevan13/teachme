# TeachMe

TeachMe is a command-line study assistant for Singapore exams. Iteration 1 answers questions from text-based PDFs and cites the source filename and page. The example below uses Singapore O-Level Physics (6091).

## Set up locally

Use Python 3.11. Run these commands from the repository root in PowerShell.

```powershell
python -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.txt
```

Create a local `.env` file in the repository root with your OpenAI API key.

```dotenv
OPENAI_API_KEY=your_openai_api_key_here
```

## PostgreSQL and pgvector

Use Docker Desktop with Linux containers. From the repository root in PowerShell,
install the dependencies above and create a local database password if needed.

```powershell
$python = ".\.venv\Scripts\python.exe"
if (-not (Test-Path .env.postgres)) {
    & $python -c "from pathlib import Path; from secrets import token_urlsafe; Path('.env.postgres').write_text('TEACHME_POSTGRES_PASSWORD=' + token_urlsafe(32) + '\n', encoding='ascii')"
}
docker compose --env-file .env.postgres up -d --wait
& $python -m teachme.postgres_store init
```

The Compose service is available at `127.0.0.1:55432`. Its named Docker volume retains the database across container restarts. Keep `.env.postgres` private. To use another PostgreSQL server, set `TEACHME_DATABASE_URL` in the shell and run the same initialization command with a role that can enable pgvector and create tables.

### Migrate an existing FAISS index

```powershell
& $python -m teachme.postgres_store migrate .\indexes\my-notes my-notes
& $python -m teachme.postgres_store search my-notes "How do I find acceleration from a velocity-time graph?"
& $python -m teachme.chat --collection my-notes
```

The migration reads `index.faiss` and `chunks.json` together and copies the original vectors, passage text, and citations into PostgreSQL. An identical import can be run again safely. Use a new collection name when importing different content.

For a new PDF, generate its embeddings as shown in the FAISS quickstart below, then import the JSON directly using `python -m teachme.postgres_store build <embeddings.json> <collection>`. Both `teachme.answer` and `teachme.prompting` also accept `--collection my-notes`.

### SEC G3 subject collections

The [SEC G3 2027 corpus](data/sec-g3-2027/README.md) covers A-Math, E-Math, Physics, Chemistry, and Biology. See its chapter catalog for the codes accepted by `--chapter`.

```powershell
& $python -m teachme.postgres_store chapters sec-2027-physics
& $python -m teachme.chat --collection sec-2027-physics --chapter 02
```

### Filter retrieval by metadata

With PostgreSQL, the subject collection sets the search scope. Add `--chapter`, `--source`, or `--page` to restrict which passages are ranked. Filters can be combined. Source matches the stored filename or URL exactly, and page numbers start at 1 for PDFs.

```powershell
& $python -m teachme.postgres_store search sec-2027-physics "What does acceleration measure?" --chapter 02 --source K323_y27_sy.pdf --page 11
& $python -m teachme.chat --collection sec-2027-physics --chapter 02 --source K323_y27_sy.pdf
```

The same options work with `teachme.answer` and `teachme.prompting` when selecting a PostgreSQL collection. A source URL can be copied from the `source` field in search output.

### Choose a search mode

- `semantic` ranks passages by cosine similarity to the question embedding. This is the default.
- `keyword` ranks passages by matching search terms using PostgreSQL full-text search. Short queries such as `gradient acceleration` work well. PostgreSQL matches word stems, and unquoted terms are required together unless you use `OR`.
- `hybrid` combines the semantic and keyword rankings using reciprocal rank fusion. A passage that ranks highly in both gets credit from both.

```powershell
& $python -m teachme.postgres_store search sec-2027-physics "gradient" --chapter 02 --mode keyword
& $python -m teachme.postgres_store search sec-2027-physics "rate of change of velocity" --chapter 02 --mode semantic
& $python -m teachme.postgres_store search sec-2027-physics "velocity gradient" --chapter 02 --mode hybrid
& $python -m teachme.chat --collection sec-2027-physics --chapter 02 --mode hybrid
```

The same `--mode` option works with PostgreSQL through `teachme.answer` and `teachme.prompting`. Collection, chapter, source and page filters apply to every mode. Scores are specific to their search mode. Run `teachme.postgres_store init` once after updating an existing database to add the full-text index to its saved passages.

### Rerank retrieved passages

Add `--rerank` to a PostgreSQL search to score each candidate passage together with the question using the local `cross-encoder/ms-marco-MiniLM-L6-v2` model. TeachMe retrieves 20 candidates by default, or more if `--top-k` is larger, then returns up to `--top-k` passages in cross-encoder score order. The first use downloads the model.

```powershell
& $python -m teachme.postgres_store search sec-2027-physics "How can I determine acceleration from a velocity-time graph?" --chapter 02 --mode hybrid --rerank --top-k 3
& $python -m teachme.chat --collection sec-2027-physics --chapter 02 --mode hybrid --rerank
```

The flag also works with keyword and semantic search and with the PostgreSQL-backed answer and prompt preview commands. Collection and metadata filters apply during candidate retrieval. Reranked scores measure model relevance and use a different scale from the first-pass scores.

### Rewrite questions for retrieval

Add `--rewrite` to the one-shot answer command or to also rewrite the first question in a chat. For example, “What does the steepness of a velocity-time graph tell me?” can become `velocity-time graph gradient acceleration`.

```powershell
& $python -m teachme.chat --collection sec-2027-physics --chapter 02 --mode hybrid --rerank --rewrite
```

Rewriting uses one extra OpenAI request when applied. On follow-ups, TeachMe automatically uses recent conversation to form a standalone query for search and reranking. The answer prompt keeps the current question as typed. TeachMe falls back to the original wording if rewriting fails or the rewritten search returns no passages.

### Conversation history

The chatbot keeps up to five completed question-and-answer exchanges in memory for the current session. Prior exchanges help interpret follow-up references such as “it” and “that formula”. Freshly retrieved passages supply evidence and citations for each answer. Enter `/clear` to start a fresh conversation or `/exit` to leave the chatbot.

## Use the web app

Start PostgreSQL and install the Python dependencies as described above. From the repository root, start the local FastAPI server.

```powershell
.\.venv\Scripts\python.exe -m uvicorn teachme.api:app --reload --reload-dir teachme --host 127.0.0.1 --port 8000
```

Open [TeachMe](http://127.0.0.1:8000/) and ask a question to search all subjects and chapters, or choose a subject and chapter below the chat box. Chapter choices show the official topic code and title. PDF uploads are saved locally in `uploads/` for later use. Uploads stay separate from the searchable collections. The upload limit is 20 MB. Chat history is kept in the page for the last five exchanges.

If you already have a server running on port 8000, stop it with **Ctrl+C** in its terminal before running the command above. With `--reload`, Uvicorn restarts when Python files change. Refresh the browser for HTML, CSS, and JavaScript updates, or press **Ctrl+F5** if you still see an older page.

The [interactive API docs](http://127.0.0.1:8000/docs) let you call the routes directly.

| Route | Request and result |
| --- | --- |
| `POST /ask` | JSON with `collection`, `question`, and optional `chapter`, `mode`, `top_k`, `rerank`, `rewrite`, and `history`. Returns `supported`, `answer`, and `citations`. |
| `POST /documents` | Multipart request with the PDF in field `file`. Returns the original filename, stored filename, and byte count. |
| `GET /documents` | Returns collections, chapter codes and titles, and the indexed sources in each. |

## Manage PDFs as an admin

The admin API runs separately on `127.0.0.1:8001`. Both apps use the same saved PDFs and PostgreSQL database. Start PostgreSQL as described above, then run these commands from the project root in a separate PowerShell terminal.

```powershell
$python = ".\.venv\Scripts\python.exe"
if (-not (Test-Path .env.admin)) {
    & $python -c "from pathlib import Path; from secrets import token_urlsafe; Path('.env.admin').write_text('TEACHME_ADMIN_TOKEN=' + token_urlsafe(32), encoding='ascii')"
}
& $python -m uvicorn teachme.admin_api:app --host 127.0.0.1 --port 8001
```

Keep the admin service bound to loopback and keep `.env.admin` private. Open [TeachMe Admin](http://127.0.0.1:8001/docs), choose **Authorize**, and paste the value after `TEACHME_ADMIN_TOKEN=` from that file.

| Route | Action |
| --- | --- |
| `GET /uploads` | List saved PDFs and their IDs. |
| `POST /uploads` | Upload a PDF for review. Use the multipart field `file`. |
| `GET /uploads/{document_id}` | Download the saved original. |
| `DELETE /uploads/{document_id}` | Delete the saved original. |
| `GET /indexed-documents` | List PDFs that an admin has added to search. |
| `PUT /indexed-documents/{document_id}` | Extract text, embed it, and add the PDF to search. |
| `DELETE /indexed-documents/{document_id}` | Remove a PDF from search. |

To publish a PDF, upload it as an admin or find a student upload with `GET /uploads`. Copy the PDF's ID into the `PUT /indexed-documents/{document_id}` route. After publishing, refresh the student chat. The PDF appears in the subject menu as its own collection and is included in **All subjects**. A scanned PDF needs to have a searchable text layer before it can be published. To remove a published PDF entirely, delete both the searchable copy and the saved original.

## Test PDF uploads and answers

Use the [integration test PDF](tests/fixtures/teachme-integration-test.pdf). It contains a one-page worked example on average velocity. Start PostgreSQL and both web apps before running these checks.

| Check | Expected result |
| --- | --- |
| Upload the PDF from the student app. | The admin can list and download it. It is still absent from the student's searchable collections. |
| Publish it through the admin app, then repeat the publish request. | It appears in the student subject menu exactly once after refreshing. |
| Select the new PDF collection and ask “What is the average velocity if the displacement is 20 m east in 4 s?” | TeachMe answers **5 m/s east** and cites page 1 of the test PDF. |
| Follow up with “In that same example, which quantity is divided by which?” | TeachMe answers **displacement divided by elapsed time** and cites page 1. |
| While still in the PDF collection, ask “In what year was the first iPhone released?” | TeachMe reports insufficient evidence and returns no citations. |
| Unpublish the PDF, then delete its saved original. | Unpublishing removes it from search. The original remains downloadable until you delete it. |

The three question checks passed with live OpenAI calls using `gpt-6-luna`.

## Stop the local services

Press **Ctrl+C** in each terminal running Uvicorn. If an app is running in the background, identify the listener and verify its command before stopping it.

```powershell
Get-NetTCPConnection -LocalPort 8000,8001 -State Listen -ErrorAction SilentlyContinue |
    Select-Object LocalPort, OwningProcess
Get-CimInstance Win32_Process -Filter "ProcessId = <PID>" |
    Select-Object ProcessId, ParentProcessId, CommandLine
```

Replace `<PID>` with the process ID from the port listing. For a confirmed TeachMe Uvicorn process, `taskkill /PID <PID> /T /F` stops it and its child processes. Run the port check again to confirm that both apps have stopped.

Stop the PostgreSQL container while preserving its data.

```powershell
docker compose --env-file .env.postgres stop postgres
docker compose --env-file .env.postgres ps -a
```

## Build a local FAISS index

Use `physicslens-graphs-of-motion.pdf` from the [O-Level Physics sources](data/sec-g3-2027/README.md#local-physics-pdf-references). If the PDF is missing, open the linked Graphs of Motion lesson and save it as a PDF at the path below. You can also substitute a path to your own text-based PDF.

```powershell
$python = ".\.venv\Scripts\python.exe"
$pdf = ".\data\sec-g3-2027\physicslens-graphs-of-motion.pdf"
$embeddings = Join-Path $env:TEMP "teachme-embeddings.json"
$index = ".\indexes\physics-motion"

& $python -m teachme.embeddings $pdf --chunk-size 40 --overlap 10 |
    Set-Content -Encoding UTF8 $embeddings
& $python -m teachme.vector_store build $embeddings $index
& $python -m teachme.chat $index
```

The first embedding run downloads `all-MiniLM-L6-v2`. The index stores vectors in `index.faiss` and keeps the matching text, citations, and embedding model in `chunks.json`. Keep both files together. Once the index exists, run only the chat command to reuse it. To rebuild, choose a new index directory.

The chat command uses `gpt-6-luna` and retrieves up to three passages by default. Use `--model` or `--top-k` to change those settings.

## Example chatbot session

The wording and page numbers can vary with the model response and your PDF export.

```text
TeachMe ready. Type /clear to reset history or /exit to quit.
You: How do I find acceleration from a velocity-time graph?
TeachMe: Take the gradient of the velocity-time graph.

Sources: [physicslens-graphs-of-motion.pdf, p. 3]

You: What is the capital of Italy?
TeachMe: The retrieved passages do not provide enough information to answer.

You: /exit
```

To test a follow-up, ask “What does the area under it represent?” immediately after the acceleration question. TeachMe should interpret “it” as the velocity-time graph and explain that the signed area gives displacement, with a citation.

## Questions the notes cannot answer

TeachMe displays “The retrieved passages do not provide enough information to answer.” when search returns no passages. When passages are available, the model returns a decision and specific supporting excerpts in the same answer request. TeachMe checks that each quoted excerpt appears in its referenced passage and prints the corresponding source labels. It uses the same fallback when the passages cannot support an essential part of the question or the evidence check fails.

Try asking for both the meaning of a velocity-time graph's gradient and the mass of a trolley used in a classroom experiment that the notes never describe. The graph information on its own is insufficient to answer both parts.

## Retrieval benchmark

Build the [SEC G3 collections](data/sec-g3-2027/README.md) first. Run the same 15 labelled questions against semantic, keyword, hybrid, and reranked hybrid search.

```powershell
.\.venv\Scripts\python.exe -m teachme.benchmark --top-k 3
```

- **Hit@1** is the fraction of questions with a labelled supporting passage ranked first.
- **Hit@k** is the fraction with a labelled supporting passage anywhere in the first `k` results.
- **MRR@k** averages the reciprocal rank of the first labelled hit. A first-place hit contributes 1, a third-place hit contributes 1/3, and a miss contributes 0.

The [benchmark questions](data/sec-g3-2027/retrieval-benchmark.json) cover all five subjects. Each label identifies a source, a PDF page when applicable, and a supporting text excerpt. The benchmark verifies these labels against PostgreSQL before scoring. It searches the whole subject collection and lists missed question IDs. It measures retrieval with known supporting passages and makes no OpenAI calls. The labels are a starter set and may omit other valid passages.

Use `--profile semantic --profile hybrid-rerank` to compare just those modes, or add `--json` for the first matching rank and number of retrieved passages for each question. Use `--dataset` to evaluate a different JSON file in the same format.

## Inspect the pipeline

These commands use the variables from the quickstart above.

```powershell
$question = "How do I find acceleration from a velocity-time graph?"

& $python -m teachme.pdf_ingestion $pdf
& $python -m teachme.chunking $pdf --chunk-size 40 --overlap 10
& $python -m teachme.vector_store search $index $question --top-k 3
& $python -m teachme.prompting $index $question --top-k 3
& $python -m teachme.answer $index $question
```

PyMuPDF extracts page text. TeachMe splits it into overlapping chunks and embeds each chunk with Sentence Transformers. FAISS ranks the chunks by cosine similarity, and OpenAI generates an answer from the retrieved text. The embedding model truncates inputs beyond 256 word-piece tokens. Image-only scans require OCR.

The `teachme/` directory contains the Python modules. The local environment, API key, sample PDFs, and generated indexes are ignored by Git.
