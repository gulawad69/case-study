# Evaluation results

## 2026-12-12 05:08 — all split, full pipeline, llm_mode=auto

| metric | v1 | v2 | target |
|---|---|---|---|
| recall_at_1 | 0.825 | 1.000 | |
| recall_at_5 | 1.000 ✅ | 1.000 ✅ | >= 0.85 |
| precision_at_5 | 0.725 ✅ | 0.805 ✅ | >= 0.6 |
| mrr | 0.904 | 1.000 | |
| correct_idk_rate | 1.000 ✅ | 1.000 ✅ | >= 0.9 |
| false_idk_rate | 0.050 ✅ | 0.000 ✅ | <= 0.1 |
| citation_accuracy | 0.735 ❌ | 0.770 ❌ | >= 0.95 |
| groundedness | 0.943 ✅ | 0.932 ✅ | >= 0.9 |
| hallucination_rate | 0.173 ❌ | 0.250 ❌ | <= 0.05 |
| override_rate | 0.269 ❌ | 0.250 ❌ | <= 0.2 |
| conflict_surfaced_rate | 0.000 | 1.000 | |
| llm_judge_supported_rate | 0.921 | 0.900 | |
| answer_coverage | 0.895 | 0.938 | |
| p50_latency_ms | 2042 | 3790 | |
| p95_latency_ms | 2712 ✅ | 4873 ✅ | <= 5000 |
| fallback_rate | 0.019 | 0.000 | |
| cost_per_query_usd | 0.0031 | 0.0032 | |
| recall@5 by query type | access_admin=1.00, conflict=1.00, exact_code=1.00, informal=1.00, paraphrase=1.00 | access_admin=1.00, conflict=1.00, exact_code=1.00, informal=1.00, paraphrase=1.00 | |

## 2026-12-12 05:10 — all split, full pipeline, llm_mode=auto

| metric | v1 | v2 | target |
|---|---|---|---|
| recall_at_1 | 0.825 | 1.000 | |
| recall_at_5 | 1.000 ✅ | 1.000 ✅ | >= 0.85 |
| precision_at_5 | 0.725 ✅ | 0.805 ✅ | >= 0.6 |
| mrr | 0.904 | 1.000 | |
| correct_idk_rate | 1.000 ✅ | 1.000 ✅ | >= 0.9 |
| false_idk_rate | 0.150 ❌ | 0.050 ✅ | <= 0.1 |
| citation_accuracy | 0.873 ❌ | 0.906 ❌ | >= 0.95 |
| groundedness | 0.921 ✅ | 0.937 ✅ | >= 0.9 |
| hallucination_rate | 0.231 ❌ | 0.212 ❌ | <= 0.05 |
| override_rate | 0.365 ❌ | 0.269 ❌ | <= 0.2 |
| conflict_surfaced_rate | 0.000 | 1.000 | |
| llm_judge_supported_rate | 0.912 | 0.947 | |
| answer_coverage | 0.941 | 0.921 | |
| p50_latency_ms | 2197 | 3413 | |
| p95_latency_ms | 2805 ✅ | 4882 ✅ | <= 5000 |
| fallback_rate | 0.058 | 0.019 | |
| cost_per_query_usd | 0.0032 | 0.0032 | |
| recall@5 by query type | access_admin=1.00, conflict=1.00, exact_code=1.00, informal=1.00, paraphrase=1.00 | access_admin=1.00, conflict=1.00, exact_code=1.00, informal=1.00, paraphrase=1.00 | |

## 2026-12-12 05:14 — all split, full pipeline, llm_mode=auto

| metric | v1 | v2 | target |
|---|---|---|---|
| recall_at_1 | 0.825 | 1.000 | |
| recall_at_5 | 1.000 ✅ | 1.000 ✅ | >= 0.85 |
| precision_at_5 | 0.725 ✅ | 0.805 ✅ | >= 0.6 |
| mrr | 0.904 | 1.000 | |
| correct_idk_rate | 1.000 ✅ | 1.000 ✅ | >= 0.9 |
| false_idk_rate | 0.000 ✅ | 0.000 ✅ | <= 0.1 |
| citation_accuracy | 0.946 ❌ | 0.952 ✅ | >= 0.95 |
| groundedness | 0.965 ✅ | 0.959 ✅ | >= 0.9 |
| hallucination_rate | 0.000 ✅ | 0.038 ✅ | <= 0.05 |
| override_rate | 0.058 ✅ | 0.058 ✅ | <= 0.2 |
| conflict_surfaced_rate | 0.000 | 1.000 | |
| strict_lexical_unsupported_rate | 0.135 | 0.135 | |
| answer_coverage | 0.975 | 0.975 | |
| p50_latency_ms | 1799 | 3102 | |
| p95_latency_ms | 2922 ✅ | 4662 ✅ | <= 5000 |
| fallback_rate | 0.000 | 0.000 | |
| cost_per_query_usd | 0.0030 | 0.0030 | |
| recall@5 by query type | access_admin=1.00, conflict=1.00, exact_code=1.00, informal=1.00, paraphrase=1.00 | access_admin=1.00, conflict=1.00, exact_code=1.00, informal=1.00, paraphrase=1.00 | |

