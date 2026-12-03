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

## Build an index and start the chatbot

Use `physicslens-graphs-of-motion.pdf` from the [O-Level Physics sources](data/olevel-physics-6091/README.md). If the PDF is missing, open the linked Graphs of Motion lesson and save it as a PDF at the path below. You can also substitute a path to your own text-based PDF.

```powershell
$python = ".\.venv\Scripts\python.exe"
$pdf = ".\data\olevel-physics-6091\physicslens-graphs-of-motion.pdf"
$embeddings = Join-Path $env:TEMP "teachme-embeddings.json"
$index = ".\indexes\physics-motion"

& $python -m teachme.embeddings $pdf --chunk-size 40 --overlap 10 |
    Set-Content -Encoding UTF8 $embeddings
& $python -m teachme.vector_store build $embeddings $index
& $python -m teachme.chat $index
```

The first embedding run downloads `all-MiniLM-L6-v2`. The index stores vectors in `index.faiss` and keeps the matching text, citations, and embedding model in `chunks.json`. Keep both files together. Once the index exists, run only the chat command to reuse it. To rebuild, choose a new index directory.

The chat command uses `gpt-6-luna` and retrieves up to three passages by default. Use `--model` or `--top-k` to change those settings. Each question is handled independently.

## Example chatbot session

The wording and page numbers can vary with the model response and your PDF export.

```text
TeachMe ready. Type /exit to quit.
You: How do I find acceleration from a velocity-time graph?
TeachMe: Take the gradient of the velocity-time graph. [physicslens-graphs-of-motion.pdf, p. 3]

You: What is the capital of Italy?
TeachMe: The retrieved passages do not provide enough information to answer.

You: /exit
```

For another physics check, ask what the area under a velocity-time graph represents. Look for **displacement**, then open the cited page and confirm it supports the answer.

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
