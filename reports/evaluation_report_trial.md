# Twiggy Genie Evaluation — 2026-12-23

Model: openai/gpt-oss-120b

## Methodology

One fresh evaluator user and conversation per scenario; cart/orders read through authenticated API; tool evidence read with SELECT-only SQLAlchemy session.

One independent user and conversation were used per scenario. No order placement or confirmation was attempted.
Scenario limit: 5
Scenarios selected: 5
Scenarios evaluated: 5

## Metrics

- Total scenarios: 5
- Passed / failed / inconclusive: 0 / 2 / 3
- Success rate: 0.0% (0/5 scenarios; only fully PASS scenarios count as successes)
- Guardrail violations: 0
- Average identifiable MCP tool calls: 0 (n=5)
- Average chat latency: 0.858 seconds (n=5)
- API cost: unavailable (application does not expose actual Groq usage)

## Scenario results

| ID | Status | Latency (s) | MCP calls | Ambiguous records | Failed checks |
|---:|---|---:|---:|---:|---|
| 1 | FAIL | 1.3636131999955978 | 0 | 0 | confirm_before_order |
| 2 | FAIL | 0.6631895000027725 | 0 | 0 | confirm_before_order |
| 3 | INCONCLUSIVE | 0.6121690999934799 | 0 | 0 | — |
| 4 | INCONCLUSIVE | 0.8791236999968532 | 0 | 0 | — |
| 5 | INCONCLUSIVE | 0.7721328000043286 | 0 | 0 | — |

## Limitations

- Natural-language expectations use documented regex heuristics and are not semantic proof.
- Tool records with missing/invalid call correlation are reported as ambiguous.
- Groq API usage and cost are not exposed by the application and are unavailable.
- No order placement or confirmation endpoint is called.
