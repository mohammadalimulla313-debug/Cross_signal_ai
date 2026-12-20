# Independent operational evaluation · 3B.3B

On dataset 3B.3A-1.0 the engine returned 18 active candidates, 15 correct. It missed 75 of 90 true links. Every true positive shared a mailbox and its derived domain. The three false positives formed a triangle across two unrelated campaigns and a legitimate report on one fictional host.

## Reproduction

From the repository root at production revision `be7ce142dccfc4f5d888584761fb9e8010640f69`, use the existing backend virtual environment (Python 3.11.9, scikit-learn 1.9.1). Retain these evaluation scripts alongside that revision. PowerShell commands below overwrite results on rerun. Preserve the original results separately for comparison.

```powershell
$py = 'backend/.venv/Scripts/python.exe'
$dir = 'backend/tests/evaluation_3b3'
& $py "$dir/validate_dataset.py"
& $py -m pytest -q -s "$dir/run_evaluation.py"
& $py "$dir/calculate_metrics.py"
& $py "$dir/validate_dataset.py"
& $py -m pytest -q backend/tests
```

The first pytest invocation explicitly selects a harness outside normal suite discovery. It uses the existing temporary SQLite, model and file fixtures, blocked networking, disabled bootstrap and optional-model isolation. Only the channel, content and timestamp vary on ingestion. All filenames and source fields are constant. UTC conversion preserves the IST instant through SQLite and was checked on reload. No external or cached threat intelligence was available. No simulated hits were supplied.

Production ran once over 120 reports, under the default 250-report limit. A Python profiling callback observed the production weighted-score returns and rejection reasons. The persisted active candidate status determines the prediction. The external ID mapping is kept outside production. Only after saving predictions does the separate metrics script join the private keys. It checks the entire unordered pair universe against the validated labels. The IDs in each pair and channel names are independently sorted. Shared entities in the CSV are the raw intersection of normalized linked entities, so a derived email domain may appear beside its mailbox.

The engine used tfidf-word-char-cosine-v1 with word and character cosine weights 0.65 and 0.35, regex and lexicon extraction including reference contextual rules, no spaCy and no sentence transformer. The operational weights for exact match, global rarity, semantics, time and intelligence were 0.36, 0.22, 0.22, 0.12 and 0.08. Minimum 0.18, time window 72 hours, priority boundaries 0.68, 0.42 and 0.22. The semantic prefilter is 0.35 without eligible shared evidence. No configuration was tuned.

## Pair results

|Scope|N|TP|TN|FP|FN|Precision %|Recall %|F1 %|Accuracy %|Specificity %|FPR %|FNR %|Balanced accuracy %|MCC|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|Overall|7140|15|7047|3|75|83.33|16.67|27.78|98.91|99.957|0.043|83.33|58.31|0.370|
|All negative|7140|0|7050|0|90|undefined|0|0|98.74|100|0|100|50|undefined|
|Cross|4800|11|4734|0|55|100|16.67|28.57|98.85|100|0|83.33|58.33|0.406|
|Same|2340|4|2313|3|20|57.14|16.67|25.81|99.02|99.870|0.130|83.33|58.27|0.305|
|Email + SMS|1600|7|1578|0|15|100|31.82|48.28|99.06|100|0|68.18|65.91|0.561|
|Email + call|1600|2|1578|0|20|100|9.09|16.67|98.75|100|0|90.91|54.55|0.300|
|SMS + call|1600|2|1578|0|20|100|9.09|16.67|98.75|100|0|90.91|54.55|0.300|
|Email + email|780|2|769|3|6|40|25|30.77|98.85|99.611|0.389|75|62.31|0.311|
|SMS + SMS|780|1|772|0|7|100|12.5|22.22|99.10|100|0|87.5|56.25|0.352|
|Call + call|780|1|772|0|7|100|12.5|22.22|99.10|100|0|87.5|56.25|0.352|

The baseline has no predicted positives, so precision and MCC have zero denominators. F1 uses the count formula. Only 19 pairs have comparable final scores. The other 7,121 stopped before weighted scoring. Missing components are blank. No AP or PR-AUC was computed.

## Campaigns and scenarios

Three campaigns had all three direct links (10%). The same three were connected by at least two correct links (10%). None had exactly two links. Six had one link and 21 had zero. Ten non-singleton connected components were built solely from the candidate graph. One mixed two unrelated campaigns with a legitimate report. There was one erroneous inter-campaign edge and two edges involving the same legitimate report (one of 30 affected).

Each scenario contributed nine true pairs. Loan and scholarship each recovered 4 (44.44%), government subsidy 3 (33.33%), recruitment 2 (22.22%), legal and investment 1 each (11.11%). Banking/KYC, UPI, courier and e-commerce recovered zero. There are no verified language labels, so no language-specific claim is supported.

## Error review

- All three email false positives were accepted on chitbox.invalid. Different document paths served unrelated loan, return and public-consultation purposes. Each had exact 0.6, rarity 0.716 and intelligence 0. The loan/return pair had semantic 0.1397, temporal 0.7177 and final 0.4904. The two legitimate-report links scored 0.4386 and 0.4291.
- Of 75 misses, 74 failed the prefilter. The airport trainee email/SMS used domestic and +91 versions of a spaced dummy number. No shared entity was present. Semantic similarity was 0.3493 and no final score was calculated.
- The salary advance email/SMS pair shared visible host/path text but no extracted entity. Only one URL included a scheme. Bare .invalid hosts are outside the extractor's bare-domain suffix list. Exact and rarity were 0, semantic 0.3684, temporal 0.9177, intelligence 0 and final 0.1912. The independent text corroboration rule rejected it.
- Manual review of missed pairs found 13 sharing a dummy phone suffix, 13 sharing a visible .invalid host and 10 sharing a repeated reference-like string. These are post-evaluation observations about text, not credited engine evidence. See false_negatives.csv and false_positives.csv for every error and its source IDs.

## Measurements and limits

Instrumented ingestion took 1.241 s including 0.023 s of extraction. Correlation took 0.586 s. Prediction phase through CSV export took 2.021 s. Offline validation and analysis through table export took 0.245 s. Combined measured active time was 2.267 s, excluding interpreter and fixture startup, time between commands, final JSON serialization and report writing. SQL SELECT counts were 423 for ingestion, 8 for correlation and 5 for verification/export. Startup and preflight checks are outside that counter. Peak Windows working set observed for the pytest process through prediction was 243,089,408 bytes including libraries and fixtures. Profiling adds overhead. This is one run. The separate backend suite passed 106 tests with nine warnings.

The 3B.2C benchmark had 18 positives among 36 selected pairs, precision 100%, recall 94.44%, F1 97.14% and accuracy 97.22%. Here only 1.26% of exhaustive pairs are positive. Accuracy beats always predicting negative by 0.17 percentage points. The two corpora differ in difficulty, channel content, indicator formats and prevalence. These results do not isolate a change in the algorithm. Shared reports make pair outcomes dependent. Synthetic phone formats, reserved hosts, uniformly sampled timestamps and fixed three-member campaigns limit external validity. No production changes were made.
