"""Failure handling: timeouts, circuit breakers and ordered fallback chains + chaos (failure injection)."""
import os, time, threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FTimeout

_pool = ThreadPoolExecutor(max_workers=8)

def parse_chaos(s=None):
    """Names: retriever(primary tier fails) reranker embedder(dense/embeddings down) timeout(primary tier hangs)
    llm(primary LLM fails) llm_all(every LLM fails) all(= retriever+llm_all)."""
    raw = s if s is not None else os.environ.get("CS1_CHAOS", "")
    ch = {x.strip() for x in raw.replace("+", ",").split(",") if x.strip()}
    if "all" in ch: ch |= {"retriever", "llm_all"}
    return ch

class CircuitBreaker:
    """Opens after `threshold` consecutive failures; half-opens after `reset_s`."""
    def __init__(self, threshold=3, reset_s=30):
        self.threshold, self.reset_s, self.fails, self.opened_at = threshold, reset_s, 0, None
        self._l = threading.Lock()
    def allow(self):
        with self._l:
            if self.opened_at is None: return True
            if time.time() - self.opened_at >= self.reset_s: return True   # half-open trial
            return False
    def record(self, ok):
        with self._l:
            if ok: self.fails, self.opened_at = 0, None
            else:
                self.fails += 1
                if self.fails >= self.threshold: self.opened_at = time.time()
    @property
    def state(self): return "open" if self.opened_at and time.time() - self.opened_at < self.reset_s else "closed"

BREAKERS = {}
def breaker(name): return BREAKERS.setdefault(name, CircuitBreaker())
def reset_breakers(): BREAKERS.clear()

def call_with_timeout(fn, timeout_s):
    fut = _pool.submit(fn)
    try: return fut.result(timeout=timeout_s)
    except FTimeout: raise TimeoutError(f"timed out after {timeout_s}s")

def run_chain(chain, timeout_s, trace=None, kind="chain"):
    """chain = [(name, fn)]. First success wins. Returns (result, name, path, errors); raises if all fail.
    Each failure/skip is recorded as a `fallback` span so it is visible in traces."""
    errors, path = [], []
    for name, fn in chain:
        b = breaker(f"{kind}:{name}")
        if not b.allow():
            errors.append((name, "circuit_open")); path.append(f"{name}:skipped(circuit_open)")
            if trace: trace.note("fallback", kind=kind, tier=name, reason="circuit_open")
            continue
        try:
            res = call_with_timeout(fn, timeout_s); b.record(True); path.append(f"{name}:ok")
            return res, name, path, errors
        except Exception as e:
            b.record(False); errors.append((name, f"{type(e).__name__}: {e}")); path.append(f"{name}:FAILED({type(e).__name__})")
            if trace: trace.note("fallback", kind=kind, tier=name, reason=f"{type(e).__name__}: {e}"[:120])
    raise RuntimeError(f"all {kind} tiers failed: {errors}")
