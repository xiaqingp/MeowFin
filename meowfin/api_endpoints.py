from __future__ import annotations


def handle_get(path: str, services: dict) -> tuple[dict | list, int] | None:
    if path == "/api/watchlist":
        return {"items": services["watchlist_items"]()}, 200
    if path.startswith("/api/quote/"):
        return services["fetch_quote"](path.rsplit("/", 1)[-1]), 200
    if path.startswith("/api/memo/"):
        return {"error": "Codex CLI generation is offline-only. Run python meowfin/app.py --generate TICKER."}, 405
    if path.startswith("/api/jobs/"):
        job = services["get_generation_job"](path.rsplit("/", 1)[-1])
        return job or {"error": "job not found"}, 404 if not job else 200
    if path.startswith("/api/report/"):
        report = services["read_report_for_ui"](path.rsplit("/", 1)[-1])
        return report, 404 if "error" in report else 200
    return None


def handle_post(path: str, services: dict) -> tuple[dict | list, int] | None:
    if path.startswith("/api/watchlist/"):
        ticker = path.rsplit("/", 1)[-1].upper()
        items = services["load_watchlist"]()
        profile = services["ensure_profile_seed"](ticker)
        if ticker not in items:
            items.append(ticker)
        return {"items": services["save_watchlist"](items), "profile": profile}, 200
    if path.startswith("/api/jobs/generate-all"):
        items = services["load_watchlist"]()
        if not items:
            return {"error": "watchlist is empty"}, 400
        return services["create_generation_job"](items), 202
    if path.startswith("/api/jobs/generate/"):
        ticker = path.rsplit("/", 1)[-1].upper()
        return services["create_generation_job"]([ticker]), 202
    if path.startswith("/api/refresh/"):
        return {"error": "Refresh/generation is offline-only. Run python meowfin/app.py --generate TICKER."}, 405
    return {"error": "not found"}, 404


def handle_delete(path: str, services: dict) -> tuple[dict | list, int] | None:
    if path.startswith("/api/watchlist/"):
        ticker = path.rsplit("/", 1)[-1].upper()
        items = [item for item in services["load_watchlist"]() if item != ticker]
        return {"items": services["save_watchlist"](items)}, 200
    return {"error": "not found"}, 404