## 2026-12-12 05:26 — router arms (v2, all)

| metric | always_cheap | always_strong | routed |
|---|---|---|---|
| override_rate | 0.0769 | 0.0769 | 0.0577 |
| hallucination_rate | 0.0769 | 0.0769 | 0.0385 |
| groundedness | 0.9490 | 0.9676 | 0.9524 |
| answer_coverage | 0.9750 | 0.9750 | 0.9750 |
| citation_accuracy | 0.9198 | 0.9558 | 0.9585 |
| p95_latency_ms | 4634.4330 | 4666.3090 | 4335.3365 |
| cost_per_query_usd | 0.0003 | 0.0042 | 0.0029 |
| total_cost_usd | 0.0168 | 0.2176 | 0.1528 |
| route split (cheap/strong) | 47/0 | 0/47 | 16/31 |

routed vs always_strong: cost **30% lower**, override-rate delta -1.9 pts (negative = routed better), p95 4335 vs 4666 ms
routed->cheap but needed human override (misroutes): none

## 2026-12-12 05:41 — test split, full pipeline, llm_mode=auto

| metric | v1 | v2 | target |
|---|---|---|---|
| recall_at_1 | 0.789 | 1.000 | |
| recall_at_5 | 1.000 ✅ | 1.000 ✅ | >= 0.85 |
| precision_at_5 | 0.768 ✅ | 0.874 ✅ | >= 0.6 |
| mrr | 0.886 | 1.000 | |
| correct_idk_rate | 1.000 ✅ | 1.000 ✅ | >= 0.9 |
| false_idk_rate | 0.000 ✅ | 0.000 ✅ | <= 0.1 |
| citation_accuracy | 0.970 ✅ | 0.981 ✅ | >= 0.95 |
| groundedness | 0.989 ✅ | 0.951 ✅ | >= 0.9 |
| hallucination_rate | 0.000 ✅ | 0.000 ✅ | <= 0.05 |
| override_rate | 0.040 ✅ | 0.000 ✅ | <= 0.2 |
| conflict_surfaced_rate | 0.000 | 1.000 | |
| strict_lexical_unsupported_rate | 0.040 | 0.160 | |
| answer_coverage | 1.000 | 1.000 | |
| p50_latency_ms | 2008 | 3317 | |
| p95_latency_ms | 2717 ✅ | 4530 ✅ | <= 5000 |
| fallback_rate | 0.000 | 0.000 | |
| cost_per_query_usd | 0.0028 | 0.0028 | |
| recall@5 by query type | conflict=1.00, exact_code=1.00, informal=1.00, paraphrase=1.00 | conflict=1.00, exact_code=1.00, informal=1.00, paraphrase=1.00 | |

## 2026-12-12 05:49 — router arms (v2, all)

| metric | always_cheap | always_strong | routed |
|---|---|---|---|
| override_rate | 0.0769 | 0.0577 | 0.0769 |
| hallucination_rate | 0.0769 | 0.0385 | 0.0577 |
| groundedness | 0.9541 | 0.9635 | 0.9522 |
| answer_coverage | 0.9750 | 0.9750 | 0.9750 |
| citation_accuracy | 0.9602 | 0.9778 | 0.9856 |
| p95_latency_ms | 4518.2850 | 4754.4375 | 4409.8015 |
| cost_per_query_usd | 0.0003 | 0.0042 | 0.0030 |
| total_cost_usd | 0.0171 | 0.2195 | 0.1535 |
| route split (cheap/strong) | 47/0 | 0/47 | 16/31 |

routed vs always_strong: cost **30% lower**, override-rate delta +1.9 pts (negative = routed better), p95 4410 vs 4754 ms
routed->cheap but needed human override (misroutes): ['G003']
