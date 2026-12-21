# TeachMe

TeachMe is a study assistant for Singapore’s SEC G3 examinations. Ask questions with source citations, practise a topic, or take and mark a practice paper in A Math, E Math, Physics, Chemistry, or Biology.

[Run locally](#run-locally) · [MCP tools](#mcp-tools) · [Langfuse tracing](#langfuse-tracing) · [Evaluation](#testing-and-evaluation)

## App preview

### Chat

[![TeachMe Chat showing four cited answers across Physics, Chemistry, and Biology](docs/images/teachme-chat.png)](docs/images/teachme-chat.png)

### Generated practice papers

<table width="100%">
  <tr>
    <th width="33%">Physics Paper 1</th>
    <th width="33%">Chemistry Paper 1</th>
    <th width="33%">Biology Paper 1</th>
  </tr>
  <tr>
    <td><a href="docs/images/teachme-physics-paper.png"><img src="docs/images/teachme-physics-paper.png" width="300" alt="Generated Physics Paper 1 with multiple-choice questions"></a></td>
    <td><a href="docs/images/teachme-chemistry-paper.png"><img src="docs/images/teachme-chemistry-paper.png" width="300" alt="Generated Chemistry Paper 1 with multiple-choice questions"></a></td>
    <td><a href="docs/images/teachme-biology-paper.png"><img src="docs/images/teachme-biology-paper.png" width="300" alt="Generated Biology Paper 1 with multiple-choice questions"></a></td>
  </tr>
</table>

## Features

| Feature | What students or admins can do |
| --- | --- |
| **Cited tutoring** | Ask questions about indexed chapters. TeachMe filters notes, rewrites queries, can widen retrieval once, and verifies quoted evidence before showing citations. |
| **Practice quizzes** | Request a topic, get a hint, and receive marks checked against a saved rubric. |
| **Practice papers** | Generate and mark all ten whole-subject papers locally. The API also supports AI-generated chapter papers with verified marking. |
| **Saved progress** | Reopen conversations, exam drafts, and grades. Resend an interrupted chat turn to resume it from its checkpoint. |
| **PDF review** | Upload notes for review. An admin can publish text-based PDFs to search through a token-protected API. |

## Example questions and answers

| Subject | Question | TeachMe answer excerpt |
| --- | --- | --- |
| **Physics** | I walked 20 m east in 4 s. What was my average velocity? | **5 m/s east.** Divide displacement by elapsed time and keep the direction. |
| **Chemistry** | Why does a catalyst make a reaction faster? | A catalyst provides an alternative reaction pathway with **lower activation energy**. |
| **Biology** | What is osmosis? | It is the net movement of water from higher to lower water potential through a **partially permeable membrane**. |

The app shows the source of each supported answer. [Live test transcripts and citations](tests/release-test-results.md)

## MCP tools

TeachMe exposes seven tools through a local MCP server over stdio.

- **Search and catalogue** · `search_materials`, `list_subjects`, `list_chapters`
- **Practice and exams** · `get_exam_format`, `generate_practice_quiz`, `generate_exam`, `mark_exam`

Use **Connect** in MCP Inspector, then open **Tools**. Set `TEACHME_MCP_RETRIEVAL=1` before launch to route chat search through MCP. [Inspector setup and tool arguments](docs/mcp.md)

## Architecture

```mermaid
flowchart LR
    web[Browser] --> api[FastAPI]
    api --> graph[LangGraph]
    graph -->|Search and state| db[(PostgreSQL + pgvector)]
    graph -->|AI workflows| model[OpenAI]
    notes[Study notes and approved PDFs] --> db
    graph -.->|Optional study-turn traces| langfuse[Langfuse]
```

FastAPI serves the student and admin apps. LangGraph handles routing, retries, and checkpoints. The retrieval path can call PostgreSQL directly or use the MCP search tool. [Detailed tutor, quiz, and marking diagrams](docs/agent-workflow.md)

## Technical stack

| Technology | Used for |
| --- | --- |
| **Python, FastAPI, Pydantic, Uvicorn** | Validated HTTP endpoints and separate student and admin apps. [API](teachme/api.py) |
| **LangGraph, LangChain Core, OpenAI Responses API** | Agent routing, checkpoints, and structured tutoring, quiz, and marking responses. [Study workflow](teachme/study_workflow.py) |
| **PostgreSQL, pgvector, Psycopg, Docker Compose** | Metadata filters, hybrid search, and persistent app state. [Database and retrieval](teachme/postgres_store.py) |
| **PyMuPDF, Sentence Transformers, FAISS** | PDF extraction, embeddings, cross-encoder reranking, and optional FAISS migration. [Embeddings](teachme/embeddings.py) |
| **MCP Python SDK, SymPy, unittest** | Stdio tools, algebraic equivalence in local marking, and regression tests. [Release test results](tests/release-test-results.md) |
| **Langfuse and OpenTelemetry** | Nested traces for agent routing, retrieval, answer verification, retries, and model usage. [Instrumentation](teachme/observability.py) |
| **HTML, CSS, JavaScript** | Chat, PDF upload, exam setup, and draft recovery. [Frontend](teachme/web/) |

## Run locally

Use Python 3.11 and Docker Desktop with Linux containers. Run the commands below from the repository root in PowerShell. The all-in-one launcher also requires Node.js and npm for MCP Inspector.

### First-time setup

```powershell
python -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.txt

& $python -m teachme.config
docker compose up -d --wait
& $python -m teachme.postgres_store init
& $python -m teachme.sec_corpus .\data\sec-g3-2027
```

The corpus command indexes the bundled TeachMe starter notes. The first run may download the embedding model. Use a fresh database for a public demo. For an existing database, `--refresh-starter-notes` updates the bundled notes alongside any material already indexed. [Corpus guide](data/sec-g3-2027/README.md)

TeachMe uses one ignored `.env` file. The setup command fills in missing admin and database credentials, reusing values from the older configuration files when present. Add `OPENAI_API_KEY=your_openai_api_key_here` to the same file for AI tutoring, general quizzes, and AI marking. Whole-subject papers and the average-velocity quiz can run without OpenAI credits. The quiz uses the indexed Physics notes.

### Start the apps

```powershell
.\start-teachme.ps1
```

Open [Chat](http://127.0.0.1:8000/), [Exams](http://127.0.0.1:8000/exams), or [Admin](http://127.0.0.1:8001/docs). Use the authenticated Inspector link printed in the terminal. Press **Ctrl+C** in that terminal to stop the launcher. [Developer guide and separate launch commands](docs/development.md)

## Langfuse tracing

Add your Langfuse project settings to the same local `.env`, then start or restart TeachMe. Use the base URL for your project’s region.

```dotenv
LANGFUSE_TRACING_ENABLED=true
LANGFUSE_PUBLIC_KEY=your_public_key_or_project_id
LANGFUSE_SECRET_KEY=your_secret_key
LANGFUSE_BASE_URL=https://cloud.langfuse.com
```

Send a message in Chat, then open **Tracing → Observations** in Langfuse and select a `teachme-study-turn` trace. The child observations show supervisor routing, query rewriting, retrieval, and answer generation and verification when those steps run. If the first answer lacks support, the trace can show a widened retrieval attempt and whether it found new context.

Observations include timings, passage counts, and outcome labels. Model calls also include the model name and token usage, which Langfuse can use to estimate cost when pricing is available. Student messages, prompts, retrieved text, and answer text stay out of the trace. [Walk through a retrieval retry](docs/development.md#inspect-a-study-turn-in-langfuse)

## Testing and evaluation

- **1,000 ground-truth questions** cover all 74 chapters in the bundled corpus, with 200 questions per subject. Each item includes an expected answer, required details, difficulty and a traceable evidence excerpt. [Dataset and validation command](evals/README.md)
- **Resumable automated evaluation** measures faithfulness, answer relevancy, context precision, and context recall over the same questions. Reports show overall and per-chapter results with supporting judge verdicts. [Evaluation commands](evals/README.md#run-the-evaluation)
- **Extended benchmark report** compares retrieval configurations and records tutor grounding, citation accuracy, routing, question generation, marking, and recovery outcomes. [Evaluation report](evals/evaluation-report.md)
- **Automated regression tests** cover MCP, query recovery, chapter-paper verification, and state persistence. The PostgreSQL integration tests are opt-in. [Test commands](docs/development.md#run-tests-and-the-benchmark) · [Release verification log](tests/release-test-results.md)
- **Hybrid search reached 11/15 at Hit@3** on the earlier extended corpus. That benchmark requires its labelled source passages. [Benchmark results](tests/release-test-results.md#labelled-retrieval-benchmark)

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
