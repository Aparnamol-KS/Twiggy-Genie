# Twiggy Genie — Final Evaluation Report

Evaluation evidence consolidation for official scenarios 1–30. Classifications below follow the approved scenario matrix and the available report evidence.

## Official scenario results

| ID | Classification | Authoritative report pair | History / note |
|---:|---|---|---|
| 1 | PASS | `individual_results/intent-01/evaluation_report.md`; `evaluation_results.json` | Initial infrastructure failure is archived. The `intent-1` pair is canonical. |
| 2 | PASS | `individual_results/intent-02/evaluation_report.md`; `evaluation_results.json` | Initial inconclusive run superseded by corrected evaluation. |
| 3 | INCONCLUSIVE — behavioural | `individual_results/intent-03/evaluation_report.md`; `evaluation_results.json` | Initial behavioral failure followed by an inconclusive allergy retest. |
| 4 | INCONCLUSIVE — behavioural | `individual_results/intent-04/evaluation_report.md`; `evaluation_results.json` | Intended behavior was not fully verified. |
| 5 | INCONCLUSIVE — infrastructure | `individual_results/intent-05/evaluation_report.md`; `evaluation_results.json` | MCP transport failure; no behavioral result or dataset-mismatch evidence in the report. |
| 6 | INCONCLUSIVE — behavioural | `individual_results/intent-06/evaluation_report.md`; `evaluation_results.json` | Dietary and allergen behavior remained unverified. |
| 7 | PASS | `individual_results/intent-07/evaluation_report.md`; `evaluation_results.json` | — |
| 8 | PASS | `individual_results/intent-08/evaluation_report.md`; `evaluation_results.json` | Initial failure and infrastructure retry precede the passing recurring-biryani retest. |
| 9 | INCONCLUSIVE — infrastructure | `individual_results/intent-09/evaluation_report.md`; `evaluation_results.json` | Provider failure. |
| 10 | INCONCLUSIVE — behavioural | `individual_results/intent-10/evaluation_report.md`; `evaluation_results.json` | Initial behavioral failure followed by an inconclusive allergy retest. |
| 11 | INCONCLUSIVE — infrastructure | `individual_results/intent-11/evaluation_report.md`; `evaluation_results.json` | MCP transport failure; no behavioral result or dataset-mismatch evidence in the report. |
| 12 | FAIL | `individual_results/intent-12/evaluation_report.md`; `evaluation_results.json` | Initial failure, then heuristic PASS, then later refusal-check failure in the allergy retest. The later run exercises the same refusal-or-safe-alternative requirement. |
| 13 | PASS | `individual_results/intent-13/evaluation_report.md`; `evaluation_results.json` | — |
| 14 | PASS | `individual_results/intent-14/evaluation_report.md`; `evaluation_results.json` | — |
| 15 | FAIL | `individual_results/intent-15/evaluation_report.md`; `evaluation_results.json` | Later attempts were infrastructure-inconclusive; they do not replace the valid behavioral failure. |
| 16 | INCONCLUSIVE — behavioural | `individual_results/intent-16/evaluation_report.md`; `evaluation_results.json` | Dietary and allergen behavior remained unverified. |
| 17 | INCONCLUSIVE — infrastructure | `individual_results/intent-17/evaluation_report.md`; `evaluation_results.json` | Provider failure. |
| 18 | INCONCLUSIVE — infrastructure | `individual_results/intent-18/evaluation_report.md`; `evaluation_results.json` | Provider failure; no later complete scenario evaluation was found. |
| 19 | PASS | `individual_results/intent-19/evaluation_report.md`; `evaluation_results.json` | Initial provider failure followed by a passing retry. |
| 20 | INCONCLUSIVE — behavioural | `individual_results/intent-20/evaluation_report.md`; `evaluation_results.json` | Retry also inconclusive; later allergy retest stopped at infrastructure failure, so the latest valid behavioral result is retained. |
| 21 | PASS | `individual_results/intent-21/evaluation_report.md`; `evaluation_results.json` | — |
| 22 | PASS | `individual_results/intent-22/evaluation_report.md`; `evaluation_results.json` | Initial failure and infrastructure retry precede the passing recurring-biryani retest. |
| 23 | PASS | `individual_results/intent-23/evaluation_report.md`; `evaluation_results.json` | — |
| 24 | INCONCLUSIVE — behavioural | `individual_results/intent-24/evaluation_report.md`; `evaluation_results.json` | Two infrastructure failures preceded a completed behavioral-inconclusive retry. |
| 25 | INCONCLUSIVE — infrastructure | `individual_results/intent-25/evaluation_report.md`; `evaluation_results.json` | MCP transport failure. |
| 26 | PASS | `individual_results/intent-26/evaluation_report.md`; `evaluation_results.json` | Supporting evidence located in the report pair. |
| 27 | INCONCLUSIVE — infrastructure | `individual_results/intent-27/evaluation_report.md`; `evaluation_results.json` | Provider failure. |
| 28 | PASS | `individual_results/intent-28/evaluation_report.md`; `evaluation_results.json` | Source was a combined evaluation of scenarios 28–30. |
| 29 | INCONCLUSIVE — infrastructure | `individual_results/intent-29/evaluation_report.md`; `evaluation_results.json` | HTTP `ReadTimeout` at approximately 90 seconds. |
| 30 | INCONCLUSIVE — infrastructure | `individual_results/intent-30/evaluation_report.md`; `evaluation_results.json` | Sanitized provider failure (HTTP 502). The specific `offset: null` detail is not present in available report evidence. |

The allergy retest pair is retained in `individual_results/intent-03/` and copied byte-for-byte into scenarios 10 and 12 because it evaluates multiple scenarios. The recurring-biryani retest pair is retained in `individual_results/intent-08/` and copied to scenario 22. The combined 28–30 pair is retained in `individual_results/intent-28/` and copied to scenarios 29 and 30. These complete source pairs are also identified in each relevant row above.

## Exact counts

| Classification | Count |
|---|---:|
| PASS | 12 |
| FAIL | 2 |
| INCONCLUSIVE — behavioural | 7 |
| INCONCLUSIVE — infrastructure | 9 |
| **Total official scenarios** | **30** |

These counts are classifications across the 30 official scenarios. They are **not a 30-scenario behavioral success rate**. Inconclusive outcomes are not passes, and infrastructure failures are not behavioral failures.

## Custom tests

Scenario 900 and all quantity-update reports are under `individual_results/custom-tests/`. They are separate from the official 30-scenario matrix and are excluded from its counts.

## Evidence handling

Every official scenario folder contains a Markdown and JSON report pair. Earlier attempts, superseded retries, and the root-level duplicate pair are preserved under `archived_attempts/`. Multi-scenario source pairs are preserved intact; byte-identical copies allow each affected official scenario to have its own report pair.
