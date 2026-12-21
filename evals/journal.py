"""Persist evaluation stages so interrupted runs can resume after a paid call."""

import json
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Callable
from pathlib import Path
from statistics import fmean

from evals.scoring import METRICS


class Journal:
    def __init__(self, db: sqlite3.Connection, manifest: dict) -> None:
        self.db = db
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS manifest (id INTEGER PRIMARY KEY CHECK (id = 1), payload TEXT);
            CREATE TABLE IF NOT EXISTS stages (
                case_id TEXT, stage TEXT, payload TEXT, PRIMARY KEY (case_id, stage)
            );
            CREATE TABLE IF NOT EXISTS failures (
                case_id TEXT, stage TEXT, error TEXT, PRIMARY KEY (case_id, stage)
            );
        """)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.db.execute("INSERT OR IGNORE INTO manifest VALUES (1, ?)", (json.dumps(manifest),))
            saved = json.loads(self.db.execute("SELECT payload FROM manifest WHERE id = 1").fetchone()[0])
            if saved != manifest:
                changed = ", ".join(key for key in manifest if manifest[key] != saved.get(key))
                raise ValueError(f"Run configuration changed ({changed}). Use a new output directory.")

    def stage(self, case_id: str, name: str, operation: Callable[[], dict]) -> dict:
        try:
            with self.db:
                # Lock before looking up the stage so simultaneous resumes cannot pay twice.
                self.db.execute("BEGIN IMMEDIATE")
                row = self.db.execute(
                    "SELECT payload FROM stages WHERE case_id = ? AND stage = ?", (case_id, name),
                ).fetchone()
                if row is not None:
                    return json.loads(row[0])
                result = operation()
                self.db.execute(
                    "INSERT INTO stages VALUES (?, ?, ?)",
                    (case_id, name, json.dumps(result, ensure_ascii=False, allow_nan=False)),
                )
                self.db.execute("DELETE FROM failures WHERE case_id = ? AND stage = ?", (case_id, name))
                return result
        except (sqlite3.Error, OSError):
            raise
        except Exception as error:
            with self.db:
                self.db.execute(
                    "INSERT OR REPLACE INTO failures VALUES (?, ?, ?)",
                    (case_id, name, type(error).__name__),
                )
            raise

    def results(self, cases: list[dict], mode: str) -> list[dict]:
        by_case: dict[str, dict[str, dict]] = defaultdict(dict)
        for case_id, stage, payload in self.db.execute("SELECT case_id, stage, payload FROM stages"):
            by_case[case_id][stage] = json.loads(payload)
        failures: dict[str, dict[str, str]] = defaultdict(dict)
        for case_id, stage, error in self.db.execute("SELECT case_id, stage, error FROM failures"):
            failures[case_id][stage] = error

        rows = []
        for case in cases:
            stages = by_case[case["id"]]
            result = {**case, **dict.fromkeys(METRICS), **stages.get("capture", {})}
            needed = {"capture"}
            if mode != "rank-only" and result.get("status") != "routing_error":
                needed.add("context")
            if result.get("status") == "answered":
                needed.update(("faithfulness", "relevancy"))
            for name in ("context", "faithfulness", "relevancy"):
                result.update(stages.get(name, {}))
            result["complete"] = needed <= stages.keys()
            result["errors"] = failures.get(case["id"], {})
            rows.append(result)
        return rows


def summarize(rows: list[dict]) -> dict:
    status = Counter(row.get("status", "pending") for row in rows)
    metrics = {}
    for key in (*METRICS, "hit_at_3", "hit_at_5"):
        values = [row[key] for row in rows if row.get(key) is not None]
        metrics[key] = {"mean": fmean(values) if values else None, "n": len(values)}
    answered = status["answered"] + status["declined"] + status["routing_error"]
    return {
        "selected": len(rows),
        "completed": sum(row["complete"] for row in rows),
        "cases_with_errors": sum(bool(row["errors"]) for row in rows),
        "status": dict(status),
        "answer_coverage": status["answered"] / answered if answered else None,
        "metrics": metrics,
    }


def report(directory: Path, manifest: dict, rows: list[dict]) -> dict:
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        groups[f"subject/{row['subject']}"].append(row)
        groups[f"chapter/{row['subject']}/{row['chapter']}"].append(row)
        groups[f"difficulty/{row['difficulty']}"].append(row)
    summary = {
        "run": manifest,
        "overall": summarize(rows),
        "groups": {key: summarize(group) for key, group in sorted(groups.items())},
    }
    for name, content in (
        ("summary.json", json.dumps(summary, ensure_ascii=False, indent=2) + "\n"),
        ("results.jsonl", "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)),
    ):
        temporary = directory / f".{name}.tmp"
        temporary.write_text(content, encoding="utf-8")
        temporary.replace(directory / name)
    return summary
