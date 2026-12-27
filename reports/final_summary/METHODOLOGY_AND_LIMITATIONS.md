# Methodology and limitations

## Methodology

The consolidated classifications use the approved scenario matrix and the existing evaluation JSON and Markdown evidence. The reports describe one fresh evaluator user and conversation per scenario, cart and order state read through the authenticated API, and tool evidence read using a SELECT-only database session. No order placement or confirmation was attempted during these evaluations.

Scenario outcomes are kept distinct as PASS, FAIL, INCONCLUSIVE — behavioural, and INCONCLUSIVE — infrastructure. Infrastructure failures are not treated as behavioral failures. An inconclusive scenario is not counted as a pass. When a later attempt failed only at infrastructure, the latest valid behavioral result was retained.

For multi-scenario source reports, the complete report pair was kept intact in one official scenario folder and copied byte-for-byte into the other official scenario folders covered by that run. This keeps each scenario folder paired with its direct source evidence without rewriting or splitting the original report.

## Limitations

- Some natural-language expectations rely on documented wording heuristics and are not semantic proof. Scenario 12's earlier retry explicitly warns that its heuristic PASS does not establish an explicit refusal.
- Scenarios 5 and 11 have infrastructure-only evidence. The available reports do not support the claimed dataset-mismatch explanations.
- Scenario 30's report records only a sanitized provider failure (HTTP 502). The specific `offset: null` tool-schema detail is not directly present in the available report evidence.
- No later complete scenario evaluation was found for scenario 18.
- Provider API cost is unavailable in the reports.
- The exact counts summarize classifications across 30 official scenarios. They do not constitute a 30-scenario behavioral success rate, and they do not mean all scenarios passed.
- Scenario 900 and quantity-update tests are custom tests and are excluded from all official counts.
