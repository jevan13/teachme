# TeachMe MCP tools

TeachMe exposes seven tools through a local Model Context Protocol server. The server runs as a child process over standard input and output (stdio). It uses the same PostgreSQL database, retrieval pipeline, quiz workflow, and exam rules as the web app.

## Set up and discover tools

Install the project requirements and start PostgreSQL using the [local setup guide](../README.md#run-locally). Index the subject corpus for searches and practice quizzes. Run the MCP Inspector from the repository root. The Inspector needs Node.js and npm.

```powershell
npx.cmd -y --package=node@22.23.4 --package=@modelcontextprotocol/inspector@2.19.0 -- mcp-inspector .\.venv\Scripts\python.exe -m teachme.mcp_server
```

In Inspector, choose **Connect**, open **Tools**, and list the tools. The plain command `.\.venv\Scripts\python.exe -m teachme.mcp_server` starts the server and waits for an MCP client on stdio. A separate web server is optional for MCP tool calls.

## Tool contracts

| Tool | Example arguments | Result |
| --- | --- | --- |
| `list_subjects` | `{}` | Indexed subject and PDF collections, their IDs, and chapter counts. |
| `list_chapters` | `{"collection":"sec-2027-physics"}` | Chapter codes and titles in the selected collection. |
| `search_materials` | `{"query":"average velocity","collection":"sec-2027-physics","chapter":"02","mode":"keyword","top_k":3}` | Passages with source, page, text, and score. An empty search returns an empty list. |
| `get_exam_format` | `{"subject":"physics","paper":2}` | Duration, marks, instructions, and question slots, including optional sections. |
| `generate_practice_quiz` | `{"topic":"Average velocity using displacement and time","collection":"sec-2027-physics","chapter":"02"}` | Saves a verified quiz and returns its ID, question, and total marks. |
| `generate_exam` | `{"subject":"physics","paper":1}` | Saves a paper and returns the student-facing questions and exam ID. |
| `mark_exam` | `{"exam_id":"<UUID from generate_exam>","answers":{"1":"B"}}` | Saves a grade and returns marks, feedback, and model answers. |

Use a collection ID such as `sec-2027-physics` for study tools. Exam tools take subject IDs `a-math`, `e-math`, `physics`, `chemistry`, or `biology`. For structured exam questions, send answer parts by label, for example `{"answers":{"1":{"a":"3","b":"x+2"}}}`. An identical marking retry returns the recorded grade. A different submission after grading returns an error.

Search, catalogue, and format tools are read-only. Quiz generation, paper generation, and marking write to the configured database, so use a trusted local client. The average-velocity quiz and whole-subject exams run without OpenAI credits. Other quiz topics, chapter-filtered exams, and older AI-generated written marking may call OpenAI.

## Connect TeachMe Chat to MCP

Set the environment variable before launching the student FastAPI app. The running worker keeps one MCP client connected to a child process and uses `search_materials` from its existing study workflow. A failed MCP search falls back to the normal PostgreSQL retriever. The app’s default is direct retrieval.

```powershell
$env:TEACHME_MCP_RETRIEVAL = "1"
.\.venv\Scripts\python.exe -m uvicorn teachme.api:app --host 127.0.0.1 --port 8000
```

A local test question is “What is the formula for average velocity?” Select Physics and Kinematics to verify that the tutor returns an answer with its source.

## Test

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_mcp*.py" -v
$env:TEACHME_TEST_POSTGRES = "1"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Remove-Item Env:\TEACHME_TEST_POSTGRES
```

The PostgreSQL-enabled tests discover and call the seven tools over real stdio, compare search with direct retrieval, and verify that the tutor can search through MCP. They generate and mark test papers and remove the records afterward. The AI quiz test uses controlled model responses to check the examiner and verifier without an external API call.

The PostgreSQL test suite covers all seven tools over modern stdio, legacy tool discovery, and the tutor’s direct-search fallback on an MCP transport failure. [Latest test results](../tests/release-test-results.md)
