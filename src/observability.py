"""Tracing: one trace_id per request, one JSONL line per request with per-stage spans.
PII (emails/phones/SSNs) is redacted before anything is logged."""
import json, os, pathlib, re, threading, time, uuid
from contextlib import contextmanager

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOG_DIR = pathlib.Path(os.environ.get("CS1_LOG_DIR", ROOT / "logs"))
_lock = threading.Lock()
_PII = [(re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[EMAIL]"),
        (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[SSN]"),
        (re.compile(r"\+?\d[\d\s().-]{8,}\d"), "[PHONE]")]

def redact(s):
    if not isinstance(s, str): return s
    for rx, rep in _PII: s = rx.sub(rep, s)
    return s

def _append(name, rec):
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with _lock, open(LOG_DIR / name, "a") as f:
        f.write(json.dumps(rec, default=str) + "\n")

def log_event(event, **attrs):
    """Version/rollback/guard events -> logs/events.jsonl"""
    _append("events.jsonl", dict(ts=time.time(), event=event, **attrs))

class Trace:
    def __init__(self, query, trace_file="traces.jsonl", **attrs):
        self.id = uuid.uuid4().hex[:12]
        self.t0 = time.perf_counter()
        self.file = trace_file
        self.attrs = dict(query=redact(query), **attrs)
        self.spans = []

    @contextmanager
    def span(self, name, **attrs):
        rec = dict(name=name, **attrs)
        t = time.perf_counter()
        try:
            yield rec
        except Exception as e:
            rec["error"] = f"{type(e).__name__}: {e}"
            raise
        finally:
            rec["ms"] = round((time.perf_counter() - t) * 1000, 2)
            self.spans.append(rec)

    def note(self, name, **attrs):
        """zero-duration span (e.g. fallback decisions)"""
        self.spans.append(dict(name=name, ms=0.0, **attrs))

    def finish(self, **attrs):
        total = round((time.perf_counter() - self.t0) * 1000, 2)
        rec = dict(trace_id=self.id, ts=time.time(), total_ms=total, **self.attrs,
                   **{k: (redact(v) if isinstance(v, str) else v) for k, v in attrs.items()}, spans=self.spans)
        _append(self.file, rec)
        return rec
