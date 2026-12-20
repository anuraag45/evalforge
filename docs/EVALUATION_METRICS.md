# Metric definitions
All metrics are version 1.0; unavailable evidence produces null and is omitted from aggregate means. A score of zero is a measured result. Quality scores range from 0 to 1. Lower is better for latency, tokens and cost.

| Metric | Formula / evidence |
|---|---|
| Exact match | 1 if text equals reference, otherwise 0 |
| Normalized exact match | Unicode NFKC, case folding and word tokenization, then equality |
| Token F1 | Twice the multiset intersection count divided by total token counts; both empty = 1 |
| JSON schema | 1 if parsed output satisfies Draft 2020-12 schema, 0 for invalid output |
| Recall@K | Relevant unique IDs in first K / number of expected relevant IDs |
| Reciprocal rank (registry ID `mrr`) | Inverse position of the first relevant document, 0 when retrieval was performed and no relevant document was found. The mean across evaluated cases is MRR |
| Citation precision | Unique valid cited IDs / unique cited IDs; no citations = unavailable |
| Citation recall | Expected citations found / expected citation IDs |
| Tool accuracy | One-to-one matching of names and applicable arguments / max(expected, observed); both empty = 1 |
| Latency | Provider wall-clock request duration in milliseconds |
| Tokens | Provider-reported input plus output tokens |
| Cost | Token counts times input/output price per million / 1,000,000 |

Judge metrics use a structured score, evidence and explanation. The rubric is in the system message; candidate text and retrieval context are JSON data. Invalid responses produce null, with invalid-response evidence. Missing output or an invalid schema is unscored. Custom rubric versions are immutable and may use a separate judge provider, whose settings are copied into the run. Judges are probabilistic and require live provider configuration. Fixture data has simulated token counts and configurable simulated pricing.

Aggregations report count, mean, median, nearest-rank P95, sum and distributions. Comparisons validate dataset version, metric version and retrieval K. No significance claims are made.
