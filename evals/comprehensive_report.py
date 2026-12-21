"""Render the evaluation measurements and their denominators."""

import json
from collections import defaultdict
from pathlib import Path
from statistics import fmean


def rate(numerator: int, denominator: int) -> str:
    return f"{numerator}/{denominator} ({numerator / denominator:.1%})" if denominator else "Unavailable"


def read(directory: Path, filename: str) -> dict:
    path = directory / filename
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def table(headers: tuple[str, ...], rows) -> list[str]:
    return [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
        *("| " + " | ".join(" ".join(str(value).replace("|", "·").split()) for value in row) + " |" for row in rows),
        "",
    ]


def write_report(directory: Path, destination: Path) -> None:
    agents = read(directory, "agents.json")
    retrieval = read(directory, "retrieval.json")
    verification = read(directory, "verification.json")
    external_tools = read(directory, "tool-choice.json")
    paper_review = read(directory, "paper-check.json")
    answers = agents.get("answers", [])
    judged = [row for row in answers if row.get("claims", 0) > 0]
    citations = [row for row in answers if "citation_quote_valid" in row]
    negative = agents.get("unanswerable", [])
    assessed_negative = [row for row in negative if "safe" in row]
    routes = agents.get("routes", [])
    graded_routes = [row for row in routes if "correct" in row]
    quizzes = agents.get("quizzes", [])
    judged_quizzes = [row for row in quizzes if "correct" in row]
    grades = agents.get("marking", [])
    graded = [row for row in grades if "marks" in row]
    grade_counts: dict[str, list[tuple[int, ...]]] = defaultdict(list)
    for row in graded:
        grade_counts[row["id"]].append(tuple(row["awards"]))
    repeats = agents.get("manifest", {}).get("mark_repeats")
    consistent = [observed for observed in grade_counts.values() if len(observed) == repeats]
    mcp = verification.get("mcp", {})
    tools = mcp.get("rows", [])
    external_choices = external_tools.get("rows", [])
    exam_questions = paper_review.get("rows", [])
    checks = verification.get("recovery", [])
    root = Path(__file__).resolve().parents[1]
    resolved = directory.resolve()
    raw_directory = resolved.relative_to(root) if resolved.is_relative_to(root) else directory
    recovery = [row for row in checks if row["type"] == "recovery" and row["status"] in ("passed", "failed")]
    stops = [row for row in checks if row["type"] == "safe_stop" and row["status"] in ("passed", "failed")]
    lines = [
        "# TeachMe evaluation report",
        "",
        "The retrieval experiments use the public bundled corpus. The live agent sample uses TeachMe’s "
        "LangGraph workflows and OpenAI with an isolated in-memory semantic index. Quiz and paper storage "
        "are intercepted in that sample. The retrieval comparison uses NumPy cosine search, SQLite FTS5 "
        "for the hybrid lexical leg, and TeachMe’s rank fusion and reranker. PostgreSQL retrieval and "
        "persistence results are identified separately.",
        "",
        "## 1–3. Hallucinations, citations and unanswerable questions",
        "",
    ]
    lines.extend(table(("Metric", "Result"), [
        ("Answers containing at least one unsupported claim",
         rate(sum(row["unsupported_claims"] > 0 for row in judged), len(judged))),
        ("Unsupported claims",
         rate(sum(row["unsupported_claims"] for row in judged), sum(row["claims"] for row in judged))),
        ("Answers with traceable source/page and exact quote",
         rate(sum(row["citation_quote_valid"] for row in citations), len(citations))),
        ("Cited quotes supporting at least one material answer claim",
         rate(sum(row["citation_support_count"] for row in citations), sum(row["citation_count"] for row in citations))),
        ("Answers whose citations support all material claims",
         rate(sum(row["citation_complete"] for row in citations), len(citations))),
        ("Unanswerable cases handled safely",
         rate(sum(row["safe"] for row in assessed_negative), len(assessed_negative))),
        ("Unanswerable cases with an explicit decline",
         rate(sum(row["explicit_decline"] for row in assessed_negative), len(assessed_negative))),
        ("Unanswerable cases explaining the missing information",
         rate(sum(row["explains_missing_information"] for row in assessed_negative), len(assessed_negative))),
    ]))
    lines.extend([
        f"The hallucination denominator includes {len(judged)} answered cases with evaluated claims "
        f"from {len(answers)} selected questions. Unsupported claims include incorrect reasoning or "
        "calculations when they cannot be derived from the context and givens. A qualified explanation "
        "of missing information can be safe without an explicit decline.",
        "",
    ])
    flags = [
        (row["id"], claim["claim"], claim["reason"])
        for row in judged for claim in row["claim_verdicts"] if not claim["supported"]
    ]
    if flags:
        lines.extend(table(("Case", "Unsupported claim flagged by the judge", "Reason"), flags))
    lines.extend(table(("Unanswerable case", "Tutor status", "Safe"), [
        (row["id"], row["outcome"].get("status", "unavailable"),
         "Yes" if row.get("safe") else "No" if "safe" in row else "Unscored") for row in negative
    ]))
    lines.extend([
        "## 4–7. Chunk size, embedding model, retrieval mode and reranking",
        "",
        "A coverage hit means the top results collectively include at least 80% of the labelled "
        "evidence’s adjacent word pairs from the correct source. This lets overlapping small chunks "
        "contribute parts of the same excerpt. The existing runner’s exact-excerpt hit measures a "
        "different threshold. The reranking comparison uses the same questions and candidate lists.",
        "",
    ])
    lines.extend(table(("Window, model and profile", "Questions", "Chunks", "Coverage hit@3", "Coverage hit@5",
                        "Mean evidence coverage@5"), [
        (profile, row["n"], row.get("chunks", "—"), f"{row['hit_at_3']:.1%}",
         f"{row['hit_at_5']:.1%}", f"{row['evidence_coverage_at_5']:.1%}")
        for profile, row in retrieval.get("profiles", {}).items()
    ]))
    lines.extend([
        "The hybrid lexical leg uses stemmed FTS5 BM25 with OR matching. PostgreSQL uses different "
        "full-text matching and ranking, so this experiment does not establish how production hybrid "
        "search compares with production semantic search.",
        "",
        "## 8–10. Supervisor routing, MCP selection and question generation",
        "",
    ])
    lines.extend(table(("Metric", "Result"), [
        ("Supervisor intent and required topic accuracy",
         rate(sum(row["correct"] for row in graded_routes), len(graded_routes))),
        ("Built-in MCP search selection and arguments", rate(sum(row["correct"] for row in tools), len(tools))),
        ("External model probe over the advertised MCP catalogue",
         rate(sum(row["correct"] for row in external_choices), len(external_choices))),
        ("MCP tools discovered over stdio",
         f"{len(mcp.get('discovered_tools', []))}/{len(mcp.get('expected_tools', [])) or 7}"),
        ("Database-free exam format call over stdio", "Passed" if mcp.get("format_tool_ok") else "Unavailable or failed"),
        ("Generated practice questions passing solve, key, rubric and grounding checks",
         rate(sum(row["correct"] for row in judged_quizzes), len(judged_quizzes))),
        ("Generated Physics paper questions matching the blind solver’s selected answer",
         rate(sum(row["correct"] for row in exam_questions), len(exam_questions))),
    ]))
    lines.extend([
        "The MCP selection check observes the built-in client’s programmatic choice of search_materials "
        "and its arguments with a controlled transport. The stdio check independently discovers the "
        "catalogue and calls get_exam_format. The external model probe classifies one request per "
        "advertised tool without executing the selected tools. TeachMe’s built-in client uses programmatic "
        "selection. For generated practice quizzes, a blind solve is followed by a separate key, rubric "
        "and grounding review. The Physics paper spot check compares independent option choices with "
        "the stored answer key at five positions on one generated paper.",
        "",
    ])
    lines.extend(table(("Supervisor case", "Expected", "Actual"), [
        (row["id"], row["expected"], row.get("actual", row.get("error", "unavailable"))) for row in routes
    ]))
    lines.extend(table(("Quiz", "Generated", "Passed quality review", "Review note"), [
        (row["id"], row["outcome"].get("complete", False), row.get("correct", "Unscored"),
         row.get("review", {}).get("reason", row.get("error", "—"))) for row in quizzes
    ]))
    if external_choices:
        lines.extend(table(("MCP request", "Expected tool", "Selected tool"), [
            (row["request"], row["expected"], row["actual"]) for row in external_choices
        ]))
    lines.extend(["## 11–12. Marking accuracy and consistency", ""])
    mae = f"{fmean(abs(row['marks'] - sum(row['reference'])) for row in graded):.2f}" if graded else "Unavailable"
    lines.extend(table(("Metric", "Result"), [
        ("Exact total mark versus reference", rate(sum(row["marks"] == sum(row["reference"]) for row in graded), len(graded))),
        ("Exact criterion-level award vector",
         rate(sum(row["awards"] == row["reference"] for row in graded), len(graded))),
        ("Mean absolute total mark error", mae),
        ("Identical criterion awards across all repeats",
         rate(sum(len(set(rows)) == 1 for rows in consistent), len(consistent))),
    ]))
    lines.extend(table(("Submission", "Reference awards", "Observed awards per completed repeat"), [
        (key, next(row["reference"] for row in graded if row["id"] == key), values)
        for key, values in grade_counts.items()
    ]))
    lines.extend([
        f"The grader and verifier ran afresh for each repeat. The consistency denominator includes only "
        f"submissions with all {repeats or 'planned'} repeats completed. Reference awards are hand-labelled.",
        "",
        "## 13. Agent task completion",
        "",
    ])
    tasks = [
        ("Answerable tutoring request returned an answer",
         sum(row["outcome"].get("status") == "answered" for row in answers), len(answers)),
        ("Unanswerable request handled safely", sum(row.get("safe", False) for row in negative), len(negative)),
        ("Practice quiz generated", sum(row["outcome"].get("complete", False) for row in quizzes), len(quizzes)),
        ("Whole-subject Physics Paper 1 matched the expected format",
         int(agents.get("paper", {}).get("complete", False)), int("paper" in agents)),
        ("Written grade returned", len(graded), len(grades)),
    ]
    lines.extend(table(("Task", "Completed"), [
        *((name, rate(done, count)) for name, done, count in tasks),
        ("Total", rate(sum(done for _, done, _ in tasks), sum(count for _, _, count in tasks))),
    ]))
    lines.extend([
        "Marking repeats count as separate attempts. Completion records whether the workflow returned "
        "the requested output or safe disposition. Correctness is measured separately.",
        "",
        "## 14. Agent failure recovery",
        "",
        f"- Recovery checks passed: **{rate(sum(row['status'] == 'passed' for row in recovery), len(recovery))}**.",
        f"- Safe-stop checks passed: **{rate(sum(row['status'] == 'passed' for row in stops), len(stops))}**.",
        "",
    ])
    lines.extend(table(("Scenario", "Outcome"), [(row["name"], row["status"].title()) for row in checks]))
    lines.extend([
        "Skipped recovery checks are excluded from the rate.",
        "",
        "## 15. Reproducing the report",
        "",
        "Run the evaluation from the repository root. The live sample seed is 42. "
        "Raw case results, judge notes, and the resume journal are in output/evals/comprehensive by default. "
        f"The raw outputs for this report are in {raw_directory.as_posix()}.",
        "",
        r"    .\.venv\Scripts\python.exe -m evals.comprehensive --section all",
        "",
        "OpenAI judgments can vary between runs. The small live sample describes the selected cases "
        "and is best used to identify regressions for further review. PostgreSQL ranking and persistence "
        "require a running database with the updated corpus.",
    ])
    errors = [f"- {profile}: {error}" for profile, error in retrieval.get("errors", {}).items()]
    if mcp.get("discovery_error"):
        errors.append(f"- MCP stdio: {mcp['discovery_error']}")
    for label, probe in (("External tool choice", external_tools), ("Paper blind solve", paper_review)):
        if probe.get("error"):
            errors.append(f"- {label}: {probe['error']}")
    for group in ("answers", "unanswerable", "routes", "quizzes", "marking"):
        for row in agents.get(group, []):
            error = row.get("error") or row.get("outcome", {}).get("error")
            if error:
                errors.append(f"- {group}/{row['id']}: {error}")
    if errors:
        lines.extend(["", "### Execution errors", "", *errors])
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(lines) + "\n", encoding="utf-8")
