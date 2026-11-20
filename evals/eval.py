#!/usr/bin/env python3
"""Eval harness for the speckit-review skill.

Standard library only (Python 3.9+). Subcommands:

  validate   check case files, and optionally a findings.json
  prepare    check out a case's repository at its head commit
  run        prepare, run the skill through `omp -p`, then grade
  grade      match a findings.json against a case's expected findings
  adjudicate ask omp's judge role about findings the matcher left open
  trace      show at which stage of a run each expected item was lost
  calibrate  compare the judge's answers of a run with what the arbiter decided
  summary    aggregate the grades under evals/results/
  mine       turn a pull request's review comments into a draft case

See evals/README.md.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shlex
import shutil
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent
CASES = ROOT / "cases"
CACHE = ROOT / ".cache"
RESULTS = ROOT / "results"

PASSES = ["intent", "ground-truth", "blast-radius", "semantics", "feasibility", "governance"]
SEVERITIES = ["blocker", "major", "minor"]
BUCKETS = ["auto", "proposed", "question"]
VERDICTS = ["revise", "discuss", "ready"]

# Matching weights and thresholds. A match needs two independent signals:
# the artifact anchor alone (0.45) or the keywords alone (0.30) are not enough.
W_ANCHOR = 0.45
W_EVIDENCE = 0.25
W_KEYWORDS = 0.30
SAME_FILE_CREDIT = 0.25
MATCH_AT = 0.55
UNCERTAIN_AT = 0.35
DEFAULT_WINDOW = 6

BUILTIN_CONFIGS = {
    "dual": {"skill_args": "probes=2", "omp_args": []},
    "single": {"skill_args": "probes=1", "omp_args": []},
    "dual-fulljudge": {"skill_args": "probes=2 judge=full", "omp_args": []},
    "dual-nojudge": {"skill_args": "probes=2 judge=off", "omp_args": []},
}


class EvalError(Exception):
    """A problem the user can fix. Printed without a traceback."""


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------

def read_json(path: Path) -> Any:
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        raise EvalError(f"file not found: {path}")
    except json.JSONDecodeError as err:
        raise EvalError(f"{path} is not valid JSON: {err}")


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def git(args: List[str], cwd: Optional[Path] = None, check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and proc.returncode != 0:
        raise EvalError(f"git {' '.join(args)} failed:\n{proc.stderr.strip()}")
    return proc


def norm_text(text: str) -> str:
    """Lowercase, drop Markdown emphasis and code marks, collapse whitespace."""
    text = re.sub(r"[*`_]", "", text or "")
    return re.sub(r"\s+", " ", text).strip().lower()


def as_list(value: Any) -> List[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


# --------------------------------------------------------------------------
# Cases
# --------------------------------------------------------------------------

def case_path(ref: str) -> Path:
    candidate = Path(ref)
    if candidate.is_file():
        return candidate
    if candidate.is_dir() and (candidate / "case.json").is_file():
        return candidate / "case.json"
    by_id = CASES / ref / "case.json"
    if by_id.is_file():
        return by_id
    raise EvalError(f"no case found for '{ref}' (looked for a file, a directory, and {by_id})")


def load_case(ref: str) -> Dict[str, Any]:
    path = case_path(ref)
    case = read_json(path)
    case["_path"] = str(path)
    return case


def validate_case(case: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    """Return (errors, warnings) for one case."""
    errors: List[str] = []
    warnings: List[str] = []
    draft = bool(case.get("draft"))

    for key in ("id", "repo", "head", "feature_dir"):
        if not isinstance(case.get(key), str) or not case.get(key):
            errors.append(f"missing or empty '{key}'")
    if case.get("schema") != "speckit-review/case@1":
        errors.append("'schema' must be 'speckit-review/case@1'")
    for key in ("head", "base"):
        value = case.get(key)
        if value is not None and not re.fullmatch(r"[0-9a-f]{40}", str(value)):
            errors.append(f"'{key}' must be a full 40-character commit id")
    if case.get("split") not in ("dev", "holdout"):
        errors.append("'split' must be 'dev' or 'holdout'")
    if not isinstance(case.get("control"), bool):
        errors.append("'control' must be true or false")

    seen = set()
    for group in ("expected", "forbidden"):
        items = case.get(group, [])
        if not isinstance(items, list):
            errors.append(f"'{group}' must be a list")
            continue
        for index, item in enumerate(items):
            where = f"{group}[{index}]"
            ident = item.get("id")
            if not ident:
                errors.append(f"{where}: missing 'id'")
            elif ident in seen:
                errors.append(f"{where}: duplicate id '{ident}'")
            seen.add(ident)
            if not item.get("summary"):
                errors.append(f"{where}: missing 'summary'")
            anchors = as_list(item.get("artifact"))
            if not anchors:
                errors.append(f"{where}: needs at least one 'artifact' anchor")
            for anchor in anchors:
                if not anchor.get("path") or not isinstance(anchor.get("line"), int):
                    errors.append(f"{where}: each artifact anchor needs 'path' and an integer 'line'")
            for ev in as_list(item.get("evidence")):
                if not ev.get("path"):
                    errors.append(f"{where}: each evidence entry needs 'path'")
            if group == "expected":
                if item.get("pass") not in PASSES:
                    (warnings if draft else errors).append(f"{where}: 'pass' must be one of {PASSES}")
                if not isinstance(item.get("must"), bool):
                    (warnings if draft else errors).append(f"{where}: 'must' must be true or false")
                if item.get("verified") is False:
                    (warnings if draft else errors).append(f"{where}: not verified against the repository yet")
            if not item.get("keywords"):
                warnings.append(f"{where}: no 'keywords'; matching will rely on line anchors and evidence paths")
            required = item.get("must_mention")
            if required is not None and not (isinstance(required, list) and required
                                             and all(isinstance(k, str) and k for k in required)):
                errors.append(f"{where}: 'must_mention' must be a non-empty list of terms")

    if case.get("control") and case.get("expected"):
        warnings.append("a control case normally has no 'expected' items, only 'forbidden' ones")
    if not case.get("control") and not case.get("expected"):
        errors.append("a case that is not a control needs 'expected' items")
    if draft:
        warnings.append("case is marked as draft")
    return errors, warnings


# --------------------------------------------------------------------------
# Findings
# --------------------------------------------------------------------------

def validate_findings(doc: Any) -> List[str]:
    """Check the parts of findings.json the grader and the report rely on."""
    errors: List[str] = []
    if not isinstance(doc, dict):
        return ["findings.json must be a JSON object"]
    if doc.get("schema") != "speckit-review/findings@1":
        errors.append("'schema' must be 'speckit-review/findings@1'")
    if doc.get("verdict") not in VERDICTS:
        errors.append(f"'verdict' must be one of {VERDICTS}")
    for key in ("findings", "questions", "held"):
        if not isinstance(doc.get(key), list):
            errors.append(f"'{key}' must be a list")
    seen = set()
    for index, finding in enumerate(doc.get("findings") or []):
        where = f"findings[{index}]"
        if not isinstance(finding, dict):
            errors.append(f"{where}: must be an object")
            continue
        ident = finding.get("id")
        if not ident or ident in seen:
            errors.append(f"{where}: missing or duplicate 'id'")
        seen.add(ident)
        if finding.get("pass") not in PASSES:
            errors.append(f"{where}: 'pass' must be one of {PASSES}")
        if finding.get("severity") not in SEVERITIES:
            errors.append(f"{where}: 'severity' must be one of {SEVERITIES}")
        if finding.get("bucket") not in BUCKETS:
            errors.append(f"{where}: 'bucket' must be one of {BUCKETS}")
        for key in ("title", "statement"):
            if not finding.get(key):
                errors.append(f"{where}: missing '{key}'")
        artifact = finding.get("artifact")
        if not isinstance(artifact, dict) or not artifact.get("path") or not isinstance(artifact.get("line"), int):
            errors.append(f"{where}: 'artifact' needs 'path' and an integer 'line'")
        evidence = finding.get("evidence")
        if not isinstance(evidence, list) or not evidence:
            errors.append(f"{where}: needs at least one 'evidence' entry (otherwise it is a question)")
        else:
            for ev in evidence:
                if not isinstance(ev, dict) or not ev.get("path"):
                    errors.append(f"{where}: each evidence entry needs 'path'")
    for index, question in enumerate(doc.get("questions") or []):
        if not isinstance(question, dict) or not question.get("question"):
            errors.append(f"questions[{index}]: missing 'question'")
    return errors


def judge_stats(path: Path) -> Optional[Dict[str, Any]]:
    """Summarize judge.json: how many states were sent and how many failed.

    The file is written by a model, so read it leniently.
    """
    if not path.is_file():
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            log = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return {"error": "judge.json is not valid JSON"}
    entries = log.get("entries") if isinstance(log, dict) else log
    if not isinstance(entries, list):
        return {"error": "judge.json has no 'entries' list"}
    by_question: Dict[str, Dict[str, int]] = {}
    warmup = {"sent": 0, "failed": 0}
    errors: Dict[str, int] = {}
    times: List[float] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        question = str(entry.get("question") or "?")
        # Warm-up attempts are kept apart: they say whether the judge could be
        # reached at all, not how it held up under load.
        slot = warmup if question.lower() == "warmup" else by_question.setdefault(question, {"sent": 0, "failed": 0})
        slot["sent"] += 1
        # An entry without 'ok' counts as answered unless it carries an error.
        if entry.get("ok") is False or (entry.get("ok") is None and entry.get("error")):
            slot["failed"] += 1
            reason = str(entry.get("error") or "unknown")[:80]
            errors[reason] = errors.get(reason, 0) + 1
        if isinstance(entry.get("ms"), (int, float)) and entry.get("ok") is not False and question.lower() != "warmup":
            times.append(float(entry["ms"]))
    sent = sum(slot["sent"] for slot in by_question.values())
    failed = sum(slot["failed"] for slot in by_question.values())
    stats: Dict[str, Any] = {
        "sent": sent,
        "failed": failed,
        "failure_rate": round(failed / sent, 3) if sent else None,
        "by_question": by_question,
        "warmup": warmup,
        "errors": errors,
        "median_ms": round(statistics.median(times)) if times else None,
    }
    # Values that keep rising inside a batch are times since the batch began,
    # not durations of single calls. Then the median says nothing; estimate the
    # total instead: the last value of each rising stretch, added up.
    timing = log.get("timing") if isinstance(log, dict) else None
    rising = sum(1 for a, b in zip(times, times[1:]) if b > a)
    if timing is None and len(times) >= 6 and rising >= 0.8 * (len(times) - 1):
        timing = "since_batch_start"
    stats["timing"] = timing
    if timing == "since_batch_start" and times:
        total = sum(a for a, b in zip(times, times[1:] + [0.0]) if b < a)
        stats["total_ms"] = round(total)
        stats["per_state_ms"] = round(total / len(times))
        stats["median_ms"] = None
    if isinstance(log, dict):
        for key in ("mode", "concurrency", "skipped", "stopped", "off_reason"):
            if key in log:
                stats[key] = log[key]
    return stats


def read_lenient(path: Path) -> Any:
    """Read a JSON file a model wrote. Return None when it is missing or broken."""
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None


def attach_run_files(result: Dict[str, Any], review_dir: Path) -> None:
    """Add what the run's own records say about the judge and degraded modes."""
    stats = judge_stats(review_dir / "judge.json")
    if stats is not None:
        result["judge"] = stats
    run = read_lenient(review_dir / "run.json")
    if isinstance(run, dict) and isinstance(run.get("degraded_reasons"), dict):
        result["degraded_reasons"] = {str(k): str(v) for k, v in run["degraded_reasons"].items()}


