# 3B.4A phone evaluation

The isolated operational evaluation processed 120 reports and 7,140 pairs using the uncommitted phone changes on the HEAD recorded in run.json. The workspace region was explicitly IN. The checked-in default remains unspecified. The original 3B.3B results and 3B.3A data were preserved. The three source checksums matched before and after.

The 3B.3C phone probes in phone_coverage.csv compare archived extraction against this run. Eight Indian-shaped examples increased from four complete matches to eight, all now sharing one +91 key. Eight invalid leading-zero controls decreased from four to zero. These test syntax only. Four frozen reports previously had compact dummy phone hits in the diagnostic review. No phone entities were emitted in the new evaluation. Invalid dummy numbers provide no valid basis to claim recovered links.

Comparison by opaque pair ID found zero classification changes and identical component and final scores. One explanation changed the order of its email and domain. Both runs produced TP 15, TN 7,047, FP 3, FN 75, precision 83.33%, recall 16.67%, F1 27.78%. Three campaigns were fully recovered and connected, six had one link and 21 had none.

## Reproduction

From the repository root in a fresh PowerShell session run the following. The output switch is required to protect the baseline. The two scripts regenerate the operational output and metrics. The comparison files are snapshots against the archived probes and predictions.

```powershell
$env:CROSSSIGNAL_EVAL_3B4A = '1'
$env:DEFAULT_PHONE_REGION = 'IN'
$py = 'backend/.venv/Scripts/python.exe'
$dir = 'backend/tests/evaluation_3b3'
& $py "$dir/validate_dataset.py"
& $py -m pytest -q "$dir/run_evaluation.py"
& $py "$dir/calculate_metrics.py"
& $py "$dir/validate_dataset.py"
```

## Historical identity

Existing rows retain their original entity IDs and keys. Unchanged explicit international keys can still match. Legacy nanp-prefixed local keys do not equal local: or +91 keys. Rescoring alone cannot reconcile them. Before any future re-extraction, review region provenance, reparse original occurrences, preview splits and collisions, and preserve analyst decisions and historical evidence. No backfill was executed.
