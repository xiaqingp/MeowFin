# Large Filing Override Design

## Goal

Allow a user to explicitly run a complete oversized SEC filing through the backend Codex CLI pipeline while keeping the default no-truncation protection intact.

## Behavior

- Default filing generation continues to reject normalized filing text above `240,000` characters.
- The filing API exposes `filing_text_chars`, `max_filing_text_chars`, `status`, the SEC source URL, and whether the filing is eligible for a manual override.
- The selected-company Filing Interpretation view shows a warning card only for `content_too_large`, including the actual character count, default limit, source link, and a button labelled `强制以完整原文生成`.
- The button creates a backend-only generation job. It passes `allow_large_filing=True` for that ticker only; it does not truncate, section-select, or call Codex from browser code.
- A forced run accepts at most `450,000` normalized characters. Larger documents remain blocked with an explicit message. A failed or malformed forced run never replaces a prior ready interpretation.
- The UI shows the active Codex model and reasoning effort returned from local configuration. It must not hardcode a display-only model name.

## Data Flow

`GET /api/fundamentals/{ticker}` returns pending oversized-filing metadata. `POST /api/jobs/generate-large-filing/{ticker}` starts a dedicated `large_filing_only` job with `allow_large_filing=True`. The job calls the filing interpretation path with a raised per-run limit and no changed source content, then stops after the durable filing interpretation is persisted. The user can subsequently start the normal full-research job for 1a/1b/2a/2b.

## Model Configuration

- The local Codex config remains the source of truth.
- MeowFin reads model and reasoning effort from the local config and exposes them as read-only runtime metadata.
- Set the requested model only after a minimal Codex CLI invocation confirms the exact model slug is accepted. If unavailable, restore the prior config and report the CLI error.

## Verification

- Unit-test default oversized rejection, explicit override acceptance, and the hard 450k ceiling.
- Unit-test API routes and job propagation.
- Unit-test the UI contract strings and JavaScript syntax.
- Verify META exposes the warning metadata and force button path.
- Verify model metadata API reports the configured runtime values.
