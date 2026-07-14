from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


def find_codex_executable() -> str | None:
    npm_codex = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))) / "npm" / "codex.cmd"
    if npm_codex.exists():
        return str(npm_codex)
    return shutil.which("codex.cmd") or shutil.which("codex")


def codex_runtime_metadata(config_text: str | None = None) -> dict:
    """Expose local Codex configuration for UI display without invoking the CLI."""
    if config_text is None:
        path = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))) / "config.toml"
        try:
            config_text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            config_text = ""
    values = {}
    for key in ("model", "model_reasoning_effort"):
        match = re.search(rf"^\s*{re.escape(key)}\s*=\s*['\"]([^'\"]+)['\"]", config_text, flags=re.M)
        values[key] = match.group(1) if match else None
    return {"model": values["model"] or "未配置", "reasoning_effort": values["model_reasoning_effort"] or "未配置", "executable": find_codex_executable() is not None}


def local_cli_path_entries() -> list[str]:
    entries = []
    for path in [
        Path("C:/Program Files/nodejs"),
        Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))) / "npm",
    ]:
        if path.exists():
            entries.append(str(path))
    return entries


def build_local_cli_env() -> dict[str, str]:
    safe_exact = {
        "PATH", "HOME", "TMPDIR", "TEMP", "TMP", "LANG", "LC_ALL", "LC_CTYPE",
        "NO_COLOR", "TERM", "CODEX_HOME", "SSL_CERT_FILE", "SSL_CERT_DIR",
        "REQUESTS_CA_BUNDLE", "NODE_EXTRA_CA_CERTS", "HOMEDRIVE", "HOMEPATH",
        "SYSTEMROOT", "WINDIR", "PATHEXT", "COMSPEC", "USERPROFILE",
    }
    sensitive = ("API_KEY", "AUTH_TOKEN", "ACCESS_TOKEN", "SECRET", "PASSWORD", "WEBHOOK", "AUTHORIZATION")
    child = {}
    for key, value in os.environ.items():
        upper = key.upper()
        if upper not in safe_exact and not upper.startswith("LC_"):
            continue
        if upper != "CODEX_HOME" and any(marker in upper for marker in sensitive):
            continue
        child[key] = value
    extra_path = local_cli_path_entries()
    if extra_path:
        child["PATH"] = os.pathsep.join(extra_path + [child.get("PATH", "")])
    return child


def parse_json_object(text: str) -> dict | None:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.I | re.S).strip()
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        if start < 0:
            return None
        try:
            value, _ = json.JSONDecoder().raw_decode(cleaned[start:])
        except json.JSONDecodeError:
            return None
    return value if isinstance(value, dict) else None


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def diagnostic_excerpt(text: str, limit: int) -> str:
    cleaned = text.strip()
    if len(cleaned) <= limit:
        return cleaned
    return "..." + cleaned[-(limit - 3):]


def build_codex_command(codex: str, final_path: Path, *, web_search: bool = False) -> list[str]:
    command = [
        codex,
        "exec",
        "--skip-git-repo-check",
        "--sandbox",
        "read-only",
        "--color",
        "never",
        "--ephemeral",
        "--output-last-message",
        str(final_path),
    ]
    if web_search:
        command.extend(["--enable", "standalone_web_search"])
    return command + ["-"]


def run_codex_json_prompt(
    prompt: str,
    *,
    timeout: int,
    project_root: Path,
    popen_session_kwargs,
    label: str = "Codex CLI",
    web_search: bool = False,
) -> dict:
    codex = find_codex_executable()
    if not codex:
        return {"ok": False, "error": "codex executable not found. Run npm install -g @openai/codex and codex login."}
    # Windows can briefly retain a handle after a timed-out Codex child exits.
    # Preserve the actionable timeout result instead of replacing it with a
    # temporary-directory cleanup exception.
    with tempfile.TemporaryDirectory(prefix="meowfin-codex-", ignore_cleanup_errors=True) as tmp:
        tmp_path = Path(tmp)
        prompt_path = tmp_path / "prompt.txt"
        final_path = tmp_path / "last-message.txt"
        stdout_path = tmp_path / "stdout.txt"
        stderr_path = tmp_path / "stderr.txt"
        prompt_path.write_text(prompt, encoding="utf-8")
        cmd = build_codex_command(codex, final_path, web_search=web_search)
        try:
            with prompt_path.open("r", encoding="utf-8") as stdin_handle, stdout_path.open("wb") as stdout_handle, stderr_path.open("wb") as stderr_handle:
                proc = subprocess.run(
                    cmd,
                    stdin=stdin_handle,
                    stdout=stdout_handle,
                    stderr=stderr_handle,
                    timeout=timeout,
                    cwd=str(project_root),
                    env=build_local_cli_env(),
                    text=True,
                    shell=False,
                    **popen_session_kwargs(),
                )
        except Exception as exc:
            return {"ok": False, "error": f"{label} start failed: {type(exc).__name__}: {exc}"}
        stdout = read_text(stdout_path)
        stderr = read_text(stderr_path)
        final = read_text(final_path).strip()
        if proc.returncode == 0 and final:
            parsed = parse_json_object(final)
            if parsed is None:
                return {"ok": False, "error": f"{label} did not return valid JSON", "raw": final[:1200]}
            return {"ok": True, "data": parsed, "command": cmd[:10]}
        if "login" in stderr.lower() or "authentication" in stderr.lower() or "not authenticated" in stderr.lower():
            reason = "Codex CLI login required"
        elif proc.returncode != 0:
            reason = f"Codex CLI exited with {proc.returncode}"
        else:
            reason = "Codex CLI returned no final message"
        return {"ok": False, "error": f"{reason}. stderr={diagnostic_excerpt(stderr, 1200)} stdout={diagnostic_excerpt(stdout, 600)}"}
