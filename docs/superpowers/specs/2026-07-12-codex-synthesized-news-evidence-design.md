# Codex-Synthesized News Evidence Design

## Goal

Allow a completed Codex News Intelligence run to use valuation-relevant news even when Codex cannot retrieve a complete article body. The system must preserve provenance and uncertainty instead of representing synthesized search evidence as verified full text.

## Evidence States

- `full_text_verified`: Codex read an accessible original body. This is the strongest news evidence state.
- `codex_synthesized`: Codex returned a source URL, publisher, publication time, Chinese summary, relevance analysis, and impact path, but did not verify a complete body.
- `discovery_only`: The result lacks enough content for a company-specific summary or valuation impact path.

The existing event lifecycle (`observation`, `credible_evidence`, `financially_confirmed`, and terminal states) remains separate. Source access state describes how the source was read; event state describes how economically credible the event is.

## Eligibility

`codex_synthesized` evidence may create an event and may affect both 2a and 2b. Every event must include:

- canonical source URL;
- publisher and publication time when available;
- a source-specific Chinese summary;
- affected assumption paths;
- direction and causal mechanism;
- conditions that confirm or disconfirm the interpretation;
- an explicit `codex_synthesized` evidence label.

Without full text, an event must not present precise figures as confirmed facts unless another stored primary source supports those figures. It may express probabilistic judgments and bounded assumption changes.

## Valuation Overlays

Codex may propose overlays for 2a and 2b from synthesized evidence. Backend validation remains authoritative:

- overlay paths must be allowlisted;
- every overlay records `before`, `delta`, `after`, rationale, event id, source URLs, and evidence access state;
- arithmetic is recomputed by the deterministic valuation engine;
- conflicting events are preserved and netted explicitly rather than silently dropped;
- an overlay cannot be applied twice across weekly revisions;
- synthesized evidence must carry lower confidence than full-text evidence in the UI and persisted metadata.

## Upgrade Path

If a later run obtains the complete body for the same canonical URL or economic event, the source is upgraded to `full_text_verified`. The event is revised in place through the append-only event ledger, and 2a/2b are recomputed from the upgraded evidence without duplicating the prior effect.

## API And UI

`GET /api/research/{ticker}` exposes each event's evidence access state and source metadata. The Evidence page displays:

- yellow `Codex 综合` for `codex_synthesized`;
- green `正文已验证` for `full_text_verified`;
- publication time and original link for both;
- the exact 2a/2b assumption change when an overlay is applied.

An empty completed run must state why no event was usable; it must not say News Intelligence was never generated.

## Error Handling

- Missing URL: reject the source and event.
- Missing publication time: retain with an explicit unknown-time label, but rank below dated evidence.
- Generic or duplicated summary: reject during normalization.
- Unsupported numeric overlay path: retain the event for explanation but reject its valuation overlay.
- Contradictory evidence: retain both events and show their opposing paths.

## Tests And Acceptance

- A synthesized source can persist an event without `body_read=true`.
- Synthesized events can produce validated 2a and 2b overlays.
- Full-text and synthesized evidence render with different labels and colors.
- Source URL, publication time, summary, mechanism, and overlay arithmetic survive persistence and API readback.
- Duplicate weekly runs do not apply the same event twice.
- A later full-text source upgrades the event without duplicating valuation impact.
- A real NVDA News Intelligence rerun produces visible events from the existing candidate set and recomputes 2a/2b when valid overlays exist.
