# Local Codex CLI generation backend

This local setup makes regular text generation, stock analysis reports, and market review use the DSA `codex_cli` generation backend instead of the LiteLLM/OpenAI API path.

`codex_cli` is a local CLI generation backend, not a LiteLLM provider. Do not set `LITELLM_MODEL=codex_cli/...`, and do not point `OPENAI_BASE_URL` at any Codex URL.

## Prerequisites

Install and log in to Codex CLI on the same machine that runs the DSA backend:

```powershell
codex --version
codex login
```

If `codex` is not installed:

```powershell
npm install -g @openai/codex
codex login
codex --version
```

This does not require `OPENAI_API_KEY` in `.env`. It uses the local Codex CLI login state, such as a ChatGPT plan login. It is not an offline model: prompts and generated report content may still be processed by OpenAI/Codex services through the CLI.

## `.env`

Use these values for local runs:

```env
GENERATION_BACKEND=codex_cli
GENERATION_FALLBACK_BACKEND=codex_cli
LOCAL_CLI_BACKEND_MAX_CONCURRENCY=1
```

`GENERATION_FALLBACK_BACKEND=codex_cli` is treated as a self/no-op fallback when the primary backend is also `codex_cli`, so DSA will not silently fall back to LiteLLM/OpenAI API. An explicit empty value also disables backend-level fallback:

```env
GENERATION_FALLBACK_BACKEND=
```

The self/no-op value is easier to read in exported config. The empty value is stricter if you want the file to say "no fallback" literally.

## Scope

This replaces the regular generation layer only:

- Regular stock analysis reports use `codex_cli`.
- Market review and `Analyzer.generate_text()` use `codex_cli`.
- Ask-Stock Agent tool-calling still uses LiteLLM and needs a LiteLLM-capable model if you enable it.
- Vision/image recognition still needs a vision provider key such as Gemini, Anthropic, or OpenAI.
- News search may need search/provider credentials such as Anspire, depending on the feature path.
- Market data may need tokens such as Tushare, TickFlow, Finnhub, AlphaVantage, or Longbridge for those sources.
- Notification channels still need their own webhook, bot, email, or push credentials.

This local login-state approach is not recommended for GitHub Actions. CI runners do not naturally have your desktop Codex CLI login state; use a CI-appropriate model/API configuration there.

## Troubleshooting

- `codex: command not found`: install Codex CLI and make sure the backend process PATH can see it. On Windows, restart the terminal or desktop app after installation.
- `Access is denied`: PATH may be resolving to a packaged app executable that cannot be launched by the backend. Install the npm Codex CLI or put a launchable `codex` executable earlier in PATH.
- Codex not logged in: run `codex login` from the same user account.
- Timeout: increase `GENERATION_BACKEND_TIMEOUT_SECONDS`, or reduce report size/context.
- Project falls back to LiteLLM: set `GENERATION_FALLBACK_BACKEND=codex_cli` or `GENERATION_FALLBACK_BACKEND=` and verify the status/smoke-test response.
- `LITELLM_MODEL=codex_cli/...`: remove it. `codex_cli` belongs in `GENERATION_BACKEND`, not `LITELLM_MODEL`.
- Missing market/news API keys: generation can still be configured correctly while data enrichment or news features are degraded.
