"""Explicit pytest runner. No labels are passed to predict()."""
import csv
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from backend.tests.evaluation_3b3.run_evaluation import predict

ROOT = Path(__file__).resolve().parent
BATCH3 = os.environ.get("CROSSSIGNAL_BATCH3") == "1"
OUTPUT = ROOT / ("results_batch3" if BATCH3 else "results_batch2")


def paired(name):
    from backend.tests.test_cross_channel_baseline import PAIRS
    from backend.tests.held_out_corroboration import HELD_OUT
    from backend.tests.frozen_semantic import FROZEN as SEMANTIC
    from backend.tests.frozen_references import FROZEN as REFERENCES
    return dict(original=PAIRS, corroboration=HELD_OUT, semantic=SEMANTIC, references=REFERENCES)[name]


@pytest.mark.parametrize("name", ["original","corroboration","semantic","references","existing","independent"])
def test_batch(test_client, name):
    if name in ("independent","existing"):
        source = ROOT if name=="independent" else ROOT.parent / "evaluation_3b3"
        with (source / "reports.csv").open(encoding="utf8", newline="") as stream:
            rows = list(csv.DictReader(stream))
        assert len(rows) == (180 if name=="independent" else 120)
    else:
        rows = []
        for i,p in enumerate(paired(name)):
            for j,text in enumerate([p.left,p.right]):
                time = datetime(2025,1,1,tzinfo=timezone.utc) + timedelta(
                    days=i*(90 if name=="original" else 30), hours=j*p.hours)
                rows.append(dict(report_id=f"{2*i+j:03}", report_timestamp=time.isoformat(),
                                 channel=p.channels[j], original_content=text))
    predict(test_client, rows, OUTPUT/name, infer_groups=True)

@pytest.mark.skipif(not BATCH3, reason="Additional Batch 3 operational service check")
def test_builtin(test_client):
    client, _ = test_client
    token = client.post("/api/auth/login", json={"email": "investigator@crosssignal.ai",
                                                "password": "Investigator@123"}).json()["access_token"]
    response = client.post("/api/evaluation/run", headers={"Authorization": "Bearer " + token})
    assert response.status_code == 200
    report = response.json()
    assert report["relationship_ablation"][-1]["threshold"] is None
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT/"builtin.json").write_text(json.dumps(report, indent=2), encoding="utf8")
