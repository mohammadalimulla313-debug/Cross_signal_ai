"""Offline scoring of saved predictions only. No application imports."""
import csv
import json
import math
import os
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from time import perf_counter

from validate_dataset import validate

ROOT = Path(__file__).resolve().parent
OUT = ROOT / ("results_3b4a" if os.getenv("CROSSSIGNAL_EVAL_3B4A") == "1" else "results")
if os.getenv("CROSSSIGNAL_EVAL_BATCH1") == "1":
    OUT = ROOT / "results_batch1"


def read(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def save(name, rows, fields=None):
    with (OUT / (name + ".csv")).open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields or list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def key(row):
    return row["report_a_id"], row["report_b_id"]


def ratio(n, d):
    return n / d if d else None


def metrics(rows, baseline=False):
    c = Counter((r["expected"], 0 if baseline else int(r["predicted"])) for r in rows)
    tp, tn, fp, fn = c[1, 1], c[0, 0], c[0, 1], c[1, 0]
    recall, specificity = ratio(tp, tp+fn), ratio(tn, tn+fp)
    return dict(n=len(rows), TP=tp, TN=tn, FP=fp, FN=fn,
                precision=ratio(tp, tp+fp), recall=recall, f1=ratio(2*tp, 2*tp+fp+fn),
                accuracy=ratio(tp+tn, len(rows)), specificity=specificity,
                fpr=ratio(fp, fp+tn), fnr=ratio(fn, fn+tp),
                balanced_accuracy=(recall+specificity)/2 if None not in (recall, specificity) else None,
                mcc=ratio(tp*tn-fp*fn, math.sqrt((tp+fp)*(tp+fn)*(tn+fp)*(tn+fn))))


def components(edges):
    adj = defaultdict(set)
    for a, b in edges:
        adj[a].add(b)
        adj[b].add(a)
    unseen = set(adj)
    while unseen:
        group = set()
        pending = [unseen.pop()]
        while pending:
            node = pending.pop()
            group.add(node)
            new = adj[node] & unseen
            pending.extend(new)
            unseen -= new
        yield sorted(group)


def main():
    start = perf_counter()
    pred = read(OUT / "predictions.csv")
    run = json.loads((OUT / "run.json").read_text())
    assert len(pred) == run["evaluated"] == 7140
    assert all(r["predicted"] == str(int(r["stage"] == "candidate")) for r in pred)
    positive = {key(r) for r in pred if r["predicted"] == "1"}
    groups = sorted(components(positive))
    # Only now access the private keys.
    frozen = validate()
    assert frozen == json.loads((ROOT / "manifest.json").read_text())
    truth = {key(r): int(r["related"]) for r in read(ROOT / "ground_truth.csv")}
    assert sorted(map(key, pred)) == sorted(truth)
    members = read(ROOT / "membership.csv")
    campaign = {r["report_id"]: r["campaign_id"] for r in members}
    topic = {r["report_id"]: r["scenario"] for r in members}
    reports = {r["report_id"]: r for r in read(ROOT / "reports.csv")}
    subsets = defaultdict(list)
    errors = {"false_positives": [], "false_negatives": []}
    affected = set()
    for r in pred:
        a, b = key(r)
        ca, cb = reports[a]["channel"], reports[b]["channel"]
        assert r["channels"] == "+".join(sorted((ca, cb)))
        r.update(expected=truth[a, b], scenario_a=topic[a], scenario_b=topic[b],
                 campaign_a=campaign[a], campaign_b=campaign[b])
        for name in ("overall", "same" if ca == cb else "cross", r["channels"]):
            subsets[name].append(r)
        if r["expected"] != int(r["predicted"]):
            errors["false_negatives" if r["expected"] else "false_positives"].append(r)
            affected.update(k for k in (a, b) if not campaign[k])
    for name, rows in errors.items():
        save(name, rows, list(pred[0]))
    results = {name: metrics(rows) for name, rows in subsets.items()}
    assert results["cross"]["n"] == 4800 and results["same"]["n"] == 2340
    baseline = metrics(pred, True)
    save("channel_metrics", [dict(scope=k, **v) for k, v in results.items()])
    save("confusion_matrix", [dict(scope=k, **{x: v[x] for x in ("n","TP","TN","FP","FN")})
                              for k, v in {**results, "all_negative": baseline}.items()])
    recovery = []
    scenarios = defaultdict(list)
    for g in sorted(set(campaign.values()) - {""}):
        ids = sorted(k for k in campaign if campaign[k] == g)
        hits = sum(pair in positive for pair in combinations(ids, 2))
        scenarios[topic[ids[0]]].append(hits)
        recovery.append(dict(campaign=g, scenario=topic[ids[0]], reports=";".join(ids),
                             direct_links=hits, connected=hits >= 2, full=hits == 3))
    save("campaign_recovery", recovery)
    distribution = Counter(r["direct_links"] for r in recovery)
    assert sum(r["direct_links"] for r in recovery) == results["overall"]["TP"]
    stats = dict(full=distribution[3], connected=distribution[3]+distribution[2],
                 exactly_two=distribution[2], partial=distribution[1], missed=distribution[0])
    stats.update(full_rate=stats["full"]/30, connected_rate=stats["connected"]/30)
    between = sum(bool(campaign[a] and campaign[b] and campaign[a] != campaign[b]) for a,b in positive)
    contamination = dict(between_campaigns=between, legitimate_edges=len(errors["false_positives"])-between,
                         legitimate_reports=sorted(affected), predicted_groups=len(groups),
                         mixed_campaign_groups=[g for g in groups if len({campaign[k] for k in g}-{""}) > 1])
    scenario = {k: dict(tp=sum(v), positives=3*len(v), recall=sum(v)/(3*len(v))) for k,v in scenarios.items()}
    stages = Counter(r["stage"] for r in pred)
    fn_stages = Counter(r["stage"] for r in errors["false_negatives"])
    elapsed = perf_counter()-start
    data = dict(dataset=frozen, run=run, metrics=results, all_negative=baseline,
                campaigns=stats, contamination=contamination, scenarios=scenario,
                stages=stages, fn_stages=fn_stages, final_scores=sum(bool(r["final"]) for r in pred),
                analysis_s=elapsed, total_active_s=run["prediction_phase_s"]+elapsed)
    (OUT / "evaluation_metrics.json").write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf8")
    for x in [stats, contamination, stages, fn_stages, data["total_active_s"]]:
        print(x)
    for k, v in results.items():
        print(k, *(round(z, 5) if z is not None else "-" for z in v.values()))
    print({k:v["tp"] for k,v in scenario.items()})


if __name__ == "__main__":
    main()
