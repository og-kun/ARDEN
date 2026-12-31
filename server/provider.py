"""Antevil client — Arden's only inference path.

Arden requires antevil (https://github.com/og-kun/antevil), the
governed inference daemon, at http://127.0.0.1:11435 by default.
There is no other local backend and no fallback: if antevil is down
or a required model is unregistered, Arden fails closed with a clear
error naming antevil. Stdlib urllib only; native tool calling over
antevil's /api/chat face. Retries once on connection error / 5xx.

The ``transport`` parameter exists so tests can stub the model
without a live Antevil: a callable ``(method, path, payload)`` that
returns an object with ``.status`` and ``.iter_lines()`` yielding
raw response lines as bytes.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Callable, Iterator

from .config import NUM_CTX, ANTEVIL_BASE_URL


class AntevilError(Exception):
    """The model backend could not serve the turn."""


def host_label(base_url: str) -> str:
    """``host:port`` for display and error messages — the scheme is
    stripped, and Antevil URLs carry no credentials, so this never
    leaks one. For the default local URL this is exactly
    ``127.0.0.1:11435``."""
    url = (base_url or "").strip()
    for scheme in ("http://", "https://"):
        if url.lower().startswith(scheme):
            url = url[len(scheme):]
            break
    return url.split("/")[0] or url


class _UrllibResponse:
    def __init__(self, resp):
        self.status = resp.status
        self._resp = resp

    def iter_lines(self) -> Iterator[bytes]:
        for line in self._resp:
            yield line


def _urllib_transport(method: str, url: str, payload: dict | None, timeout: int = 170):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    # v2.2: v2.10: first-token wait is 170 s — a cold 32b
    # (19 GB load + ~11k-token prefill on CPU) takes longer than
    # three minutes to say its first word, and 180 s timed it out.
    # (Baked in here after the v2.1 laptop install needed a manual
    # sed for the same fix.)
    timeout = 5 if method == "GET" else timeout
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as exc:
        # HTTPError still carries a body; surface it as a response.
        return _UrllibResponse(exc)
    return _UrllibResponse(resp)


class AntevilClient:
    def __init__(
        self,
        base_url: str = ANTEVIL_BASE_URL,
        timeout: int = 170,
        transport: Callable | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._transport = transport or (
            lambda method, url, payload: _urllib_transport(method, url, payload, timeout=self.timeout)
        )

    # ---- health ----------------------------------------------------------

    def health(self) -> bool:
        """GET /api/tags answers 200 → ok, else unavailable (§3.1)."""
        try:
            resp = self._transport("GET", f"{self.base_url}/api/tags", None)
            return resp.status == 200
        except Exception:
            return False

    def list_models(self) -> list[str]:
        """Model names present on the Antevil server (names only)."""
        try:
            resp = self._transport("GET", f"{self.base_url}/api/tags", None)
            if resp.status != 200:
                return []
            body = b"".join(resp.iter_lines())
            data = json.loads(body.decode("utf-8"))
            return [m.get("name", "") for m in data.get("models", [])]
        except Exception:
            return []

    def require(self, required_models) -> None:
        """Startup gate: antevil must answer and every required model
        must be registered. Raises AntevilError with the fix named;
        Arden does not boot on a missing inference backend."""
        models = self.list_models()
        if not models and not self.health():
            raise AntevilError(
                f"antevil is required but not answering at "
                f"{host_label(self.base_url)}. Start antevil "
                f"(https://github.com/og-kun/antevil) with models "
                f"{', '.join(required_models)} registered, then "
                f"restart Arden. There is no fallback backend.")
        missing = [m for m in required_models if m not in models]
        if missing:
            raise AntevilError(
                f"antevil at {host_label(self.base_url)} is up but "
                f"required model(s) not registered: "
                f"{', '.join(missing)} (registered: "
                f"{', '.join(models) or 'none'}). Register them in "
                f"antevil, then restart Arden.")

    # ---- chat ------------------------------------------------------------

    def chat_stream(
        self,
        model: str,
        messages: list[dict],
        tools: list[dict] | None = None,
        num_ctx: int = NUM_CTX,
    ) -> Iterator[dict]:
        """Stream one /api/chat call.

        Yields ``{"kind": "token", "text": ...}`` for streamed text
        and finally ``{"kind": "final", "message": {...}}`` with the
        accumulated content and any tool_calls. Raises AntevilError on
        failure (one retry on connection error / 5xx).
        """
        payload = {
            "model": model,
            "messages": messages,
            "stream": True,
            "options": {"num_ctx": num_ctx},
        }
        if tools:
            payload["tools"] = tools

        last_error: Exception | None = None
        for attempt in (1, 2):
            try:
                yield from self._chat_stream_once(payload)
                return
            except AntevilError as exc:
                last_error = exc
                if attempt == 2 or "timed out" in str(exc).lower() or "timeout" in str(exc).lower():
                    raise
                # One retry, then the turn ends with an error event.
            except Exception as exc:  # connection errors, bad JSON, ...
                last_error = exc
                if attempt == 2 or "timed out" in str(exc).lower() or "timeout" in str(exc).lower():
                    raise AntevilError(
                        f"Antevil on {host_label(self.base_url)} did not answer: {exc}"
                    ) from exc
        raise AntevilError(
            f"Antevil on {host_label(self.base_url)} did not answer: {last_error}"
        )

    def _chat_stream_once(self, payload: dict) -> Iterator[dict]:
        try:
            resp = self._transport(
                "POST", f"{self.base_url}/api/chat", payload
            )
        except Exception as exc:
            raise AntevilError(
                f"Antevil on {host_label(self.base_url)} did not answer: {exc}"
            ) from exc
        if resp.status >= 500:
            raise AntevilError(
                f"Antevil on {host_label(self.base_url)} returned HTTP {resp.status}"
            )
        if resp.status != 200:
            body = b"".join(resp.iter_lines()).decode("utf-8", "replace")
            raise AntevilError(
                f"Antevil on {host_label(self.base_url)} returned HTTP {resp.status}: "
                f"{body[:300]}"
            )
        content_parts: list[str] = []
        tool_calls: list[dict] = []
        saw_any = False
        for raw in resp.iter_lines():
            if not raw or not raw.strip():
                continue
            try:
                obj = json.loads(raw.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                continue
            saw_any = True
            if obj.get("error"):
                raise AntevilError(
                    f"Antevil on {host_label(self.base_url)} returned an error: "
                    f"{obj['error']}"
                )
            msg = obj.get("message") or {}
            think = msg.get("thinking") or ""
            if think:
                yield {"kind": "thinking", "text": think}
            text = msg.get("content") or ""
            if text:
                content_parts.append(text)
                yield {"kind": "token", "text": text}
            for call in msg.get("tool_calls") or []:
                fn = (call or {}).get("function") or {}
                if fn.get("name"):
                    tool_calls.append(call)
        if not saw_any:
            raise AntevilError(
                f"Antevil on {host_label(self.base_url)} returned an empty stream"
            )
        yield {
            "kind": "final",
            "message": {
                "role": "assistant",
                "content": "".join(content_parts),
                "tool_calls": tool_calls,
            },
        }
