"""Antevil route probe: every slot is antevil, no fallback backend.

Defaults to the local antevil daemon for both slots. A second
antevil node (e.g. a Mac) is used only when its URL is set
explicitly via ANTEVIL_BASE_URL_7B; no address is hardcoded.
"""
import json
import os
import time
import urllib.request

LOCAL = "http://127.0.0.1:11435"


def env():
    return {
        "7b": os.environ.get("ANTEVIL_BASE_URL_7B", LOCAL),
        "32b": os.environ.get("ANTEVIL_BASE_URL_32B", LOCAL),
    }


def probe(url, timeout=2):
    t = time.time()
    try:
        urllib.request.urlopen(url + "/api/tags", timeout=timeout).read()
        return round((time.time() - t) * 1000, 1)
    except Exception:
        return None


def fastest():
    e = env()
    lat = {k: probe(v) for k, v in e.items()}
    return {
        "router": {"slot": "7b", "url": e["7b"],
                   "latency_ms": lat["7b"],
                   "reachable": lat["7b"] is not None},
        "heavy": {"slot": "32b", "url": e["32b"],
                  "latency_ms": lat["32b"],
                  "reachable": lat["32b"] is not None},
        "policy": "antevil only; if antevil is down, fail closed - "
                  "there is no fallback backend",
    }


if __name__ == "__main__":
    print(json.dumps(fastest(), indent=2))
