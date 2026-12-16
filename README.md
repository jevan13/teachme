# TeachMe

TeachMe is a study assistant for Singapore’s SEC G3 examinations. Students can ask questions with source citations, practise a topic, or generate and mark a full paper in Additional Mathematics, Mathematics, Physics, Chemistry, or Biology.

## App preview

**Chat** lets students filter by subject and chapter, ask follow-up questions, and request a quiz. The example shows a cited Physics answer and a practice question generated locally.

![TeachMe Chat showing a cited average-velocity explanation and a two-mark Physics quiz](docs/images/teachme-chat.png)

**Exams** lets students choose a subject and paper, resume their last paper, and get marks and feedback by question or subpart.

![TeachMe Exams setup showing Additional Mathematics Paper 2 and its format, duration, and marks](docs/images/teachme-exams.png)

## Features

| Feature | How it works |
| --- | --- |
| **Grounded tutoring** | Searches indexed notes by subject and chapter. TeachMe checks the model’s quoted evidence before displaying source or page citations and reports insufficient evidence when the checks fail. |
| **Multi-agent practice** | A supervisor routes requests to a tutor or examiner. The examiner drafts questions and rubrics, the marker proposes grades, and verification checks the output. A rejected quiz gets one revision attempt with feedback. |
| **Local exams** | All ten whole-subject written practice papers generate and mark without OpenAI calls. Templates vary the numbers and calculate their answers. Structured papers award marks by subpart for supported numeric, algebraic, and short-text answers. |
| **Persistent conversations** | PostgreSQL stores chat history, quizzes, papers, and grades. LangGraph checkpoints let an interrupted web chat request resume when the student resends the saved message. |
| **PDF ingestion and review** | Students upload PDFs for review. A separate token-protected admin API publishes approved PDFs with searchable text to the retrieval index. |
| **Retrieval evaluation** | A labelled benchmark compares semantic, keyword, hybrid, and reranked search across five subjects. |

## Architecture

```mermaid
flowchart LR
    notes[SEC G3 study notes] --> ingest[Extract, chunk and embed]
    uploads[Student PDF uploads] --> admin[Admin reviews and publishes]
    admin --> ingest
    ingest --> db[(PostgreSQL and pgvector)]

    chat[Chat] --> api[FastAPI]
    examTab[Exams tab] --> api
    api --> studyFlow[LangGraph study workflow]
    studyFlow --> search[Filter, search and optionally rerank]
    search --> db
    search --> tutor[OpenAI drafts a grounded answer]
    tutor --> cite[Verify quoted evidence]

    studyFlow -->|Checkpoints| db
    api --> exams[Local exam generation and marking]
    exams --> db
```

### Quiz generation workflow

```mermaid
flowchart LR
    request[Student requests practice] --> supervisor[Supervisor identifies topic]
    supervisor --> examiner[Examiner drafts question and rubric]
    examiner --> verifier{Verifier checks evidence and rubric}
    verifier -->|Approved| save[Save and display quiz]
    verifier -->|First rejection| examiner
    verifier -->|Second rejection| error[Report verification failure]
```

The [editable workflow diagrams](docs/agent-workflow.md) show the tutor, quiz, exam-routing, and marking branches in more detail.

## Technical stack

| Technology | Used for |
| --- | --- |
| **Python, FastAPI, Uvicorn, Pydantic** | Typed REST endpoints, validation, separate student and admin services, and interactive OpenAPI docs. [Student API](teachme/api.py) · [Admin API](teachme/admin_api.py) |
| **LangGraph, LangChain Core** | LangGraph state graphs handle routing, conditional branches, retry loops, and recovery. LangChain Core supports the LangGraph runtime. [Study graph](teachme/study_workflow.py) · [Checkpointing](teachme/checkpointing.py) |
| **PostgreSQL, pgvector, Psycopg, Docker Compose** | SQL metadata filters, cosine similarity, full-text retrieval, and durable storage for conversations, exam state, and checkpoints. [Database and retrieval](teachme/postgres_store.py) · [Compose configuration](compose.yaml) |
| **PyMuPDF, Sentence Transformers, FAISS** | PDF text and page extraction, chunk embeddings, optional cross-encoder reranking, and a local FAISS workflow with migration to pgvector. [PDF ingestion](teachme/pdf_ingestion.py) · [Embeddings](teachme/embeddings.py) · [FAISS](teachme/vector_store.py) |
| **OpenAI Responses API, SymPy** | Structured tutoring, quiz, and grading responses where AI is needed. SymPy checks supported algebraic equivalents for local exam marking. [Grounded answers](teachme/answer.py) · [Local rubrics](teachme/local_exam_rubrics.py) |
| **HTML, CSS, JavaScript, unittest** | Browser chat and exam forms, plus agent-level, workflow, persistence, and regression tests. [Frontend](teachme/web/) · [Test results](tests/agent-test-results.md) |

## Run locally

Use Python 3.11 and Docker Desktop with Linux containers. Run these commands from the repository root in PowerShell.

```powershell
python -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.txt

if (-not (Test-Path .env.postgres)) {
    & $python -c "from pathlib import Path; from secrets import token_urlsafe; Path('.env.postgres').write_text('TEACHME_POSTGRES_PASSWORD=' + token_urlsafe(32), encoding='ascii')"
}

docker compose --env-file .env.postgres up -d --wait
& $python -m teachme.postgres_store init
```

On a fresh database, build the subject collections to use Chat. The first run downloads the mapped sources and the embedding model. [Corpus guide and source list](data/sec-g3-2027/README.md)

```powershell
& $python -m teachme.sec_corpus .\data\sec-g3-2027 --download
```

For AI-assisted tutoring, general quiz generation, or AI marking, create a local `.env` file containing `OPENAI_API_KEY=your_openai_api_key_here`. The ten whole-subject exam papers and the example average-velocity quiz work without OpenAI credits. The quiz still needs the Physics notes indexed.

```powershell
& $python -m uvicorn teachme.api:app --reload --reload-dir teachme --host 127.0.0.1 --port 8000
```

Open [TeachMe Chat](http://127.0.0.1:8000/), [Exams](http://127.0.0.1:8000/exams), or the [student API docs](http://127.0.0.1:8000/docs).

## Testing and evaluation

- **41 automated tests passed**, including 8 individual agent tests, 7 LangGraph workflow tests, and 3 FastAPI and PostgreSQL integration tests. AI paths use controlled model responses. [Full test log and rerun command](tests/agent-test-results.md)
- On the 15-question labelled retrieval set, **hybrid search found a labelled passage in the top three for 11 of 15 questions**. Semantic and reranked hybrid found 10 of 15, and keyword search found 3 of 15. [Benchmark dataset](data/sec-g3-2027/retrieval-benchmark.json)
- The [developer guide](docs/development.md) covers the admin API, CLI, benchmark commands, PDF workflow, FAISS migration, and service shutdown.

```powershell
& $python -m unittest discover -s tests -v
& $python -m teachme.benchmark --top-k 3
```
