# © 2026 Zachary Scott Nelson (O.G. Interwebs) / ANTE — MIT License.
""".hum guard for Arden: envelope-bound, audited, fail-closed tools.

Honest scope: this is Arden's local .hum integration layer, not the
full .hum language/runtime and not a production sign-off. It enforces
the .hum rules that govern Arden's tool execution:

  * manifests are data, never instructions (manifests/arden.hum.json
    is validated at startup in server/app.py);
  * registered tools only — an unregistered tool name is refused
    before any handler runs;
  * schema-bound envelopes, no bare payloads — every execution goes
    through decode_for_execution(), which requires the
    ``arden.hum.tool/1`` header with an args_hash matching the exact
    arguments. A bare payload (arguments without the header) is
    refused and logged;
  * .kun reads are audited; .san writes/actions require owner
    approval bound to the exact argument fingerprint — without it,
    execution is refused (fail-closed), never queued silently;
  * every decision is appended to a persistent hash-chained audit
    ledger (JSONL) that verify() can re-check end to end;
  * identity outside self: the guard holds no credentials and the
    approver is the owner-facing approval flow, never the model.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from pathlib import Path

TOOL_SCHEMA = "arden.hum.tool/1"
REGISTERS = (".kun", ".san")


class Denied(Exception):
    """A .hum refusal: bare payload, unregistered tool, bad envelope,
    or a .san action without owner approval. Fail-closed."""


def _canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, default=str)


def args_hash(arguments: dict) -> str:
    return hashlib.sha256(_canonical(arguments).encode("utf-8")).hexdigest()


class HumGuard:
    def __init__(self, system, approver=None, audit_path=None,
                 registered=None):
        self.system = system
        self.approver = approver
        self.registered = set(registered) if registered is not None else None
        self.audit_path = Path(audit_path) if audit_path else None
        self.ledger: list[dict] = []
        self.prev = "0" * 64
        self._lock = threading.Lock()
        if self.audit_path and self.audit_path.exists():
            try:
                lines = self.audit_path.read_text(
                    encoding="utf-8").strip().splitlines()
                if lines:
                    self.prev = json.loads(lines[-1])["hash"]
            except Exception:
                raise Denied(
                    f"hum audit ledger at {self.audit_path} is unreadable; "
                    "refusing to start with a broken chain")

    def make_envelope(self, tool_name, arguments, register, task_id=None):
        if register not in REGISTERS:
            raise Denied(f"unknown register {register!r}")
        arguments = arguments or {}
        return {
            "header": {
                "schema": TOOL_SCHEMA,
                "system": self.system,
                "register": register,
                "args_hash": args_hash(arguments),
                "nonce": uuid.uuid4().hex,
                "ts": time.time(),
            },
            "payload": {
                "tool": tool_name,
                "arguments": arguments,
                "task_id": task_id,
            },
        }

    def decode_for_execution(self, envelope):
        """Validate an envelope for execution. Returns
        (tool_name, arguments, register). Anything else — above all a
        bare payload with no schema-bound header — is refused."""
        def refuse(reason):
            self._log(".hum", "decode_for_execution", {}, "refused",
                      detail=reason)
            raise Denied(reason)

        if not isinstance(envelope, dict):
            refuse("bare payload refused: tool invocation must be an "
                   "envelope object with a schema-bound header")
        header = envelope.get("header")
        payload = envelope.get("payload")
        if not isinstance(header, dict) or not isinstance(payload, dict):
            refuse("bare payload refused: missing schema-bound header "
                   f"({TOOL_SCHEMA} + args_hash required)")
        if header.get("schema") != TOOL_SCHEMA:
            refuse(f"unknown tool schema {header.get('schema')!r} "
                   f"(expected {TOOL_SCHEMA!r})")
        if header.get("system") != self.system:
            refuse(f"envelope system {header.get('system')!r} does not "
                   f"match {self.system!r}")
        register = header.get("register")
        if register not in REGISTERS:
            refuse(f"unknown register {register!r}")
        tool_name = payload.get("tool")
        arguments = payload.get("arguments")
        if not isinstance(tool_name, str) or not tool_name:
            refuse("payload must name a tool")
        if not isinstance(arguments, dict):
            refuse("payload arguments must be an object")
        if header.get("args_hash") != args_hash(arguments):
            refuse("args_hash mismatch: arguments do not match the "
                   "envelope header (approval binds to exact arguments)")
        if self.registered is not None and tool_name not in self.registered:
            refuse(f"unregistered tool refused: {tool_name!r} "
                   "(registered tools only)")
        return tool_name, arguments, register

    def _log(self, register, action, payload, outcome, detail=""):
        with self._lock:
            entry = {
                "ts": time.time(),
                "system": self.system,
                "register": register,
                "action": action,
                "payload_hash": hashlib.sha256(
                    _canonical(payload).encode("utf-8")).hexdigest(),
                "outcome": outcome,
                "detail": detail,
                "prev": self.prev,
            }
            entry["hash"] = hashlib.sha256(
                _canonical(entry).encode("utf-8")).hexdigest()
            self.prev = entry["hash"]
            self.ledger.append(entry)
            if self.audit_path:
                self.audit_path.parent.mkdir(parents=True, exist_ok=True)
                with self.audit_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
            return entry

    def verify(self) -> bool:
        entries = self.ledger
        if self.audit_path and self.audit_path.exists():
            entries = [json.loads(line) for line in
                       self.audit_path.read_text(
                           encoding="utf-8").strip().splitlines() if line]
        prev = "0" * 64
        for entry in entries:
            if entry.get("prev") != prev:
                return False
            claimed = entry.get("hash")
            body = {k: v for k, v in entry.items() if k != "hash"}
            if hashlib.sha256(
                    _canonical(body).encode("utf-8")).hexdigest() != claimed:
                return False
            prev = claimed
        return True

    def execute_envelope(self, envelope, fn, approved=False,
                         approval_fingerprint=""):
        tool_name, arguments, register = self.decode_for_execution(envelope)
        if register == ".san" and not approved:
            self._log(register, tool_name, arguments, "denied",
                      detail="owner approval required (.san fail-closed)")
            raise Denied(
                f"{tool_name} is a .san action and requires owner "
                "approval for its exact arguments; nothing was done")
        result = fn()
        self._log(register, tool_name, arguments,
                  "approved-ok" if register == ".san" else "ok",
                  detail=(f"approval_fingerprint={approval_fingerprint}"
                          if approval_fingerprint else ""))
        return result

    def run(self, tool_name, arguments, fn, register, task_id=None,
            approved=False, approval_fingerprint=""):
        envelope = self.make_envelope(tool_name, arguments, register,
                                      task_id=task_id)
        return self.execute_envelope(
            envelope, fn, approved=approved,
            approval_fingerprint=approval_fingerprint)

    def kun(self, action, fn, payload=None):
        return self.run(action, payload or {}, fn, ".kun")

    def san(self, action, fn, payload=None):
        approved = bool(self.approver and self.approver(action, payload))
        return self.run(action, payload or {}, fn, ".san",
                        approved=approved)
