from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo


VALUATION_KINDS = frozenset({"1a", "1b", "2a", "2b"})
EVIDENCE_STATES = frozenset({"noise", "observation", "credible_evidence", "financially_confirmed", "disconfirmed", "expired"})
SNAPSHOT_STATUSES = frozenset({"ready", "failed", "data_insufficient"})


def validate_probabilities(value: dict) -> dict:
    labels = {"bear", "base", "bull"}
    errors = []
    before, delta, after = (value.get(key) for key in ("before", "delta", "after"))
    if any(not isinstance(node, dict) or set(node) != labels for node in (before, delta, after)):
        errors.append("probability labels must be bear/base/bull")
    else:
        for label in labels:
            if not all(isinstance(node[label], (int, float)) for node in (before, delta, after)):
                errors.append(f"{label} probability values must be numeric")
                continue
            if not 0 <= after[label] <= 1:
                errors.append(f"{label} probability must be between zero and one")
            if abs((before[label] + delta[label]) - after[label]) > 0.0001:
                errors.append(f"{label} ancestry mismatch")
        if all(isinstance(after[label], (int, float)) for label in labels) and abs(sum(after.values()) - 1.0) > 0.0001:
            errors.append("after probabilities must sum to one")
    return {"status": "ready" if not errors else "invalid", "errors": errors}


def validate_initial_probabilities(value: dict) -> dict:
    labels = {"bear", "base", "bull"}
    errors = []
    if not isinstance(value, dict) or set(value) != labels:
        errors.append("initial probability labels must be bear/base/bull")
    else:
        for label in labels:
            probability = value[label]
            if not isinstance(probability, (int, float)) or not 0 <= probability <= 1:
                errors.append(f"{label} initial probability must be between zero and one")
            elif abs(probability * 20 - round(probability * 20)) > 0.0001:
                errors.append(f"{label} initial probability must use 0.05 increments")
        if not errors and abs(sum(value.values()) - 1.0) > 0.0001:
            errors.append("initial probabilities must sum to one")
    return {"status": "ready" if not errors else "invalid", "errors": errors}


def weekly_due_key(value: datetime) -> str | None:
    eastern = value.astimezone(ZoneInfo("America/New_York"))
    if eastern.weekday() != 0 or (eastern.hour, eastern.minute) < (16, 30):
        return None
    year, week, _ = eastern.isocalendar()
    return f"{year}-W{week:02d}"


def validate_snapshot(value: dict) -> dict:
    errors = []
    kind = value.get("kind")
    if kind not in VALUATION_KINDS:
        errors.append("snapshot kind is invalid")
    if value.get("status") not in SNAPSHOT_STATUSES:
        errors.append("snapshot status is invalid")
    if not str(value.get("ticker") or "").strip():
        errors.append("snapshot ticker is required")
    if not isinstance(value.get("cycle_id"), int):
        errors.append("snapshot cycle_id is required")
    if not str(value.get("information_cutoff") or ""):
        errors.append("snapshot information_cutoff is required")
    parents = value.get("parent_snapshot_ids")
    if not isinstance(parents, list) or any(not isinstance(item, int) for item in parents):
        errors.append("snapshot parent ids are invalid")
    return {"status": "ready" if not errors else "invalid", "errors": errors}


def validate_evidence_state(value: str) -> bool:
    return value in EVIDENCE_STATES