def check_anchors(doc: Dict[str, Any], repo: Path) -> Dict[str, Any]:
    """Check that every cited path, line and quote exists in the checkout."""
    problems: List[Dict[str, str]] = []
    checked = 0
    valid = 0
    cache: Dict[str, Optional[List[str]]] = {}

    def lines_of(rel: str) -> Optional[List[str]]:
        if rel not in cache:
            target = (repo / rel).resolve()
            try:
                target.relative_to(repo.resolve())
                cache[rel] = target.read_text(encoding="utf-8", errors="replace").splitlines()
            except (ValueError, OSError):
                cache[rel] = None
        return cache[rel]

    for finding in doc.get("findings") or []:
        ident = str(finding.get("id"))
        found: List[str] = []
        artifact = finding.get("artifact") or {}
        rel = artifact.get("path") or ""
        content = lines_of(rel) if rel else None
        line = artifact.get("line")
        if content is None:
            found.append(f"artifact path missing: {rel}")
        elif not isinstance(line, int) or line < 1 or line > len(content):
            found.append(f"artifact line out of range: {rel}:{line}")
        else:
            quote = artifact.get("quote")
            if quote:
                end = artifact.get("end_line") if isinstance(artifact.get("end_line"), int) else line
                window = norm_text(" ".join(content[max(0, line - 4): min(len(content), end + 3)]))
                parts = [norm_text(p) for p in re.split(r"\.\.\.|…", quote)]
                parts = [p for p in parts if len(p) >= 8]
                if parts and not all(p in window for p in parts):
                    whole = norm_text(" ".join(content))
                    if all(p in whole for p in parts):
                        found.append(f"quote is in {rel} but not near line {line}")
                    else:
                        found.append(f"quote not found in {rel}")
        for ev in finding.get("evidence") or []:
            ev_rel = ev.get("path") or ""
            ev_content = lines_of(ev_rel) if ev_rel else None
            ev_line = ev.get("line")
            if ev_content is None:
                found.append(f"evidence path missing: {ev_rel}")
            elif ev_line is not None and (not isinstance(ev_line, int) or ev_line < 1 or ev_line > len(ev_content)):
                found.append(f"evidence line out of range: {ev_rel}:{ev_line}")
        checked += 1
        if found:
            problems.extend({"finding": ident, "problem": p} for p in found)
        else:
            valid += 1
    # A claim counts as 'held' only when a verifier names the line that makes
    # it true. Entries without evidence, or with evidence that does not exist,
    # show that claims were waved through.
    held = [h for h in doc.get("held") or [] if isinstance(h, dict)]
    held_ok = 0
    for entry in held:
        evidence = entry.get("evidence") if isinstance(entry.get("evidence"), dict) else {}
        content = lines_of(evidence.get("path")) if evidence.get("path") else None
        line = evidence.get("line")
        if content is not None and isinstance(line, int) and 1 <= line <= len(content):
            held_ok += 1
    return {
        "checked": checked,
        "valid": valid,
        "rate": round(valid / checked, 3) if checked else None,
        "problems": problems,
        "held": {"entries": len(held), "with_valid_evidence": held_ok,
                 "rate": round(held_ok / len(held), 3) if held else None},
    }


# --------------------------------------------------------------------------
# Matching
# --------------------------------------------------------------------------

def item_text(item: Dict[str, Any]) -> str:
    """All the words of a finding or question, for keyword matching."""
    artifact = item.get("artifact") or {}
    parts = [
        item.get("title"), item.get("statement"), item.get("change"), item.get("alternative"),
        item.get("question"), item.get("why"), artifact.get("quote"),
    ]
    for ev in item.get("evidence") or []:
        parts.extend([ev.get("path"), ev.get("note")])
    return norm_text(" ".join(str(p) for p in parts if p))


def score_pair(item: Dict[str, Any], expected: Dict[str, Any], window: int = DEFAULT_WINDOW) -> Tuple[float, Dict[str, float]]:
    """Score how likely a finding (or question) reports an expected item."""
    artifact = item.get("artifact") or {}
    path = artifact.get("path")
    line = artifact.get("line")
    end_line = artifact.get("end_line") if isinstance(artifact.get("end_line"), int) else line

    anchor = 0.0
    for exp in as_list(expected.get("artifact")):
        if exp.get("path") != path:
            continue
        anchor = max(anchor, SAME_FILE_CREDIT)
        exp_start = exp.get("line")
        exp_end = exp.get("end_line", exp_start)
        if isinstance(line, int) and isinstance(exp_start, int):
            if line <= exp_end + window and (end_line or line) >= exp_start - window:
                anchor = 1.0

    # Evidence counts when both point at the same file OUTSIDE the artifacts.
    # An artifact cited as its own evidence says nothing: every finding about
    # spec.md would share it.
    artifact_paths = {a.get("path") for a in as_list(expected.get("artifact"))} | {path}
    item_paths = {ev.get("path") for ev in item.get("evidence") or [] if ev.get("path")} - artifact_paths
    exp_paths = {ev.get("path") for ev in as_list(expected.get("evidence")) if ev.get("path")} - artifact_paths
    evidence = 1.0 if item_paths & exp_paths else 0.0

    # A keyword must start at a word boundary: "export" matches "exported",
    # but "eta" does not match "beta".
    keywords = [norm_text(k) for k in expected.get("keywords") or [] if k]
    text = item_text(item)
    hits = sum(1 for k in keywords if re.search(r"(?<![a-z0-9])" + re.escape(k), text))
    keyword = (hits / len(keywords)) if keywords else 0.0

    score = W_ANCHOR * anchor + W_EVIDENCE * evidence + W_KEYWORDS * keyword
    parts = {"anchor": anchor, "evidence": evidence, "keywords": round(keyword, 3)}
    # 'must_mention' lists terms without which a finding cannot be about this
    # item. Two different problems often share a line and half the vocabulary.
    # Without one of the terms the pair is neither matched nor listed as
    # uncertain. The finding stays among the extras, which are printed with
    # their titles, so a human still sees it.
    required = [norm_text(k) for k in expected.get("must_mention") or [] if k]
    if required:
        parts["must_mention"] = 1.0 if any(re.search(r"(?<![a-z0-9])" + re.escape(k), text) for k in required) else 0.0
        if not parts["must_mention"]:
            score = min(score, UNCERTAIN_AT - 0.01)
    return round(score, 3), parts


