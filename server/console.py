"""Console access (v2.8) — Arden drives the laptop's tmux console.

Route A from the Dec 8 design (~/workspace/arden-console-access/
DESIGN.md): Arden runs on the laptop as the operator, so she reaches
the console through the local tmux socket — no browser tab, no
tailnet, no ttyd, and no password anywhere in this path. Three
tools, registered through the same registry and policy gate as
everything else:

- console.sessions (READ_ONLY, no approval): ``tmux ls``.
- console.read (READ_ONLY, no approval): ``tmux capture-pane`` on an
  allowlisted session, capped at 8 KiB per call.
- console.type (HOST_EXECUTION, one approval per command): ``tmux
  send-keys`` into an allowlisted session — types exactly the
  approved command line, plus Enter.

Guardrails (the design's section 3, enforced here, not just in
prose):

- Fixed tmux invocations only, passed as an argument list — never
  through sh -c, never with string interpolation into a shell line.
- Session allowlist (default ["ante"]); sora-console and arden-2.8
  are never on it by default. A session off the list is refused.
- One command line per call: a command containing a newline is
  refused (no heredocs, no pasted multi-line blocks).
- Credential-path refusal: any command that reads a credential file
  (.env, ~/.ssh, ~/.aws, ~/.arden_runtime, *.pem, *.key) is refused
  outright — refused, not warned. The pattern follows
  server/workspace.py's protected-name / protected-part rules; the
  approval gate (Zach sees the exact command) is the real control
  and this refusal is defense in depth, not a shell parser — a
  deliberately obfuscated path could still evade a string check,
  which is why the command is always shown verbatim first.
- Every type is logged: one JSON line per call (time, task, session,
  exact command) to the runtime log file when one is configured.
- No credentials are ever read, printed, or accepted by this module.

The runner is injectable for tests, the same pattern as the
web.fetch client: ``runner(argv) -> (returncode, stdout, stderr)``.
The default runner is subprocess.run with a timeout, no shell.
"""

from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

# Session allowlist default: the engine session only — the one Zach
# debugs. sora-console and arden-2.8 are never on the default list:
# typing into Sora's bridge session or into her own server session
# is never the debug move. Env override: ARDEN_CONSOLE_SESSIONS
# (comma-separated; see server/config.py).
DEFAULT_SESSIONS = ("ante",)

# Output cap for console.read: 8 KiB per call (the design's cap).
MAX_READ_BYTES = 8 * 1024
# Pane lines: default 200, max 500 (matches the design's table).
DEFAULT_READ_LINES = 200
MAX_READ_LINES = 500
# tmux is local and fast; 10 s is a generous bound for ls /
# capture-pane / send-keys.
TMUX_TIMEOUT_SECONDS = 10

# Path components that make a file reference a credential location
# (mirrors server/workspace.py _PROTECTED_PARTS).
_PROTECTED_PARTS = {".ssh", ".aws", ".arden_runtime", ".git", ".gnupg"}

# Split a command into candidate file references: whitespace and the
# shell separators that delimit words.
_TOKEN_SPLIT_RE = re.compile(r"[\s|;&<>()\"'`=]+")


def _is_protected_name(name: str) -> bool:
    """A filename component that names a credential file (mirrors
    server/workspace.py _is_protected_name, minus the Gmail-only
    names, which a console command cannot address). Case-insensitive
    on purpose: .ENV on disk is the same hazard as .env."""
    n = (name or "").lower()
    return (
        n.startswith(".env")
        or n.startswith("credentials")
        or n.startswith("id_rsa")
        or "secret" in n
        or n.endswith(".pem")
        or n.endswith(".key")
    )


def _token_is_file_reference(token: str) -> bool:
    """True when a token looks like a file reference rather than a
    bare word: it contains a path separator, starts with '.' or '~',
    or carries a dot (a filename). A bare word such as ``secret`` in
    ``grep secret`` is not a file reference and is left alone."""
    return "/" in token or token.startswith((".", "~")) or "." in token


def command_reads_credential(command: str) -> bool:
    """True when the command references a credential file. Any
    path-like token whose components hit the protected parts or the
    protected names refuses the whole command. This is a string
    check, not a shell parse — see the module docstring."""
    for token in _TOKEN_SPLIT_RE.split(command or ""):
        token = token.strip().strip(",").strip(":")
        if not token or not _token_is_file_reference(token):
            continue
        parts = [p for p in token.replace("~", "").split("/") if p]
        if any(p in _PROTECTED_PARTS for p in parts):
            return True
        if any(_is_protected_name(p) for p in parts):
            return True
    return False


class ConsoleRefused(Exception):
    """The console tool refused the call (allowlist, credential
    path, disabled, or a malformed request). Handlers turn this
    into an ``{"error": ...}`` dict, the same shape web.fetch uses
    for a refused fetch."""


