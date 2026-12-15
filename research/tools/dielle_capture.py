"""mitmproxy addon: Dielle/4Heat traffic capture and sanitised inventory.

Usage (inside the mitmproxy container or with mitmdump on the host):
    mitmdump -s dielle_capture.py --set hardump=/research/captures/dielle.mitm

Records only Dielle/4Heat-related flows (wifi4heat.azurewebsites.net and any
host whose SNI contains '4heat' or 'dielle' or 'tiemme'). Writes an
append-only JSONL inventory with structure, not secrets:
    /research/captures/dielle_inventory.jsonl

Redaction: Authorization headers, password/grant_type fields, pins and the
researcher's device id are masked before writing.
"""

from __future__ import annotations

import json
import re
import time

ALLOWED_HOSTS = ("wifi4heat.azurewebsites.net",)
ALLOWED_SNI = ("4heat", "dielle", "tiemmeelettronica")
OUT = "/research/captures/dielle_inventory.jsonl"

REDACT_HEADERS = {"authorization", "cookie"}
REDACT_JSON_KEYS = re.compile(r"password|token|pin|secret|email", re.IGNORECASE)
REDACT_VALUES = re.compile(r"\b\d{6,}\b")  # device ids / pins of digit runs

# filled on the first matching flow
_device_ids: set[str] = set()


def _matches(host: str) -> bool:
    if host in ALLOWED_HOSTS:
        return True
    return any(s in host for s in ALLOWED_SNI)


def _redact(value):
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if REDACT_JSON_KEYS.search(str(k)):
                out[k] = "<redacted>"
            else:
                out[k] = _redact(v)
        return out
    if isinstance(value, list):
        return [_redact(v) for v in value]
    if isinstance(value, str):
        return REDACT_VALUES.sub("<digits>", value)
    return value


def _shape(value, depth=0):
    """JSON structure with field names and types, values elided."""
    if depth > 4:
        return "..."
    if isinstance(value, dict):
        return {k: _shape(v, depth + 1) for k, v in value.items()}
    if isinstance(value, list):
        return [_shape(value[0], depth + 1), f"...({len(value)} items)"] if value else []
    return type(value).__name__


def response(flow) -> None:
    host = flow.request.host
    if not _matches(host):
        return
    entry = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
        # redact PINs/tokens/device ids from the URL query string
        "endpoint": REDACT_VALUES.sub("<digits>", flow.request.path[:200]),
        "method": flow.request.method,
        "status": flow.response.status_code,
        "request_content_type": flow.request.headers.get("content-type", ""),
        "response_content_type": flow.response.headers.get("content-type", ""),
        "request_shape": None,
        "response_shape": None,
        "is_filemap": False,
        "note": "",
    }
    try:
        req_body = json.loads(flow.request.get_text() or "")
        entry["request_shape"] = _redact(_shape(req_body))
    except ValueError:
        pass
    body = flow.response.get_text() or ""
    try:
        resp = json.loads(body)
    except ValueError:
        entry["note"] = f"non-JSON body ({len(body)} bytes)"
        resp = None
    if resp is not None:
        if isinstance(resp, dict) and isinstance(resp.get("JsonMap"), (str, dict)):
            entry["is_filemap"] = True
            # filemap itself: keep structure + model identity only
            inner = resp["JsonMap"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except ValueError:
                    inner = {}
            if isinstance(inner, dict):
                entry["response_shape"] = {
                    "JsonMap_keys": sorted(inner.keys()),
                    "comunicazione": inner.get("comunicazione"),
                    "codice_prod": inner.get("codice_prod"),
                    "versione_prod": inner.get("versione_prod"),
                    "versione_filemap": inner.get("versione_filemap"),
                    "comandi_log_count": len(inner.get("comandi_log", []) or []),
                }
                # save the full filemap locally (gitignored), with redaction of ids
                safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", f"{entry['ts']}_{flow.request.path[:40]}")
                try:
                    with open(f"/research/filemaps/{safe_name}.json", "w") as f:
                        json.dump(_redact(inner), f, indent=2)
                except OSError:
                    pass
            else:
                entry["response_shape"] = "<unparseable JsonMap>"
        else:
            entry["response_shape"] = _redact(_shape(resp))
    with open(OUT, "a") as f:
        f.write(json.dumps(entry) + "\n")


def request(flow) -> None:
    # log TLS handshake failures for diagnosis (certificate-trust questions)
    if flow.response is None and getattr(flow, "error", None):
        with open(OUT, "a") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                "host": flow.request.host,
                                "error": str(flow.error)[:200]}) + "\n")
