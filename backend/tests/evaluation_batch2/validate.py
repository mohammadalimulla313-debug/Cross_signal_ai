"""Read-only structural and SHA-256 checks for the independent corpus."""
import csv
import json
from collections import Counter
from hashlib import sha256
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(name):
    with (ROOT / name).open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def validate():
    meta = json.loads((ROOT / "manifest.json").read_text())
    for name, digest in meta["sha256"].items():
        assert sha256((ROOT / name).read_bytes()).hexdigest() == digest
    reports = read("reports.csv")
    assert len(reports) == len({r["original_content"].casefold() for r in reports}) == 180
    assert Counter(r["channel"] for r in reports) == dict.fromkeys(["email","sms","call_transcript"],60)
    labels = read("membership.csv")
    assert len(labels) == 180
    groups = {r["report_id"]:r["campaign_id"] for r in labels}
    assert len(groups) == 180 and set(groups) == {r["report_id"] for r in reports}
    assert set(labels[0]) == {"report_id","campaign_id","language"}
    assert Counter(r["language"] for r in labels) == dict.fromkeys(["English","Hindi","Hinglish"],60)
    counts = Counter(groups.values())
    assert counts.pop("") == 45 and len(counts) == 45 and set(counts.values()) == {3}
    expected = [(a,b,str(int(bool(groups[a]) and groups[a]==groups[b]))) for a,b in combinations(sorted(groups),2)]
    assert expected == [(r["report_a_id"],r["report_b_id"],r["related"]) for r in read("ground_truth.csv")]
    assert sum(int(t) for _,_,t in expected)==135
    return meta


if __name__ == "__main__":
    print(validate())
