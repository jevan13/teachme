# TeachMe

TeachMe is a study assistant for Singapore’s SEC G3 examinations. Students can ask questions with source citations, practise a topic, and take and mark practice papers in A Math, E Math, Physics, Chemistry, or Biology.

[![TeachMe demo showing two cited answers and a Physics Paper 1 question](docs/images/teachme-demo.gif)](docs/images/teachme-demo.mp4)

[Watch the 20-second demo (MP4)](docs/images/teachme-demo.mp4) · The demo and student screenshots replay sample responses in the TeachMe interface.

[Run locally](#run-locally) · [Tutor models](#choose-a-tutor-model) · [MCP tools](#mcp-tools) · [Langfuse tracing](#langfuse-tracing) · [Test results](tests/current-verification.md) · [Evaluation](#testing-and-evaluation)

## App preview

The study notebook layout includes editable example prompts, subject and chapter filters, highlighted citations, and a separate exam workspace. Animations follow your device’s reduced motion preference.

### Chat

<a href="docs/images/teachme-chat.png"><img src="docs/images/teachme-chat.png" width="100%" alt="TeachMe Chat showing four cited answers across Physics, Chemistry, Biology, and Additional Mathematics"></a>

### Generated practice papers

<table width="100%">
  <tr>
    <th width="25%">Physics<br>Paper 1</th>
    <th width="25%">Chemistry<br>Paper 1</th>
    <th width="25%">Biology<br>Paper 2</th>
    <th width="25%">E Math<br>Paper 2</th>
  </tr>
  <tr>
    <td valign="top"><a href="docs/images/teachme-physics-paper.png"><img src="docs/images/teachme-physics-paper.png" width="100%" alt="Generated Physics Paper 1 with multiple-choice questions"></a></td>
    <td valign="top"><a href="docs/images/teachme-chemistry-paper.png"><img src="docs/images/teachme-chemistry-paper.png" width="100%" alt="Generated Chemistry Paper 1 with multiple-choice questions"></a></td>
    <td valign="top"><a href="docs/images/teachme-biology-paper.png"><img src="docs/images/teachme-biology-paper.png" width="100%" alt="Generated Biology Paper 2 with a structured osmosis question"></a></td>
    <td valign="top"><a href="docs/images/teachme-mathematics-paper.png"><img src="docs/images/teachme-mathematics-paper.png" width="100%" alt="Generated Mathematics Paper 2 with a structured question and separate answer fields"></a></td>
  </tr>
</table>

## Features

| Feature | What students or admins can do |
| --- | --- |
| **Cited tutoring** | Ask questions and follow-ups about indexed chapters. TeachMe resolves references from recent turns, retrieves study notes, and checks cited excerpts. |
| **Practice quizzes** | Request a topic, get a hint, and receive marks checked against a saved rubric. |
| **Practice papers** | Generate and mark all ten whole-subject papers locally. The API also supports AI-generated chapter papers with verified marking. |
| **Saved progress** | Reopen conversations, exam drafts, and grades. Resend an interrupted chat turn to resume it from its checkpoint. |
| **PDF review** | Upload notes for review. An admin can publish text-based PDFs to search through a token-protected API. |

## MCP tools

TeachMe exposes seven tools through a local MCP server over stdio.

- **Search and catalogue** · `search_materials`, `list_subjects`, `list_chapters`
- **Practice and exams** · `get_exam_format`, `generate_practice_quiz`, `generate_exam`, `mark_exam`

Enable the TeachMe server connection in MCP Inspector, then open **Tools**. Set `TEACHME_MCP_RETRIEVAL=1` before launch to route chat search through MCP. [Inspector setup and tool arguments](docs/mcp.md)

### Admin API and MCP Inspector

The FastAPI admin page exposes PDF review and indexing endpoints. MCP Inspector shows the tools exposed by the TeachMe server and lets you call them directly.

<table width="100%">
  <tr>
    <th width="50%">Admin API</th>
    <th width="50%">MCP Inspector</th>
  </tr>
  <tr>
    <td><a href="docs/images/teachme-admin.png"><img src="docs/images/teachme-admin.png" width="100%" alt="TeachMe Admin API showing PDF upload, review, and indexing endpoints"></a></td>
    <td><a href="docs/images/teachme-mcp-inspector.png"><img src="docs/images/teachme-mcp-inspector.png" width="100%" alt="MCP Inspector showing the seven tools discovered from the TeachMe MCP server"></a></td>
  </tr>
</table>

## Architecture

```mermaid
flowchart LR
    browser["Browser"] --> api["FastAPI"]
    api --> workflow["LangGraph"]
    api -->|Publish PDFs| database[("PostgreSQL + pgvector")]
    workflow -->|Search and checkpoints| database
    workflow -.->|Optional search| mcpSearch["MCP server"]
    mcpSearch --> database
    workflow -->|Cloud tutor and AI assessment| openai["OpenAI"]
    workflow -->|Optional local tutor| vllm["vLLM + Qwen"]
    workflow -.->|Optional traces| langfuse["Langfuse"]
```

FastAPI serves the student and admin apps. LangGraph handles routing, retries, and checkpoints. The retrieval path can call PostgreSQL directly or use the MCP search tool. [Detailed tutor, quiz, and marking diagrams](docs/agent-workflow.md)

## Technical stack

| Technology | Used for |
| --- | --- |
| **Python, FastAPI** | Separate student and admin APIs for chat, exams, and publishing PDFs. [API](teachme/api.py) |
| **LangGraph, OpenAI Responses API** | Agent routing, checkpoints, and structured tutoring, quiz, and marking responses. [Study workflow](teachme/study_workflow.py) |
| **vLLM, Qwen, Docker** | Optional GPU-hosted tutoring with structured answers and the same citation checks. [Local model setup](docs/development.md#run-the-tutor-on-vllm) |
| **PostgreSQL + pgvector** | Hybrid search, subject and chapter filters, and persistent app state. [Database and retrieval](teachme/postgres_store.py) |
| **PyMuPDF, Sentence Transformers** | PDF text extraction, local embeddings, and cross-encoder reranking. [PDF ingestion](teachme/pdf_ingestion.py) · [Embeddings](teachme/embeddings.py) |
| **Model Context Protocol (MCP)** | Seven stdio tools for search, catalogue navigation, quizzes, exams, and marking. [Tool contracts](docs/mcp.md) |
| **RAGAS-style evaluation** | Reproducible scoring for faithfulness, answer relevancy, context precision, and context recall. [Evaluation guide](evals/README.md) |
| **Langfuse** | Nested traces showing agent routing, retrieval, answer verification, retries, and model usage. [Instrumentation](teachme/observability.py) |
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
& $python -m teachme.sec_corpus .\data\sec-g3-2027
```

The corpus command indexes original TeachMe notes, with worked examples across 74 SEC G3 chapters. The first run may download the embedding model. Use a fresh database for a public demo. For an existing database, `--refresh-starter-notes` updates the bundled notes alongside any material already indexed. [Corpus guide](data/sec-g3-2027/README.md)

TeachMe uses one ignored `.env` file. The setup command fills in missing admin and database credentials, reusing values from the older configuration files when present. Add `OPENAI_API_KEY=your_openai_api_key_here` to the same file for AI tutoring, general quizzes, and AI marking. Whole-subject papers and the average-velocity quiz can run without OpenAI credits. The quiz uses the indexed Physics notes.

### Start the apps

Start Docker Desktop, then choose the command that matches your tutor provider in `.env`.

| Tutor provider | Setting in `.env` | Launch command |
| --- | --- | --- |
| OpenAI | `TEACHME_LLM_PROVIDER=openai` | `.\start-teachme.ps1 -SkipVllm` |
| Local Qwen | `TEACHME_LLM_PROVIDER=vllm` | `.\start-teachme.ps1` |

Open [Chat](http://127.0.0.1:8000/), [Exams](http://127.0.0.1:8000/exams), or [Admin](http://127.0.0.1:8001/docs). The terminal prints the authenticated MCP Inspector link. Press **Ctrl+C** to stop the launcher. [Developer guide and separate launch commands](docs/development.md)

The launcher starts PostgreSQL and, unless skipped, the existing `teachme-vllm` container. It waits for readiness before launching the apps. Model loading can take several minutes. Use `-VllmStartupTimeoutSeconds 900` for a longer wait.

On exit or startup failure, the launcher stops containers that it started. Containers already running before launch stay running. Container images, database volumes, and downloaded models are preserved.

### Choose a tutor model

Set `TEACHME_LLM_PROVIDER=openai` in `.env` for the cloud tutor or `TEACHME_LLM_PROVIDER=vllm` for Qwen served on your GPU. OpenAI is the default when the setting is absent. The switch applies to tutor answers, model-based chat routing, and query rewriting. AI quizzes, chapter exams, and AI marking use OpenAI.

The launcher starts the existing local model container automatically. The inference service uses port 8002. Create the container once using the [first-time setup and smoke test](docs/development.md#run-the-tutor-on-vllm).

## Langfuse tracing

Add your Langfuse project settings to the same local `.env`, then start or restart TeachMe. Use the base URL for your project’s region.

```dotenv
LANGFUSE_TRACING_ENABLED=true
LANGFUSE_PUBLIC_KEY=your_project_public_key
LANGFUSE_SECRET_KEY=your_secret_key
LANGFUSE_BASE_URL=https://cloud.langfuse.com
```

Send a message in Chat, then open **Tracing → Observations** in Langfuse and select a `teachme-study-turn` trace. The child observations show supervisor routing, query rewriting, retrieval, and answer generation and verification when those steps run. If the first answer lacks support, the trace can show a widened retrieval attempt and whether it found new context.

TeachMe records timings, passage counts, and outcome labels. For model calls, it also records the model name and token usage so Langfuse can estimate cost when pricing is available. TeachMe omits student messages, prompts, retrieved text, and answers from its observation fields. [Walk through a retrieval retry](docs/development.md#inspect-a-study-turn-in-langfuse)

The provider comparison verified model name, token counts, and duration in a live vLLM generation exported by the SDK. Dashboard verification is still pending. [Langfuse check](tests/provider-comparison.md#langfuse-generation)

### Observations preview

This TeachMe run shows study turns and exam tool calls alongside their status and latency. The Metadata column is masked.

<a href="docs/images/teachme-langfuse-observations.png"><img src="docs/images/teachme-langfuse-observations.png" width="100%" alt="TeachMe observations in Langfuse showing study turns, exam tool calls, statuses, and latency, with metadata masked"></a>

## Testing and evaluation

- **1,000 ground-truth questions** cover all 74 chapters in the bundled corpus, with 200 questions per subject. Each item includes an expected answer, required details, difficulty and a traceable evidence excerpt. [Dataset and validation command](evals/README.md)
- **Resumable automated evaluation** measures faithfulness, answer relevancy, context precision, and context recall over the same questions. Reports show overall and per-chapter results with supporting judge verdicts. [Evaluation commands](evals/README.md#run-the-evaluation)
- **Hybrid retrieval** found the labelled excerpt in the top five for 943 of 1,000 questions in the latest bundled-corpus run. [Verification results](tests/current-verification.md) · [Evaluation experiments](evals/evaluation-report.md)
- **Recorded regression baseline** includes 83 passing tests with PostgreSQL and MCP integration enabled. [Verification results](tests/current-verification.md) · [Chat smoke test](tests/chat-smoke-questions.txt)
- **OpenAI and local Qwen** were tested on the same 10 prompts, including two follow-ups and one unanswerable question. OpenAI scored **10/10** at **1.65 s** median response time. Qwen scored **6/10** at **2.76 s** and peaked at **6,785 MiB** of device-wide VRAM use on the RTX 4060. [Prompts, citations, and measured results](tests/provider-comparison.md)

Run the full regression suite with PostgreSQL and MCP integration enabled.

```powershell
docker compose up -d --wait postgres
$env:TEACHME_LLM_PROVIDER = "openai"
$env:TEACHME_TEST_POSTGRES = "1"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Remove-Item Env:\TEACHME_TEST_POSTGRES
Remove-Item Env:\TEACHME_LLM_PROVIDER
```
