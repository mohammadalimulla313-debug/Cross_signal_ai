# Batch 2 operational evaluation

Reproduce from repository root in PowerShell with the backend virtual environment active. These commands regenerate only Batch 2 results. The recorded commit identifies the base revision. The uncommitted Batch 2 source is also required.

```powershell
$env:DEFAULT_PHONE_REGION='IN'
$env:SEMANTIC_PROVIDER='tfidf'
python backend/tests/evaluation_3b3/validate_dataset.py
python backend/tests/evaluation_batch2/validate.py
python -m pytest -q backend/tests/evaluation_batch2/run_batch.py
python backend/tests/evaluation_batch2/summarize.py
```

Each workspace uses temporary SQLite and storage with network blocked and threat intelligence disabled. The operational provider was tfidf-word-char-cosine-v1 with the contextual retrieval route. No real transformer was tested. Each run saves all pair predictions and campaign memberships before offline scoring. The 36-pair and three 12-pair fixtures have labels only for nominated pairs. Their unrelated combinations are excluded from metrics. Timestamp gaps between scenarios are 90 and 30 days respectively. Only the two population datasets have campaign labels. Only the new dataset has language labels.

See metrics.csv for all slices and metrics.json for campaign counts, settings and timings. Null or blank denotes an undefined rate. Each language slice counts pairs with at least one endpoint in that language, so slices overlap. The new population has no same-channel positives. Retrieval recall counts positives reaching weighted scoring. Final recall counts only active direct links. Complete direct recovery requires all three links, connected requires at least two. Inferred recovery requires all three reports together in a campaign returned by the default campaign service. A merge means two or more different nonempty campaign IDs in one group.

| Population | Retrieved positives | Direct positives | Complete direct | Complete inferred | Mixed inferred groups | Correlation seconds | Prediction phase seconds |
|---|---:|---:|---:|---:|---:|---:|---:|
| Existing Batch 1 | 33/90 | 33/90 | 7/30 | unmeasured | unmeasured | 0.221 | 0.919 |
| Existing Batch 2 | 55/90 | 33/90 | 7/30 | 4/30 | 0 | 0.288 | 0.998 |
| Independent Batch 2 | 68/135 | 53/135 | 15/45 | 15/45 | 0 | 0.381 | 1.402 |

The extra retrieval on the existing corpus produced no net gain in direct recall. Conservative campaign grouping can omit complete direct triangles because the campaign score gate and bridge restrictions are separate. Neither population had a legitimate report in an inferred group. Two false positives occurred on the earlier semantic fixture. Recall and F1 targets were missed on both populations. No tuning followed independent evaluation.

Each Batch 2 run used eight correlation SELECTs and seven campaign SELECTs. Timings are single instrumented runs. Batch 2 prediction time includes campaign generation, unlike Batch 1. Offline scoring and test setup are excluded. The constant SELECT counts do not imply constant processing time. Pair enumeration and dense similarity storage still scale quadratically with selected reports.