class ConsoleTools:
    """The tool-facing wrapper: the registry handlers call this.

    ``runner`` is injectable so tests can stub tmux (a recording
    stub that never touches a real session). ``sessions`` is the
    allowlist; ``enabled`` is the kill switch — when False every
    call is refused and (wired in build_registry) the tools are not
    registered at all. ``log_path`` is the runtime log file for
    console.type calls; None means no file logging.
    """

    def __init__(
        self,
        runner=None,
        sessions=DEFAULT_SESSIONS,
        enabled: bool = True,
        log_path: str | Path | None = None,
    ):
        self._runner = runner or self._subprocess_runner
        self.sessions = tuple(sessions or ())
        self.enabled = bool(enabled)
        self.log_path = Path(log_path) if log_path else None

    @staticmethod
    def _subprocess_runner(argv):
        """The real runner: argument list only, no shell, 10 s cap.
        tmux missing is a clean refusal, not a crash."""
        try:
            proc = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                timeout=TMUX_TIMEOUT_SECONDS,
            )
        except FileNotFoundError:
            return 127, "", "tmux is not installed on this machine"
        except subprocess.TimeoutExpired:
            return 124, "", "tmux command timed out after 10s"
        return proc.returncode, proc.stdout, proc.stderr

    def _require_enabled(self):
        if not self.enabled:
            raise ConsoleRefused(
                "console tools are disabled — set ARDEN_CONSOLE_ENABLED=1 "
                "and restart Arden to re-enable them"
            )

    def _require_session(self, session: str) -> str:
        """The allowlist check. Returns the session name, or raises."""
        name = (session or "").strip()
        if not name:
            raise ConsoleRefused("a console session name is required")
        if name not in self.sessions:
            raise ConsoleRefused(
                f"session {name!r} is not on the console allowlist "
                f"(allowlisted: {', '.join(self.sessions) or 'none'})"
            )
        return name

    def sessions_list(self) -> dict:
        """``tmux ls`` — live sessions, marked allowlisted or not.
        Success: {"sessions": [{"name", "allowlisted"}], ...}."""
        self._require_enabled()
        code, out, err = self._runner(["tmux", "ls"])
        if code != 0:
            detail = (err or out or "no tmux sessions").strip()
            return {"error": f"tmux ls failed: {detail}"}
        found = []
        for line in (out or "").splitlines():
            name = line.split(":", 1)[0].strip()
            if name:
                found.append(
                    {"name": name, "allowlisted": name in self.sessions}
                )
        return {
            "sessions": found,
            "allowlisted": [s["name"] for s in found if s["allowlisted"]],
        }

    def read(self, session: str, lines: int = DEFAULT_READ_LINES) -> dict:
        """``tmux capture-pane`` on an allowlisted session. The pane
        text is capped at 8 KiB per call (truncated past that, said
        so in the result). Read-only: it cannot change anything."""
        self._require_enabled()
        name = self._require_session(session)
        try:
            wanted = int(lines)
        except (TypeError, ValueError):
            wanted = DEFAULT_READ_LINES
        wanted = max(1, min(MAX_READ_LINES, wanted))
        code, out, err = self._runner(
            ["tmux", "capture-pane", "-p", "-t", name, "-S", f"-{wanted}"]
        )
        if code != 0:
            detail = (err or out or "no such session").strip()
            return {
                "session": name,
                "error": f"tmux capture-pane failed: {detail}",
            }
        raw = (out or "").encode("utf-8", errors="replace")
        truncated = len(raw) > MAX_READ_BYTES
        text = raw[:MAX_READ_BYTES].decode("utf-8", errors="replace")
        return {
            "session": name,
            "lines_requested": wanted,
            "text": text,
            "truncated": truncated,
            "bytes": len(raw),
        }

    def type(
        self, session: str, command: str, task_id: str = ""
    ) -> dict:
        """``tmux send-keys`` into an allowlisted session — types
        exactly the approved command line, plus Enter. One command
        line per call; a newline in the command is refused, and a
        command that reads a credential file is refused outright.
        Every call is logged when a log path is configured."""
        self._require_enabled()
        name = self._require_session(session)
        text = command if isinstance(command, str) else ""
        if not text.strip():
            raise ConsoleRefused("console.type needs a command to type")
        if "\n" in text or "\r" in text:
            raise ConsoleRefused(
                "one command line per approval — newlines and pasted "
                "multi-line blocks are refused; send one line at a time"
            )
        if command_reads_credential(text):
            raise ConsoleRefused(
                "refused: the command reads a credential file "
                "(.env, ~/.ssh, ~/.aws, ~/.arden_runtime, *.pem, *.key) "
                "— console.type never touches credentials"
            )
        code, out, err = self._runner(
            ["tmux", "send-keys", "-t", name, text, "Enter"]
        )
        if code != 0:
            detail = (err or out or "send-keys failed").strip()
            return {
                "session": name,
                "command": text,
                "error": f"tmux send-keys failed: {detail}",
            }
        self._log_type(task_id, name, text)
        return {"session": name, "command": text, "typed": True}

    def _log_type(self, task_id: str, session: str, command: str) -> None:
        """One JSON line per approved type call (time, task, session,
        exact command). The approver is Zach in the UI — the only
        user — so the task id is what ties the line to the turn.
        A logging failure must never break the type itself."""
        if self.log_path is None:
            return
        try:
            entry = {
                "time": datetime.now(timezone.utc).isoformat(),
                "task_id": task_id or "",
                "session": session,
                "command": command,
            }
            with open(self.log_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            pass
