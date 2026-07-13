from __future__ import annotations

import copy


ALLOWED_INPUTS = {"free_cash_flow", "net_income", "revenue", "operating_cash_flow", "capex", "equity", "shares", "eps"}


def apply_event_overlays(inputs: dict, events: list[dict], target_kind: str) -> dict:
    effective = copy.deepcopy(inputs)
    applied = []
    rejected = []
    seen = set()
    for event in events:
        access_state = event.get("evidence_access_state")
        eligible = event.get("state") in {"credible_evidence", "financially_confirmed"} or access_state in {"full_text_verified", "codex_synthesized"}
        if not eligible:
            continue
        for proposal in event.get("proposed_overlays") or []:
            path = proposal.get("assumption_path")
            if proposal.get("target_kind") != target_kind or not isinstance(path, str) or not path.startswith("financial_inputs."):
                continue
            identity = (event.get("event_key") or event.get("event_id"), target_kind, path)
            if identity in seen:
                rejected.append({"event_id": event.get("event_id"), "proposal": proposal, "reason": "duplicate event overlay"})
                continue
            seen.add(identity)
            key = path.rsplit(".", 1)[-1]
            before, delta, after = proposal.get("before"), proposal.get("delta"), proposal.get("after")
            if key not in ALLOWED_INPUTS or key not in effective or not all(isinstance(value, (int, float)) for value in (before, delta, after)):
                rejected.append({"event_id": event.get("event_id"), "proposal": proposal, "reason": "unknown path or nonnumeric values"})
                continue
            if abs(effective[key] - before) > 0.0001 or abs((before + delta) - after) > 0.0001:
                rejected.append({"event_id": event.get("event_id"), "proposal": proposal, "reason": "ancestry mismatch"})
                continue
            effective[key] = after
            applied.append({"event_id": event.get("event_id"), "event_key": event.get("event_key"), "source_urls": list(event.get("source_urls") or []), "evidence_access_state": access_state or "full_text_verified", **proposal})
    return {"inputs": effective, "applied": applied, "rejected": rejected}
