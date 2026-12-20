# Batch 3 operational checks

Reproduce from repository root in PowerShell with the same uncommitted backend sources. The commit in each run.json identifies the base. The commands refresh Batch 3 outputs only.

```powershell
$env:DEFAULT_PHONE_REGION='IN'
$env:SEMANTIC_PROVIDER='tfidf'
$env:CROSSSIGNAL_BATCH3='1'
$py = '.\backend\.venv\Scripts\python.exe'
& $py backend/tests/evaluation_3b3/validate_dataset.py
& $py backend/tests/evaluation_batch2/validate.py
& $py -m pytest -q backend/tests/evaluation_batch2/run_batch.py
& $py backend/tests/evaluation_batch2/summarize.py
```

The tests block network access and replace database, upload and model locations. The six corpora run in separate workspaces. Offline scoring revalidates the frozen populations. Only nominated pairs have truth in the original and three smaller fixtures. The built-in API benchmark uses its existing suspicious-report subset in separate in-memory SQLite. Its operational method reads candidate status, with no fabricated scores for rejected pairs or simulated TI. The comparative methods are diagnostic only. The API benchmark is separate from classifier training.

| Dataset | TP | TN | FP | FN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Built-in API | 7 | 59 | 0 | 0 | 100% | 100% | 100% |
| Original | 17 | 18 | 0 | 1 | 100% | 94.44% | 97.14% |
| Corroboration | 5 | 6 | 0 | 1 | 100% | 83.33% | 90.91% |
| Semantic | 5 | 4 | 2 | 1 | 71.43% | 83.33% | 76.92% |
| References | 5 | 6 | 0 | 1 | 100% | 83.33% | 90.91% |
| Existing | 33 | 7050 | 0 | 57 | 100% | 36.67% | 53.66% |
| Independent | 53 | 15975 | 0 | 82 | 100% | 39.26% | 56.38% |

The six prior benchmark confusion matrices were unchanged. Genuine pairs reaching weighted scoring rose from 55 to 59 of 90 and 68 to 72 of 135. That leaves 31 and 63 lost at filtering and 26 and 19 lost after retrieval. No independent examples were used for tuning. The independent corpus was previously observed in Batch 2. It is synthetic, with only cross-channel positives. Language slices include either endpoint and overlap.

Direct three-link recovery stayed at 7/30 and 15/45. Campaign-service coverage of complete groups rose from 4 to 7 and remained 15 respectively, with no mixed campaigns or legitimate members. Graph membership never changes the direct metrics.

All runs used tfidf-word-char-cosine-v1 with contextual retrieval, regex and lexicon extraction. No learned multilingual embedding or spaCy English model was measured. Correlation took 0.497 and 0.950 seconds respectively, up from 0.288 and 0.381 seconds in single instrumented Batch 2 runs. Eight correlation and seven campaign SELECTs each. See metrics.json for measured timings, counts and settings, metrics.csv for slice results and builtin.json for the API result. Blank rates have zero denominators.
