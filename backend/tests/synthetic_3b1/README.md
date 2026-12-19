# Task 3B.1 synthetic baseline

From the repository root run
`backend/.venv/Scripts/python.exe -m pytest -q -s backend/tests/test_cross_channel_baseline.py backend/tests/test_cross_channel_regression.py`.
Compare the printed CSV to pairs.csv. The snapshot is historical and tests never overwrite it.

The isolated test database contains 72 synthetic reports. Each of the three mixed channel combinations has four related and four unrelated pairs. Each single channel has two of each. Only 36 of 2,556 comparisons are labelled. These measurements describe that sample only.

The production TF-IDF fallback uses the full corpus. A pair needs a shared URL, domain, phone, email or organisation, or similarity >= 0.35. The default weighted score must then reach 0.18 for a candidate. Priority and channel do not control acceptance. No analyst confirmation is implied. TI was disabled with an empty cache.

In pairs.csv shared includes all extracted overlaps, even amounts. saved_evidence contains persisted shared indicators after deduplication. Empty scores mean the prefilter stopped evaluation. Empty priority means no candidate.

|Group|TP|TN|FP|FN|Precision|Recall|F1|Accuracy|FPR|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|All|14|8|10|4|58.33%|77.78%|66.67%|61.11%|55.56%|
|Cross|9|5|7|3|56.25%|75.00%|64.29%|58.33%|58.33%|
|Same|5|3|3|1|62.50%|83.33%|71.43%|66.67%|50.00%|

Six false positives shared only common indicators. Timing helped even when bank similarity was zero. Four others shared only similar wording and timing. All four misses used campaign references outside the extractor vocabulary. For 3B.2 test contextual reference extraction and require corroboration for weak matches. Preserve the voucher positive when testing any restriction on semantic matches.
