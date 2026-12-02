# teachme

TeachMe is a study assistant for asking questions about lecture PDFs. The first milestone is a command-line chatbot that answers with source and page citations.

## Local setup

Use Python 3.11. From the repository root in PowerShell, create and verify the virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip --version
```

Run project Python commands with `.\.venv\Scripts\python.exe`. To activate the environment for your current PowerShell session, run `.\.venv\Scripts\Activate.ps1`.

## OpenAI API setup

Install the project dependencies from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Create a file named `.env` in the repository root and add your OpenAI API key:

```dotenv
OPENAI_API_KEY=your_openai_api_key_here
```

Replace the placeholder with your own key. Git ignores `.env`, so keep your key there and out of source code.

Run the connection check:

```powershell
.\.venv\Scripts\python.exe .\check_llm.py
```

## Project structure

- `teachme/` contains the Python application package. The PDF ingestion, retrieval, and CLI code will go here as the first milestone takes shape.
- `.venv/` contains the local Python environment and is ignored by Git.