def best_matches(items: List[Dict[str, Any]], targets: List[Dict[str, Any]], window: int,
                 overrides: Dict[str, Optional[str]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[str]]:
    """Assign each item to at most one target. Return (matches, uncertain, unmatched ids)."""
    matches: List[Dict[str, Any]] = []
    uncertain: List[Dict[str, Any]] = []
    unmatched: List[str] = []
    target_ids = {t["id"] for t in targets}
    for item in items:
        ident = str(item.get("id"))
        if ident in overrides:
            chosen = overrides[ident]
            if chosen is None:
                unmatched.append(ident)
            elif chosen in target_ids:
                matches.append({"expected": chosen, "finding": ident, "score": None, "via": "override"})
            else:
                # The override points at an id that is not in this target list.
                unmatched.append(ident)
            continue
        best: Optional[Tuple[float, Dict[str, float], str]] = None
        for target in targets:
            score, parts = score_pair(item, target, window)
            if best is None or score > best[0]:
                best = (score, parts, target["id"])
        # A pair is worth a second look only when the finding shares words or
        # an evidence file with the item. Sitting on a nearby line is not enough.
        has_content = bool(best) and (best[1]["keywords"] > 0 or best[1]["evidence"] > 0)
        if best and best[0] >= MATCH_AT:
            matches.append({"expected": best[2], "finding": ident, "score": best[0], "via": "heuristic", "parts": best[1]})
        elif best and best[0] >= UNCERTAIN_AT and has_content:
            uncertain.append({"expected": best[2], "finding": ident, "score": best[0], "parts": best[1]})
            unmatched.append(ident)
        else:
            unmatched.append(ident)
    return matches, uncertain, unmatched


def grade(case: Dict[str, Any], doc: Dict[str, Any], repo: Optional[Path] = None,
          overrides: Optional[Dict[str, Optional[str]]] = None, labels: Optional[Dict[str, str]] = None,
          window: int = DEFAULT_WINDOW) -> Dict[str, Any]:
    overrides = overrides or {}
    labels = labels or {}
    expected = case.get("expected") or []
    forbidden = case.get("forbidden") or []
    findings = [f for f in doc.get("findings") or [] if isinstance(f, dict)]
    questions = []
    for index, question in enumerate(doc.get("questions") or []):
        if isinstance(question, dict):
            item = dict(question)
            item.setdefault("id", f"Q{index + 1}")
            questions.append(item)

    f_matches, f_uncertain, f_unmatched = best_matches(findings, expected, window, overrides)
    q_matches, _q_uncertain, _ = best_matches(questions, expected, window, overrides)
    title_of = {str(f.get("id")): str(f.get("title") or "") for f in findings}
    title_of.update({str(q.get("id")): str(q.get("question") or "") for q in questions})
    for match in f_matches:
        match["kind"] = "finding"
    for match in q_matches:
        match["kind"] = "question"
    for match in f_matches + q_matches:
        match["title"] = title_of.get(match["finding"], "")[:90]

    found = {m["expected"] for m in f_matches}
    found_q = {m["expected"] for m in q_matches} - found
    must_ids = {e["id"] for e in expected if e.get("must")}

    by_pass: Dict[str, Dict[str, int]] = {}
    for exp in expected:
        slot = by_pass.setdefault(str(exp.get("pass")), {"expected": 0, "found": 0})
        slot["expected"] += 1
        if exp["id"] in found:
            slot["found"] += 1

    # A finding that matches a forbidden item reports a problem the case's
    # commit has already fixed.
    forbidden_hits: List[Dict[str, Any]] = []
    if forbidden:
        hits, _, _ = best_matches(findings, forbidden, window, overrides)
        forbidden_hits = [{"forbidden": h["expected"], "finding": h["finding"], "score": h["score"]} for h in hits]

    extras = [ident for ident in f_unmatched if not any(h["finding"] == ident for h in forbidden_hits)]
    invalid = sum(1 for ident in extras if labels.get(ident) == "invalid") + len(forbidden_hits)
    valid = len({m["finding"] for m in f_matches}) + sum(1 for ident in extras if labels.get(ident) == "valid")
    labelled = all(labels.get(ident) in ("valid", "invalid", "duplicate") for ident in extras)
    precision = round(valid / (valid + invalid), 3) if labelled and (valid + invalid) else None

    def ratio(num: int, den: int) -> Optional[float]:
        return round(num / den, 3) if den else None

    result: Dict[str, Any] = {
        "schema": "speckit-review/grade@1",
        "case": case.get("id"),
        "split": case.get("split"),
        "control": case.get("control"),
        "verdict": doc.get("verdict"),
        "degraded": doc.get("degraded") or [],
        "counts": {
            "findings": len(findings), "questions": len(questions),
            "held": len(doc.get("held") or []),
            "held_claims": len({str(h.get("claim_id")) for h in doc.get("held") or [] if isinstance(h, dict)}),
            "dropped": len(doc.get("dropped") or []),
        },
        "expected": {"all": len(expected), "must": len(must_ids)},
        "found": {"all": len(found), "must": len(found & must_ids), "as_question_only": len(found_q)},
        "recall": {
            "all": ratio(len(found), len(expected)),
            "must": ratio(len(found & must_ids), len(must_ids)),
            "with_questions": ratio(len(found | found_q), len(expected)),
        },
        "by_pass": by_pass,
        "matches": f_matches + [m for m in q_matches if m["expected"] in found_q],
        "missed": [e["id"] for e in expected if e["id"] not in found],
        "uncertain": f_uncertain,
        "extras": extras,
        "extras_detail": [
            {
                "id": f.get("id"), "severity": f.get("severity"), "pass": f.get("pass"), "title": f.get("title"),
                "artifact": f"{(f.get('artifact') or {}).get('path')}:{(f.get('artifact') or {}).get('line')}",
                "found_by": (f.get("provenance") or {}).get("found_by"),
            }
            for f in findings if f.get("id") in extras
        ],
        "labels": {ident: labels[ident] for ident in extras if ident in labels},
        "precision": precision,
        "forbidden_hits": forbidden_hits,
        "format_errors": validate_findings(doc),
    }
    if repo is not None:
        result["anchors"] = check_anchors(doc, repo)
    return result


def print_grade(result: Dict[str, Any]) -> None:
    recall = result["recall"]

    def pct(value: Optional[float]) -> str:
        return "n/a" if value is None else f"{value * 100:.0f}%"

    print(f"case {result['case']} ({result['split']}{', control' if result['control'] else ''})")
    counts = result["counts"]
    held = f"{counts['held_claims']} claims held"
    if counts["held"] != counts["held_claims"]:
        held += f" ({counts['held']} entries, so claims are listed more than once)"
    print(f"  verdict {result['verdict']} · {counts['findings']} findings · "
          f"{counts['questions']} questions · {counts['dropped']} dropped · {held}")
    print(f"  recall  must {result['found']['must']}/{result['expected']['must']} ({pct(recall['must'])}) · "
          f"all {result['found']['all']}/{result['expected']['all']} ({pct(recall['all'])}) · "
          f"with questions {pct(recall['with_questions'])}")
    if result["matches"]:
        print("  matches, confirm each by its title; correct a wrong one in matches.json:")
    for match in result["matches"]:
        score = "override" if match["score"] is None else f"{match['score']:.2f}"
        print(f"    {match['expected']} <- {match['finding']} ({match['kind']}, {score}): {match.get('title', '')}")
    if result["missed"]:
        print(f"  missed  {', '.join(result['missed'])}")
    if result["uncertain"]:
        pairs = ", ".join(f"{u['finding']}~{u['expected']} ({u['score']:.2f})" for u in result["uncertain"])
        print(f"  uncertain, needs a judge or a human: {pairs}")
    if result["extras"]:
        labels = result.get("labels") or {}
        shown = ", ".join(f"{ident} ({labels[ident]})" if ident in labels else ident for ident in result["extras"])
        hint = "" if all(ident in labels for ident in result["extras"]) else " (label the rest in labels.json)"
        print(f"  extras  {shown}{hint}")
        for extra in result.get("extras_detail") or []:
            by = f", by {'+'.join(extra['found_by'])}" if extra.get("found_by") else ""
            print(f"    {extra['id']} {extra['severity']}/{extra['pass']}{by}: {extra['title']}  [{extra['artifact']}]")
    if result["precision"] is not None:
        print(f"  precision {pct(result['precision'])}")
    if result["forbidden_hits"]:
        hits = ", ".join(f"{h['finding']}={h['forbidden']}" for h in result["forbidden_hits"])
        print(f"  reported as open although fixed: {hits}")
    anchors = result.get("anchors")
    if anchors:
        print(f"  anchors {anchors['valid']}/{anchors['checked']} valid ({pct(anchors['rate'])})")
        for problem in anchors["problems"]:
            print(f"    {problem['finding']}: {problem['problem']}")
        held_check = anchors.get("held") or {}
        if held_check.get("entries"):
            print(f"  held    {held_check['with_valid_evidence']}/{held_check['entries']} entries cite a line that exists "
                  f"({pct(held_check['rate'])})")
    if result["format_errors"]:
        print("  format errors:")
        for error in result["format_errors"]:
            print(f"    {error}")
    if result["degraded"]:
        print(f"  degraded: {', '.join(result['degraded'])}")
    reasons = result.get("degraded_reasons") or {}
    for name, reason in reasons.items():
        print(f"    {name}: {reason}")
    judge = result.get("judge")
    if judge and "error" in judge:
        print(f"  judge   {judge['error']}")
    elif judge and not judge["sent"]:
        warm = judge.get("warmup") or {}
        why = judge.get("off_reason") or reasons.get("judge")
        if not why and warm.get("sent"):
            why = f"{warm['failed']} of {warm['sent']} warm-up attempts failed"
        if judge.get("errors"):
            why = f"{why or 'failed'} ({'; '.join(judge['errors'])})"
        print(f"  judge   not used: {why or 'the run recorded no reason'}")
    elif judge:
        parts = ", ".join(f"{q} {v['failed']}/{v['sent']}" for q, v in sorted(judge["by_question"].items()))
        rate = "n/a" if judge["failure_rate"] is None else f"{judge['failure_rate'] * 100:.0f}%"
        extra = f", median {judge['median_ms']} ms per call" if judge.get("median_ms") is not None else ""
        if judge.get("per_state_ms") is not None:
            extra = f", about {judge['total_ms'] / 1000:.0f} s in total, {judge['per_state_ms']} ms per state"
        setup = f", concurrency {judge['concurrency']}" if judge.get("concurrency") is not None else ""
        print(f"  judge   {judge['failed']}/{judge['sent']} failed ({rate}; failed/sent per question: {parts}{extra}{setup})")
        skipped = judge.get("skipped")
        if isinstance(skipped, dict) and skipped:
            print("          settled by rule without the judge: " + ", ".join(f"{k} {v}" for k, v in sorted(skipped.items())))
    if result.get("leaks"):
        print(f"  CONTAMINATED, the run touched the answer key: {', '.join(result['leaks'])}")


# --------------------------------------------------------------------------
# Checkout
# --------------------------------------------------------------------------

def repo_slug(url: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", re.sub(r"^https?://|\.git$", "", url)).strip("-")


def prepare(case: Dict[str, Any], run_id: str, source: Optional[str] = None) -> Path:
    """Check out the case's head commit into a fresh worktree and return its path."""
    origin = source or case["repo"]
    mirror = CACHE / "repos" / (repo_slug(case["repo"]) + ".git")
    if not mirror.exists():
        mirror.parent.mkdir(parents=True, exist_ok=True)
        print(f"cloning {origin} (once) ...", file=sys.stderr)
        git(["clone", "--bare", "--quiet", origin, str(mirror)])
    head = case["head"]

    def has(commit: Optional[str]) -> bool:
        return bool(commit) and git(["cat-file", "-e", f"{commit}^{{commit}}"], cwd=mirror, check=False).returncode == 0

    if not has(head) or (case.get("base") and not has(case.get("base"))):
        git(["fetch", "--quiet", origin, "+refs/heads/*:refs/heads/*"], cwd=mirror, check=False)
        fetch_ref = case.get("fetch_ref")
        if fetch_ref and not has(head):
            git(["fetch", "--quiet", origin, f"+{fetch_ref}:refs/evals/{case['id']}"], cwd=mirror, check=False)
        if not has(head):
            git(["fetch", "--quiet", origin, head], cwd=mirror, check=False)
    if not has(head):
        raise EvalError(f"commit {head} is not available from {origin}. "
                        "Pass --source <path to a local clone that has it>.")

    work = CACHE / "work" / case["id"] / run_id
    if work.exists():
        git(["worktree", "remove", "--force", str(work)], cwd=mirror, check=False)
        shutil.rmtree(work, ignore_errors=True)
    work.parent.mkdir(parents=True, exist_ok=True)
    git(["worktree", "prune"], cwd=mirror, check=False)
    git(["worktree", "add", "--detach", "--quiet", str(work), head], cwd=mirror)
    if not (work / case["feature_dir"]).is_dir():
        raise EvalError(f"feature directory {case['feature_dir']} does not exist at {head}")
    return work


def release(case: Dict[str, Any], work: Path) -> None:
    mirror = CACHE / "repos" / (repo_slug(case["repo"]) + ".git")
    git(["worktree", "remove", "--force", str(work)], cwd=mirror, check=False)
    shutil.rmtree(work, ignore_errors=True)


# --------------------------------------------------------------------------
# Running the skill
# --------------------------------------------------------------------------

def leak_markers(case: Dict[str, Any]) -> List[str]:
    """Strings that only appear in a run if it reached the case's answer key."""
    markers = {"evals/cases/", f"cases/{case['id']}"}
    urls = [str((case.get("source") or {}).get("url") or "")]
    for item in (case.get("expected") or []) + (case.get("forbidden") or []):
        urls.append(str(item.get("source") or ""))
    for url in urls:
        pull = re.search(r"/pull/(\d+)", url)
        if pull:
            markers.update({f"pull/{pull.group(1)}", f"pulls/{pull.group(1)}", f"pr view {pull.group(1)}"})
        for ident in re.findall(r"(?:discussion_r|pullrequestreview-|issuecomment-)(\d+)", url):
            markers.add(ident)
    markers.update(str(m) for m in case.get("leak_markers") or [])
    return sorted(m for m in markers if m)


def scan_for_leaks(case: Dict[str, Any], files: Iterable[Path]) -> List[str]:
    markers = leak_markers(case)
    hits = set()
    for path in files:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        hits.update(m for m in markers if m in text)
    return sorted(hits)


def build_prompt(case: Dict[str, Any], out_dir: Path, skill_args: str) -> str:
    template = (ROOT / "prompts" / "run.md").read_text(encoding="utf-8")
    args = [case["feature_dir"]]
    if case.get("base"):
        args.append(f"base={case['base']}")
    if skill_args:
        args.append(skill_args)
    args.append(f"out={out_dir}")
    return template.replace("{{ARGS}}", " ".join(args)).strip()


def load_configs() -> Dict[str, Dict[str, Any]]:
    configs = dict(BUILTIN_CONFIGS)
    custom = ROOT / "configs.json"
    if custom.is_file():
        configs.update(read_json(custom))
    return configs


def blind_env() -> Dict[str, str]:
    """An environment in which the GitHub CLI is signed out."""
    env = dict(os.environ)
    for key in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"):
        env.pop(key, None)
    empty = CACHE / "gh-signed-out"
    empty.mkdir(parents=True, exist_ok=True)
    env["GH_CONFIG_DIR"] = str(empty)
    return env


def cmd_run(args: argparse.Namespace) -> int:
    case = load_case(args.case)
    errors, _ = validate_case(case)
    if errors:
        raise EvalError(f"case {case.get('id')} is not valid:\n  " + "\n  ".join(errors))
    configs = load_configs()
    if args.config not in configs:
        raise EvalError(f"unknown config '{args.config}'. Known: {', '.join(sorted(configs))}")
    config = configs[args.config]
    omp = os.environ.get("OMP_BIN", "omp")
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    status = 0

    for index in range(1, args.runs + 1):
        run_id = f"{stamp}-r{index}"
        result_dir = RESULTS / case["id"] / args.config / run_id
        out_dir = result_dir / "review"
        prompt = build_prompt(case, out_dir, config.get("skill_args", ""))
        command = [omp, "-p", "--mode", "json", "--no-session"]
        if args.max_cost is not None:
            command += ["--max-cost", str(args.max_cost)]
        command += list(config.get("omp_args") or []) + list(args.omp_arg or []) + [prompt]

        if args.dry_run:
            print(f"# run {run_id}: in a checkout of {case['repo']} at {case['head'][:8]}")
            print(" ".join(shlex.quote(part) for part in command))
            continue
        if shutil.which(omp) is None:
            raise EvalError(f"'{omp}' is not on PATH. Install oh-my-pi or set OMP_BIN.")

        work = prepare(case, run_id, args.source)
        out_dir.mkdir(parents=True, exist_ok=True)
        transcript = result_dir / "transcript.jsonl"
        stderr_log = result_dir / "stderr.log"
        print(f"run {run_id}: {case['id']} [{args.config}] in {work}", file=sys.stderr)
        started = dt.datetime.now()
        timed_out = False
        with open(transcript, "w", encoding="utf-8") as out, open(stderr_log, "w", encoding="utf-8") as err:
            try:
                proc = subprocess.run(command, cwd=work, stdout=out, stderr=err, env=blind_env(),
                                      timeout=args.timeout * 60)
                exit_code: Optional[int] = proc.returncode
            except subprocess.TimeoutExpired:
                exit_code, timed_out = None, True
        minutes = round((dt.datetime.now() - started).total_seconds() / 60, 1)

        meta = {
            "case": case["id"], "config": args.config, "run": run_id, "head": case["head"],
            "command": command[:-1] + ["<prompt>"], "exit_code": exit_code, "timed_out": timed_out,
            "minutes": minutes,
        }
        findings_path = out_dir / "findings.json"
        if findings_path.is_file():
            try:
                doc = read_json(findings_path)
                result = grade(case, doc, repo=work)
            except EvalError as error:
                result = {"case": case["id"], "error": str(error)}
        else:
            result = {"case": case["id"], "error": "the run wrote no findings.json"}
        leaks = scan_for_leaks(case, [transcript, *out_dir.glob("*.json"), *out_dir.glob("*.md")])
        result["leaks"] = leaks
        attach_run_files(result, out_dir)
        result["run"] = meta
        write_json(result_dir / "grade.json", result)
        if "error" in result:
            print(f"  FAILED: {result['error']} (exit code {exit_code}, see {stderr_log})")
            status = 1
        else:
            print_grade(result)
            print(f"  time    {minutes} minutes · files in {out_dir}")
        if not args.keep:
            release(case, work)
    return status


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------

def cmd_validate(args: argparse.Namespace) -> int:
    refs = args.case or sorted(str(p) for p in CASES.glob("*/case.json"))
    if not refs:
        print("no cases found")
    failed = False
    for ref in refs:
        case = load_case(ref)
        errors, warnings = validate_case(case)
        state = "FAIL" if errors else "ok"
        print(f"{state}  {case.get('id', ref)}  ({len(case.get('expected') or [])} expected, "
              f"{len(case.get('forbidden') or [])} forbidden)")
        for error in errors:
            print(f"    error: {error}")
        for warning in warnings:
            print(f"    warning: {warning}")
        failed = failed or bool(errors)
    if args.findings:
        errors = validate_findings(read_json(Path(args.findings)))
        print(f"{'FAIL' if errors else 'ok'}  {args.findings}")
        for error in errors:
            print(f"    error: {error}")
        failed = failed or bool(errors)
    return 1 if failed else 0


def cmd_prepare(args: argparse.Namespace) -> int:
    case = load_case(args.case)
    work = prepare(case, args.run_id, args.source)
    print(work)
    return 0


def cmd_grade(args: argparse.Namespace) -> int:
    case = load_case(args.case)
    findings_path = Path(args.findings)
    doc = read_json(findings_path)
    # matches.json and labels.json beside the review directory are picked up
    # without a flag, so a re-grade after adjudication needs no arguments.
    matches_path = Path(args.matches) if args.matches else findings_path.parent.parent / "matches.json"
    overrides = read_json(matches_path) if matches_path.is_file() else {}
    if args.matches and not matches_path.is_file():
        raise EvalError(f"file not found: {matches_path}")
    labels_path = Path(args.labels) if args.labels else findings_path.parent.parent / "labels.json"
    labels = read_json(labels_path) if labels_path.is_file() else {}
    result = grade(case, doc, repo=Path(args.repo) if args.repo else None,
                   overrides=overrides, labels=labels, window=args.window)
    attach_run_files(result, findings_path.parent)
    if args.out:
        write_json(Path(args.out), result)
    if args.json:
        json.dump(result, sys.stdout, indent=2)
        print()
    else:
        print_grade(result)
    return 0


def adjudication_input(case: Dict[str, Any], doc: Dict[str, Any], result: Dict[str, Any]) -> Dict[str, Any]:
    """The unmatched findings and the missed expected items, for the judge."""
    open_findings = set(result["extras"])
    missed = set(result["missed"])
    findings = []
    for finding in doc.get("findings") or []:
        if finding.get("id") in open_findings:
            artifact = finding.get("artifact") or {}
            # Short states: a local judge model slows down sharply on long input.
            findings.append({
                "id": finding.get("id"),
                "title": str(finding.get("title") or "")[:120],
                "statement": str(finding.get("statement") or "")[:400],
                "artifact": f"{artifact.get('path')}:{artifact.get('line')}",
                "evidence_paths": [ev.get("path") for ev in (finding.get("evidence") or [])[:3]],
            })
    expected = [{"id": e["id"], "summary": str(e["summary"])[:300]}
                for e in case.get("expected") or [] if e["id"] in missed]
    return {"findings": findings, "expected": expected}


def cmd_adjudicate(args: argparse.Namespace) -> int:
    case = load_case(args.case)
    findings_path = Path(args.findings)
    doc = read_json(findings_path)
    result = grade(case, doc)
    pairs = adjudication_input(case, doc, result)
    if not pairs["findings"] or not pairs["expected"]:
        print("nothing to adjudicate: no unmatched finding, or no missed expected item")
        return 0
    result_dir = findings_path.parent.parent
    pairs_path = (result_dir / "adjudicate.json").resolve()
    out_path = Path(args.out).resolve() if args.out else (result_dir / "matches.json").resolve()
    write_json(pairs_path, pairs)
    template = (ROOT / "prompts" / "match.md").read_text(encoding="utf-8")
    prompt = template.replace("{{PAIRS}}", str(pairs_path)).replace("{{OUT}}", str(out_path)).strip()
    prompt_path = pairs_path.with_name("adjudicate.prompt.md")
    prompt_path.write_text(prompt + "\n", encoding="utf-8")
    omp = os.environ.get("OMP_BIN", "omp")
    command = [omp, "-p", "--no-session"] + list(args.omp_arg or []) + [prompt]
    print(f"{len(pairs['findings'])} unmatched findings against {len(pairs['expected'])} missed items -> {pairs_path}")
    if not args.run:
        shown = " ".join(shlex.quote(part) for part in command[:-1])
        print(f"Run this, or pass --run:\n\n  {shown} \"$(cat {shlex.quote(str(prompt_path))})\"")
        print(f"\nThen grade again: python3 evals/eval.py grade {args.case} {findings_path}")
        return 0
    if shutil.which(omp) is None:
        raise EvalError(f"'{omp}' is not on PATH. Install oh-my-pi or set OMP_BIN.")
    proc = subprocess.run(command, cwd=result_dir)
    if proc.returncode != 0 or not out_path.is_file():
        raise EvalError(f"the judge run failed or wrote no {out_path}")
    print(f"wrote {out_path}. Spot-check it, then grade with --matches {out_path}")
    return 0


def dicts(value: Any) -> List[Dict[str, Any]]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def claims_at(claims: List[Dict[str, Any]], expected: Dict[str, Any], feature_dir: str, window: int) -> List[Dict[str, Any]]:
    """The extracted claims that sit on one of the expected item's artifact anchors."""
    hits = []
    for claim in claims:
        rel = str(claim.get("artifact") or "")
        full = rel if rel.startswith(feature_dir) else f"{feature_dir.rstrip('/')}/{rel}"
        line = claim.get("line")
        end = claim.get("end_line") if isinstance(claim.get("end_line"), int) else line
        if not isinstance(line, int):
            continue
        for anchor in as_list(expected.get("artifact")):
            start = anchor.get("line")
            stop = anchor.get("end_line", start)
            if anchor.get("path") == full and isinstance(start, int) and line <= stop + window and end >= start - window:
                hits.append(claim)
                break
    return hits


def assign_candidates(candidates: List[Dict[str, Any]], expected: List[Dict[str, Any]],
                      window: int) -> Dict[str, Tuple[str, float]]:
    """Give each candidate the one expected item it matches best.

    A candidate is about one problem. Without this, a candidate that merely
    sits on a neighbouring line would be counted for every item near it.
    """
    assigned: Dict[str, Tuple[str, float]] = {}
    for candidate in candidates:
        best: Optional[Tuple[Tuple[int, float], str, float]] = None
        for item in expected:
            score, parts = score_pair(candidate, item, window)
            # What a candidate says (shared evidence file, keywords) tells more
            # about its subject than where it is anchored. Two items can sit on
            # neighbouring lines; they rarely share evidence and vocabulary.
            content = W_EVIDENCE * parts["evidence"] + W_KEYWORDS * parts["keywords"]
            key = (1 if content >= 0.2 else 0, score)
            if best is None or key > best[0]:
                best = (key, item["id"], score)
        if best and best[2] >= UNCERTAIN_AT:
            assigned[str(candidate.get("id"))] = (best[1], best[2])
    return assigned


def trace(case: Dict[str, Any], review_dir: Path, window: int = DEFAULT_WINDOW) -> List[Dict[str, Any]]:
    """For each expected item, find the last stage of the run that still had it."""
    doc = read_lenient(review_dir / "findings.json")
    doc = doc if isinstance(doc, dict) else {}
    claims_doc = read_lenient(review_dir / "claims.json")
    merged_doc = read_lenient(review_dir / "candidates.json")
    claims = dicts(claims_doc.get("claims")) if isinstance(claims_doc, dict) else []
    merged = dicts(merged_doc.get("candidates")) if isinstance(merged_doc, dict) else []
    expected_items = case.get("expected") or []

    probe_candidates: List[Dict[str, Any]] = []
    held: Dict[str, set] = {}
    for name in ("a", "b"):
        probe = read_lenient(review_dir / f"probe-{name}.json")
        if not isinstance(probe, dict):
            continue
        for candidate in dicts(probe.get("candidates")):
            probe_candidates.append(dict(candidate, _probe=name))
        held[name] = {str(h.get("claim_id")) for h in dicts(probe.get("held"))}

    probe_best = assign_candidates(probe_candidates, expected_items, window)
    merged_best = assign_candidates(merged, expected_items, window)

    graded = grade(case, doc)
    reported = {m["expected"]: m for m in graded["matches"]}
    dropped = {str(d.get("candidate_id")): str(d.get("reason") or "") for d in dicts(doc.get("dropped"))}
    # Exact links, when the arbiter recorded which candidates each result came from.
    became: Dict[str, str] = {}
    for finding in dicts(doc.get("findings")):
        for ident in as_list((finding.get("provenance") or {}).get("candidate_ids")):
            became[str(ident)] = f"finding {finding.get('id')}"
    for index, question in enumerate(dicts(doc.get("questions")), start=1):
        for ident in as_list(question.get("candidate_ids")):
            became[str(ident)] = f"question {question.get('id') or 'Q' + str(index)}"

    rows = []
    for expected in expected_items:
        ident = expected["id"]
        row: Dict[str, Any] = {"id": ident, "must": expected.get("must"), "pass": expected.get("pass")}
        at = claims_at(claims, expected, case["feature_dir"], window)
        row["claims"] = [f"{c.get('id')}:{c.get('type')}" + (f"/{c['scope']}" if c.get("scope") else "") for c in at]
        claim_ids = {str(c.get("id")) for c in at}
        row["held_by"] = [name for name, ids in held.items() if claim_ids & ids]

        raised, possible = [], []
        for candidate in probe_candidates:
            best = probe_best.get(str(candidate.get("id")))
            if not best or best[0] != ident:
                continue
            entry = {"id": str(candidate.get("id")), "probe": candidate["_probe"], "score": best[1],
                     "title": str(candidate.get("title") or "")[:90]}
            (raised if best[1] >= MATCH_AT else possible).append(entry)
        raised_ids = {r["id"] for r in raised}
        in_merge = []
        for candidate in merged:
            cid = str(candidate.get("id"))
            ids = {cid} | {str(i) for i in as_list(candidate.get("merged_ids"))}
            best = merged_best.get(cid)
            if ids & raised_ids or (best and best[0] == ident and best[1] >= MATCH_AT):
                rebuttal = candidate.get("rebuttal") if isinstance(candidate.get("rebuttal"), dict) else {}
                in_merge.append({"id": cid, "ids": sorted(ids), "status": candidate.get("status"),
                                 "rebuttal": rebuttal.get("result")})
        row.update({"raised": raised, "possible": possible, "merged": in_merge})
        all_ids = raised_ids | {i for m in in_merge for i in m["ids"]}
        drop_reasons = {i: dropped[i] for i in all_ids if i in dropped}
        fates = sorted({became[i] for i in all_ids if i in became})

        def names(entries: List[Dict[str, Any]]) -> str:
            return ", ".join(f"{e['id']} by {e['probe']} ({e['score']:.2f})" for e in entries)

        if ident in reported:
            match = reported[ident]
            row["stage"] = "reported" if match["kind"] == "finding" else "question"
            row["detail"] = f"{match['finding']} ({match['kind']})"
        elif drop_reasons:
            row["stage"] = "dropped by the arbiter"
            row["detail"] = "; ".join(f"{i}: {reason}" for i, reason in sorted(drop_reasons.items()))
        elif fates:
            row["stage"] = "reported in another form"
            row["detail"] = f"{names(raised) or 'merged candidate'} became {', '.join(fates)}, which the grader did not match to {ident}"
        elif in_merge:
            row["stage"] = "lost after merging"
            row["detail"] = ", ".join(f"{m['id']} {m['status']}" + (f", rebuttal {m['rebuttal']}" if m["rebuttal"] else "")
                                      for m in in_merge) + "; not linked to a finding or question, not in dropped"
        elif raised:
            row["stage"] = "lost in merging"
            row["detail"] = names(raised)
        elif possible:
            def fate(cid: str) -> str:
                if cid in dropped:
                    return f" -> dropped: {dropped[cid][:110]}"
                if cid in became:
                    return f" -> {became[cid]}"
                return ""
            row["stage"] = "possibly raised, check by hand"
            row["detail"] = "; ".join(f"{e['id']} by {e['probe']} ({e['score']:.2f}): {e['title']}{fate(e['id'])}"
                                      for e in possible)
        elif row["held_by"]:
            row["stage"] = "never raised; claims on these lines marked true"
            row["detail"] = f"{', '.join(sorted(claim_ids)[:6])} held by {' and '.join(row['held_by'])}"
        elif at:
            row["stage"] = "extracted, never raised"
            row["detail"] = "claims " + ", ".join(row["claims"][:6])
        elif claims:
            row["stage"] = "not extracted"
            row["detail"] = "no claim on the item's artifact lines"
        else:
            row["stage"] = "unknown"
            row["detail"] = "no claims.json in the run directory"
        rows.append(row)
    return rows


def item_detail(case: Dict[str, Any], review_dir: Path, ident: str, window: int = DEFAULT_WINDOW) -> List[str]:
    """Everything a run recorded about one expected item, stage by stage."""
    expected = next((e for e in case.get("expected") or [] if e["id"] == ident), None)
    if expected is None:
        raise EvalError(f"case {case.get('id')} has no expected item '{ident}'")
    keywords = [norm_text(k) for k in expected.get("keywords") or [] if k]

    def mentions(value: Any) -> bool:
        text = norm_text(json.dumps(value, ensure_ascii=False))
        return any(re.search(r"(?<![a-z0-9])" + re.escape(k), text) for k in keywords)

    def short(value: Any, limit: int = 420) -> str:
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        text = re.sub(r"\s+", " ", text)
        return text if len(text) <= limit else text[:limit] + " ..."

    def relevant(item: Dict[str, Any]) -> Optional[float]:
        score, parts = score_pair(item, expected, window)
        if score >= UNCERTAIN_AT or parts["keywords"] >= 0.5 or parts["evidence"]:
            return score
        return None

    out = [f"{ident} ({'must' if expected.get('must') else 'optional'}, {expected.get('pass')}): {short(expected['summary'], 300)}",
           "anchors: " + ", ".join(f"{a['path'].split('/')[-1]}:{a['line']}" for a in as_list(expected.get("artifact")))]

    claims_doc = read_lenient(review_dir / "claims.json")
    claims = dicts(claims_doc.get("claims")) if isinstance(claims_doc, dict) else []
    out.append("\n-- claims on the anchors")
    for claim in claims_at(claims, expected, case["feature_dir"], window)[:12]:
        out.append(f"  {claim.get('id')} {claim.get('type')}"
                   + (f"/{claim['scope']}" if claim.get("scope") else "")
                   + f" p{claim.get('priority', '?')} {claim.get('artifact')}:{claim.get('line')}: {short(claim.get('quote') or '', 140)}")

    for name in ("a", "b"):
        probe = read_lenient(review_dir / f"probe-{name}.json")
        if not isinstance(probe, dict):
            continue
        out.append(f"\n-- probe {name}")
        for kind in ("candidates", "questions"):
            for item in dicts(probe.get(kind)):
                score = relevant(item)
                if score is None:
                    continue
                artifact = item.get("artifact") or {}
                out.append(f"  {kind[:-1]} {item.get('id', '')} ({score:.2f}) {artifact.get('path', '').split('/')[-1]}:{artifact.get('line')}"
                           f" [{item.get('pass', '')}] {short(item.get('title') or item.get('question') or '', 160)}")
                out.append(f"    {short(item.get('statement') or item.get('why') or '')}")
                for ev in dicts(item.get("evidence"))[:4]:
                    out.append(f"    evidence {ev.get('path')}:{ev.get('line')} {short(ev.get('note') or '', 140)}")
        sheets = probe.get("worksheets") if isinstance(probe.get("worksheets"), dict) else {}
        for key in ("consumers", "inputs", "checks", "open_decisions"):
            for entry in dicts(sheets.get(key)):
                if mentions(entry):
                    out.append(f"  worksheet {key}: {short(entry)}")

    merged_doc = read_lenient(review_dir / "candidates.json")
    out.append("\n-- after merging")
    for item in dicts(merged_doc.get("candidates")) if isinstance(merged_doc, dict) else []:
        if relevant(item) is None:
            continue
        out.append(f"  {item.get('id')} found by {item.get('found_by')} merged {item.get('merged_ids')} status {item.get('status')}")
        if isinstance(item.get("rebuttal"), dict):
            out.append(f"    rebuttal {item['rebuttal'].get('result')}: {short(item['rebuttal'].get('statement') or '', 300)}")
        if item.get("judge") is not None:
            out.append(f"    judge {short(item.get('judge'), 200)}")

    doc = read_lenient(review_dir / "findings.json")
    doc = doc if isinstance(doc, dict) else {}
    out.append("\n-- in the report")
    for kind in ("findings", "questions"):
        for index, item in enumerate(dicts(doc.get(kind)), start=1):
            if relevant(item) is None:
                continue
            label = item.get("id") or f"Q{index}"
            head = f"{item.get('severity')}/{item.get('bucket')}" if kind == "findings" else "question"
            links = (item.get("provenance") or {}).get("candidate_ids") if kind == "findings" else item.get("candidate_ids")
            out.append(f"  {label} {head} from {links}: {short(item.get('title') or item.get('question') or '', 200)}")
            out.append(f"    {short(item.get('statement') or item.get('why') or '')}")
            if kind == "findings":
                out.append(f"    provenance {short(item.get('provenance') or {}, 240)}")
    for entry in dicts(doc.get("dropped")):
        if mentions(entry):
            out.append(f"  dropped {entry.get('candidate_id')}: {short(entry.get('reason') or '', 300)}")
    return out


def cmd_trace(args: argparse.Namespace) -> int:
    case = load_case(args.case)
    review_dir = Path(args.run_dir)
    if not (review_dir / "findings.json").is_file() and (review_dir / "review" / "findings.json").is_file():
        review_dir = review_dir / "review"
    if not review_dir.is_dir():
        raise EvalError(f"not a directory: {review_dir}")
    present = [n for n in ("claims.json", "probe-a.json", "probe-b.json", "candidates.json", "judge.json",
                           "findings.json", "run.json") if (review_dir / n).is_file()]
    if args.item:
        for ident in args.item:
            print("\n".join(item_detail(case, review_dir, ident, args.window)))
            print()
        return 0
    rows = trace(case, review_dir, args.window)
    if args.json:
        json.dump(rows, sys.stdout, indent=2)
        print()
        return 0
    print(f"run files: {', '.join(present) or 'none'}")
    claims_doc = read_lenient(review_dir / "claims.json")
    if isinstance(claims_doc, dict):
        by_type: Dict[str, int] = {}
        for claim in dicts(claims_doc.get("claims")):
            by_type[str(claim.get("type"))] = by_type.get(str(claim.get("type")), 0) + 1
        total = sum(by_type.values())
        print(f"claims: {total} (" + ", ".join(f"{k} {v}" for k, v in sorted(by_type.items())) + ")")
        if total > 300:
            print(f"  warning: {total} claims is more than verifiers can check with care (the playbook's ceiling is 300)")
    for name in ("a", "b"):
        probe = read_lenient(review_dir / f"probe-{name}.json")
        if isinstance(probe, dict):
            print(f"probe {name}: {len(dicts(probe.get('candidates')))} candidates, "
                  f"{len(dicts(probe.get('questions')))} questions, {len(dicts(probe.get('held')))} held, "
                  f"{len(dicts(probe.get('not_checked')))} not checked")
            sheets = probe.get("worksheets") if isinstance(probe.get("worksheets"), dict) else None
            if sheets is None:
                print("  worksheets: none (the procedure passes left no record)")
            else:
                sizes = {key: len(dicts(sheets.get(key))) for key in ("consumers", "inputs", "checks", "open_decisions")}
                conflicts = sum(1 for row in dicts(sheets.get("inputs")) if row.get("conflict"))
                breaks = sum(1 for sheet in dicts(sheets.get("consumers"))
                             for consumer in dicts(sheet.get("consumers")) if consumer.get("effect") == "breaks")
                print("  worksheets: " + ", ".join(f"{k} {v}" for k, v in sizes.items())
                      + f" ({breaks} consumers break, {conflicts} inputs conflict)")
    print()
    for row in rows:
        flag = "must" if row["must"] else "    "
        print(f"{row['id']:<4} {flag} {str(row['pass']):<13} {row['stage']}: {row['detail']}")
    stages: Dict[str, int] = {}
    for row in rows:
        if row["stage"] not in ("reported",):
            stages[row["stage"]] = stages.get(row["stage"], 0) + 1
    if stages:
        print("\nwhere items were lost: " + ", ".join(f"{k} {v}" for k, v in sorted(stages.items(), key=lambda kv: -kv[1])))
    return 0


def judge_calibration(review_dir: Path) -> List[str]:
    """Set the judge's answers beside what the rest of the run decided.

    The arbiter re-checks candidates in the repository, so its decision is the
    better signal. Where the judge disagrees with it, the judge was wrong or
    its state did not show enough.
    """
    log = read_lenient(review_dir / "judge.json")
    entries = dicts(log.get("entries")) if isinstance(log, dict) else []
    if not entries:
        return ["no judge entries in this run"]
    claims_doc = read_lenient(review_dir / "claims.json")
    claims = {str(c.get("id")): c for c in (dicts(claims_doc.get("claims")) if isinstance(claims_doc, dict) else [])}
    merged_doc = read_lenient(review_dir / "candidates.json")
    merged = dicts(merged_doc.get("candidates")) if isinstance(merged_doc, dict) else []
    doc = read_lenient(review_dir / "findings.json")
    doc = doc if isinstance(doc, dict) else {}

    titles: Dict[str, str] = {}
    uses: Dict[str, List[str]] = {}
    for name in ("a", "b"):
        probe = read_lenient(review_dir / f"probe-{name}.json")
        for candidate in dicts(probe.get("candidates")) if isinstance(probe, dict) else []:
            cid = str(candidate.get("id"))
            titles[cid] = str(candidate.get("title") or "")
            for claim_id in as_list(candidate.get("claim_ids")):
                uses.setdefault(str(claim_id), []).append(cid)

    # Every id of a merged group shares the group's fate.
    group: Dict[str, set] = {}
    for candidate in merged:
        ids = {str(candidate.get("id"))} | {str(i) for i in as_list(candidate.get("merged_ids"))}
        for cid in ids:
            group[cid] = ids
    fate: Dict[str, str] = {}
    for finding in dicts(doc.get("findings")):
        for cid in as_list((finding.get("provenance") or {}).get("candidate_ids")):
            fate[str(cid)] = f"finding {finding.get('id')} ({finding.get('severity')})"
    for index, question in enumerate(dicts(doc.get("questions")), start=1):
        for cid in as_list(question.get("candidate_ids")):
            fate.setdefault(str(cid), f"question {question.get('id') or 'Q' + str(index)}")
    for entry in dicts(doc.get("dropped")):
        fate.setdefault(str(entry.get("candidate_id")), "dropped")

    def fate_of(cid: str) -> str:
        for member in sorted(group.get(cid, {cid})):
            if member in fate:
                return fate[member]
        return "no record"

    def kind(text: str) -> str:
        return text.split(" ")[0]

    out: List[str] = []
    j1 = [e for e in entries if e.get("question") == "J1" and e.get("ok") is not False]
    if j1:
        yes = sum(1 for e in j1 if ((e.get("answer") or {}).get("bool") or 0) >= 0.35)
        out.append(f"J1  is the change cross-cutting?  {len(j1)} asked, {yes} at or above 0.35")
        if yes == len(j1) and len(j1) >= 5:
            out.append("    every answer is above the threshold: the judge separates nothing here. Label these by hand.")
        for entry in sorted(j1, key=lambda e: -((e.get("answer") or {}).get("bool") or 0)):
            cid = str(as_list(entry.get("ids"))[0]) if entry.get("ids") else "?"
            claim = claims.get(cid, {})
            used = ", ".join(uses.get(cid, [])) or "no candidate"
            out.append(f"    {(entry.get('answer') or {}).get('bool', 0):.2f} {cid} [{used}] "
                       f"{str(claim.get('subject') or '')[:60]}: {re.sub(r'\s+', ' ', str(claim.get('quote') or ''))[:110]}")

    j2 = [e for e in entries if e.get("question") == "J2" and e.get("ok") is not False]
    if j2:
        out.append(f"\nJ2  same problem?  {len(j2)} pairs asked")
        table: Dict[str, Dict[str, int]] = {}
        rows = []
        for entry in j2:
            ids = [str(i) for i in as_list(entry.get("ids"))][:2]
            if len(ids) < 2:
                continue
            prob = (entry.get("answer") or {}).get("bool") or 0.0
            fates = [fate_of(i) for i in ids]
            same_group = ids[1] in group.get(ids[0], set())
            if same_group or (fates[0] == fates[1] and kind(fates[0]) in ("finding", "question")):
                truth = "same"
            elif "no record" in fates:
                truth = "unknown"
            else:
                truth = "different"
            band = "merge (>=0.80)" if prob >= 0.80 else "separate (<=0.30)" if prob <= 0.30 else "uncertain"
            table.setdefault(band, {}).setdefault(truth, 0)
            table[band][truth] += 1
            rows.append((prob, ids, truth, fates))
        for band in ("merge (>=0.80)", "uncertain", "separate (<=0.30)"):
            if band in table:
                out.append(f"    judge says {band:<18} run ended with: " + ", ".join(f"{k} {v}" for k, v in sorted(table[band].items())))
        for prob, ids, truth, fates in sorted(rows, key=lambda r: -r[0])[:6]:
            out.append(f"    {prob:.2f} {ids[0]}+{ids[1]} -> {truth} ({fates[0]} / {fates[1]})")

    j3 = [e for e in entries if e.get("question") == "J3" and e.get("ok") is not False]
    if j3:
        out.append(f"\nJ3  does the evidence support the candidate?  {len(j3)} asked")
        table = {}
        rows3 = []
        for entry in j3:
            cid = str(as_list(entry.get("ids"))[0]) if entry.get("ids") else "?"
            answer = entry.get("answer") or {}
            probs = answer.get("probabilities") or {}
            result = fate_of(cid)
            table.setdefault(str(answer.get("choice")), {}).setdefault(kind(result), 0)
            table[str(answer.get("choice"))][kind(result)] += 1
            rows3.append((probs.get("supports") or 0.0, cid, str(answer.get("choice")), probs.get("unrelated") or 0.0, result))
        for choice in ("supports", "partial", "unrelated"):
            if choice in table:
                out.append(f"    judge says {choice:<10} arbiter made it: " + ", ".join(f"{k} {v}" for k, v in sorted(table[choice].items())))
        kept_unrelated = [r for r in rows3 if r[2] == "unrelated" and r[4].startswith("finding")]
        if kept_unrelated:
            out.append(f"    {len(kept_unrelated)} candidates the judge called unrelated became findings after the arbiter's check:")
        for supports, cid, choice, unrelated, result in sorted(rows3, key=lambda r: -r[0]):
            out.append(f"    supports {supports:.2f} unrelated {unrelated:.2f} {choice:<9} {cid:<4} -> {result:<22} {titles.get(cid, '')[:70]}")
    return out


def cmd_calibrate(args: argparse.Namespace) -> int:
    review_dir = Path(args.run_dir)
    if not (review_dir / "judge.json").is_file() and (review_dir / "review" / "judge.json").is_file():
        review_dir = review_dir / "review"
    if not (review_dir / "judge.json").is_file():
        raise EvalError(f"no judge.json in {review_dir}")
    print("\n".join(judge_calibration(review_dir)))
    return 0


def cmd_summary(args: argparse.Namespace) -> int:
    rows: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for path in sorted(RESULTS.glob("*/*/*/grade.json")):
        result = read_json(path)
        case_id, config = path.parts[-4], path.parts[-3]
        if args.case and case_id != args.case:
            continue
        rows.setdefault((case_id, config), []).append(result)
    if not rows:
        print("no results yet. Run: python3 evals/eval.py run <case>")
        return 0

    def spread(values: List[float]) -> str:
        if not values:
            return "n/a"
        mean = statistics.mean(values)
        return f"{mean * 100:.0f}% ({min(values) * 100:.0f}-{max(values) * 100:.0f})"

    header = (f"{'case':<28} {'config':<12} {'runs':>4} {'failed':>6} {'must recall':>16} {'all recall':>16} "
              f"{'extras':>7} {'anchors':>14} {'judge fail':>14} {'leaks':>5}")
    print(header)
    print("-" * len(header))
    for (case_id, config), results in sorted(rows.items()):
        good = [r for r in results if "error" not in r]
        must = [r["recall"]["must"] for r in good if r["recall"]["must"] is not None]
        every = [r["recall"]["all"] for r in good if r["recall"]["all"] is not None]
        extras = [len(r["extras"]) for r in good]
        anchors = [r["anchors"]["rate"] for r in good if r.get("anchors") and r["anchors"]["rate"] is not None]
        leaks = sum(1 for r in results if r.get("leaks"))
        extras_text = f"{statistics.mean(extras):.1f}" if extras else "n/a"
        judge = [r["judge"]["failure_rate"] for r in results
                 if r.get("judge") and r["judge"].get("failure_rate") is not None]
        print(f"{case_id:<28} {config:<12} {len(results):>4} {len(results) - len(good):>6} "
              f"{spread(must):>16} {spread(every):>16} {extras_text:>7} {spread(anchors):>14} "
              f"{spread(judge):>14} {leaks:>5}")
    return 0


def parse_gh_pages(text: str) -> List[Dict[str, Any]]:
    """Parse `gh api --paginate` output: one JSON array per page, back to back."""
    decoder = json.JSONDecoder()
    items: List[Dict[str, Any]] = []
    position = 0
    while position < len(text):
        while position < len(text) and text[position].isspace():
            position += 1
        if position >= len(text):
            break
        value, position = decoder.raw_decode(text, position)
        for entry in value if isinstance(value, list) else [value]:
            if isinstance(entry, list):
                items.extend(entry)
            else:
                items.append(entry)
    return items


def evidence_from_text(body: str) -> List[Dict[str, Any]]:
    """Pull file references out of a review comment."""
    found: List[Dict[str, Any]] = []
    seen = set()
    patterns = [
        r"/blob/[0-9a-f]{7,40}/([^\s#)\]]+)#L(\d+)",
        r"`([\w./-]+\.[A-Za-z0-9]+):(\d+)`",
        r"\b([\w.-]+(?:/[\w.-]+)+\.[A-Za-z0-9]+):(\d+)\b",
    ]
    for pattern in patterns:
        for path, line in re.findall(pattern, body or ""):
            key = (path, int(line))
            if key not in seen:
                seen.add(key)
                found.append({"path": path, "line": int(line)})
    return found


def draft_cases(comments: List[Dict[str, Any]], repo: str, pull: int, prefix: str) -> List[Dict[str, Any]]:
    """Group top-level human review comments by the commit they were made on."""
    replies: Dict[int, List[Dict[str, Any]]] = {}
    for comment in comments:
        parent = comment.get("in_reply_to_id")
        if parent:
            replies.setdefault(parent, []).append(comment)

    groups: Dict[str, List[Dict[str, Any]]] = {}
    for comment in comments:
        user = comment.get("user") or {}
        if comment.get("in_reply_to_id") or user.get("type") == "Bot":
            continue
        if not str(comment.get("path") or "").startswith(prefix):
            continue
        commit = comment.get("original_commit_id") or comment.get("commit_id")
        groups.setdefault(str(commit), []).append(comment)

    cases = []
    for commit, group in groups.items():
        group.sort(key=lambda c: (c.get("path") or "", c.get("original_line") or c.get("line") or 0))
        feature_dirs = sorted({"/".join(str(c["path"]).split("/")[:2]) for c in group})
        expected = []
        for index, comment in enumerate(group, start=1):
            line = comment.get("original_line") or comment.get("line")
            start = comment.get("original_start_line") or comment.get("start_line")
            anchor: Dict[str, Any] = {"path": comment["path"], "line": start or line}
            if start and line and start != line:
                anchor["end_line"] = line
            body = str(comment.get("body") or "").strip()
            thread = [
                {"author": (r.get("user") or {}).get("login"), "body": str(r.get("body") or "").strip()[:400]}
                for r in replies.get(comment.get("id"), [])
            ]
            expected.append({
                "id": f"G{index}",
                "must": None,
                "pass": None,
                "verified": False,
                "summary": body[:800],
                "artifact": [anchor],
                "evidence": evidence_from_text(body),
                "keywords": [],
                "source": comment.get("html_url"),
                "thread": thread,
            })
        cases.append({
            "schema": "speckit-review/case@1",
            "draft": True,
            "id": f"{repo.split('/')[-1]}-{pull}-{commit[:8]}",
            "title": "TODO",
            "repo": f"https://github.com/{repo}",
            "head": commit,
            "base": None,
            "fetch_ref": f"refs/pull/{pull}/head",
            "feature_dir": feature_dirs[0] if len(feature_dirs) == 1 else "TODO: one of " + ", ".join(feature_dirs),
            "split": "dev",
            "control": False,
            "source": {"kind": "pr-review", "url": f"https://github.com/{repo}/pull/{pull}", "status": "raised"},
            "expected": expected,
        })
    return cases


def cmd_mine(args: argparse.Namespace) -> int:
    if args.from_file:
        text = Path(args.from_file).read_text(encoding="utf-8")
    else:
        if shutil.which("gh") is None:
            raise EvalError("the GitHub CLI 'gh' is not on PATH. Install it, or pass --from-file.")
        proc = subprocess.run(["gh", "api", "--paginate", f"repos/{args.repo}/pulls/{args.pull}/comments?per_page=100"],
                              capture_output=True, text=True)
        if proc.returncode != 0:
            raise EvalError(f"gh api failed:\n{proc.stderr.strip()}")
        text = proc.stdout
    cases = draft_cases(parse_gh_pages(text), args.repo, args.pull, args.path_prefix)
    if not cases:
        print(f"no human review comments on files under '{args.path_prefix}' in {args.repo}#{args.pull}")
        return 0
    for case in cases:
        target = Path(args.out or CASES) / case["id"] / "case.json"
        if target.exists() and not args.force:
            print(f"kept   {target} (exists; pass --force to replace)")
            continue
        write_json(target, case)
        print(f"wrote  {target}  ({len(case['expected'])} comments on {case['head'][:8]})")
    print("\nThese are drafts. For each one: merge comments about the same problem, verify each against\n"
          "the repository at 'head', set 'pass', 'must', 'keywords' and 'base', then remove 'draft' and\n"
          "'verified: false'. See evals/README.md, \"Adding a case\".")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="eval.py", description="Eval harness for the speckit-review skill.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("validate", help="check case files and optionally a findings.json")
    p.add_argument("case", nargs="*", help="case id or path (default: all cases)")
    p.add_argument("--findings", help="also check this findings.json")
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("prepare", help="check out a case at its head commit and print the path")
    p.add_argument("case")
    p.add_argument("--source", help="clone from this path or URL instead of the case's repo URL")
    p.add_argument("--run-id", default="manual")
    p.set_defaults(func=cmd_prepare)

    p = sub.add_parser("run", help="run the skill on a case with omp and grade the result")
    p.add_argument("case")
    p.add_argument("--config", default="dual", help="a name from the built-in configs or evals/configs.json")
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--max-cost", type=float, help="passed to omp as --max-cost")
    p.add_argument("--timeout", type=int, default=90, help="minutes per run (default 90)")
    p.add_argument("--omp-arg", action="append", help="extra argument for omp; repeat for several")
    p.add_argument("--source", help="clone from this path or URL instead of the case's repo URL")
    p.add_argument("--keep", action="store_true", help="keep the checkout after the run")
    p.add_argument("--dry-run", action="store_true", help="print the omp command and stop")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("grade", help="grade a findings.json against a case")
    p.add_argument("case")
    p.add_argument("findings")
    p.add_argument("--repo", help="checkout of the case's head commit; enables the anchor check")
    p.add_argument("--matches", help="JSON object {finding id: expected id or null} that overrides the matcher")
    p.add_argument("--labels", help="JSON object {finding id: valid|invalid|duplicate} for unmatched findings")
    p.add_argument("--window", type=int, default=DEFAULT_WINDOW, help="line tolerance for artifact anchors")
    p.add_argument("--out", help="write the grade to this file")
    p.add_argument("--json", action="store_true", help="print the grade as JSON")
    p.set_defaults(func=cmd_grade)

    p = sub.add_parser("adjudicate", help="ask omp's judge role to match what the matcher left open")
    p.add_argument("case")
    p.add_argument("findings")
    p.add_argument("--out", help="where the judge writes its matches (default: matches.json beside the review directory)")
    p.add_argument("--omp-arg", action="append", help="extra argument for omp; repeat for several")
    p.add_argument("--run", action="store_true", help="run omp now instead of printing the command")
    p.set_defaults(func=cmd_adjudicate)

    p = sub.add_parser("trace", help="show at which stage of a run each expected item was lost")
    p.add_argument("case")
    p.add_argument("run_dir", help="a run directory under evals/results/, or its review directory")
    p.add_argument("--window", type=int, default=DEFAULT_WINDOW)
    p.add_argument("--json", action="store_true")
    p.add_argument("--item", action="append",
                   help="print everything the run recorded about this expected item, e.g. --item G1; repeatable")
    p.set_defaults(func=cmd_trace)

    p = sub.add_parser("calibrate", help="compare a run's judge answers with what the arbiter decided")
    p.add_argument("run_dir", help="a run directory under evals/results/, or its review directory")
    p.set_defaults(func=cmd_calibrate)

    p = sub.add_parser("summary", help="aggregate all grades under evals/results/")
    p.add_argument("--case")
    p.set_defaults(func=cmd_summary)

    p = sub.add_parser("mine", help="draft a case from a pull request's review comments")
    p.add_argument("repo", help="owner/name")
    p.add_argument("pull", type=int)
    p.add_argument("--path-prefix", default="specs/", help="only comments on files under this path")
    p.add_argument("--from-file", help="read saved `gh api` output instead of calling gh")
    p.add_argument("--out", help="directory for the draft cases (default: evals/cases)")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_mine)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except EvalError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
