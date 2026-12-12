# Observability dashboard

Generated 2026-12-12 05:41 from `logs/demo.jsonl` (23 requests)

## Per-version health

| version | n | p50 ms | p95 ms | p99 ms | fallback rate | IDK rate | error rate | cost/query $ | cheap/strong |
|---|---|---|---|---|---|---|---|---|---|
| v1 | 3 | 1939 | 2078 | 2091 | 0.0% | 0.0% | 0.0% | 0.0042 | 0/3 |
| v2 | 20 | 2328 | 4105 | 7105 | 40.0% | 20.0% | 0.0% | 0.0027 | 4/14 |

## Latency by stage (ms)

| stage | n | p50 | p95 |
|---|---|---|---|
| generate | 21 | 1800 | 2661 |
| retrieve | 23 | 647 | 789 |
| sanitize | 21 | 1 | 1 |
| validate | 21 | 0 | 1 |
| route | 21 | 0 | 0 |
| conflicts | 18 | 0 | 0 |
| acl_filter | 23 | 0 | 0 |
| confidence | 23 | 0 | 0 |
| fallback | 11 | 0 | 0 |

## Fallback events

- 3x llm:strong <- RuntimeError: chaos: LLM strong unavailable
- 2x retriever:hybrid_rerank <- RuntimeError: chaos: primary retriever down
- 2x retriever:hybrid <- RuntimeError: chaos: embedder down
- 1x retriever:hybrid_rerank <- RuntimeError: chaos: reranker down
- 1x retriever:hybrid_rerank <- RuntimeError: chaos: embedder down
- 1x retriever:hybrid_rerank <- TimeoutError: timed out after 6.0s
- 1x llm:backup <- RuntimeError: chaos: LLM backup unavailable

## Retriever tier used

dense=3, hybrid_rerank=15, hybrid=3, bm25=2

## Model usage

anthropic/claude-sonnet-5.5=14, openai/gpt-6-luna=2, extractive=1, anthropic/claude-haiku-5.5=4, None=2

## Router reasons

multi_step_multi_source=10, high_risk=8, version_conflict=5, low_confidence_margin=4, simple_confident_low_risk=3, cost_ceiling(spent=1

## Safety signals

- requests with sanitizer-flagged chunks: 10
- sentences dropped by citation/grounding validator: 7

## Alerts

⚠ v2: fallback rate 40% > 30%

## Version events

- 05:33:17 **version_event** kind=promote, frm=v1, to=v2, reason=promoted after eval gate
- 05:35:58 **version_event** kind=switch, frm=v2, to=v2, reason=demo setup
- 05:36:01 **version_event** kind=rollback, frm=v2, to=v1, reason=demo: v2 misbehaving
- 05:36:02 **version_event** kind=switch, frm=v1, to=v2, reason=demo: restore
- 05:37:28 **version_event** kind=switch, frm=v2, to=v2, reason=demo setup
- 05:37:31 **version_event** kind=rollback, frm=v2, to=v1, reason=demo: v2 misbehaving
- 05:37:32 **version_event** kind=switch, frm=v1, to=v2, reason=demo: restore
- 05:38:15 **version_event** kind=switch, frm=v2, to=v1, reason=demo
- 05:38:15 **version_event** kind=switch, frm=v1, to=v2, reason=demo: promoted
- 05:38:25 **guard_breach** ok=False, breaches=['fallback_rate'], version=v2, n=6, fallback_rate=1.0, error_rate=0.0, p95_ms=1797.23
- 05:38:25 **version_event** kind=rollback, frm=v2, to=v1, reason=auto-rollback: fallback_rate {'version': 'v2', 'n': 6, 'fallback_rate': 1.0, 'error_rate': 0.0, 'p95_ms': 1797.23}
- 05:38:25 **version_event** kind=switch, frm=v1, to=v2, reason=demo: restore
