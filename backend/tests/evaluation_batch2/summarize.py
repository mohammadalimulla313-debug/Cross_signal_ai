"""Offline scoring, after all prediction outputs have been written."""
import ast
import os
import csv
import json
from collections import Counter
from itertools import combinations
from pathlib import Path
import sys

from validate import validate

ROOT = Path(__file__).resolve().parent
EXISTING = ROOT.parent / "evaluation_3b3"
sys.path.insert(0, str(EXISTING))
from calculate_metrics import metrics, components, key
from validate_dataset import validate as check_old

PAIRED = dict(original="test_cross_channel_baseline", corroboration="held_out_corroboration",
              semantic="frozen_semantic", references="frozen_references")
OUT = ROOT / ("results_batch3" if os.environ.get("CROSSSIGNAL_BATCH3") == "1" else "results_batch2")


def read(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def stats(rows):
    m = metrics(rows)
    retained = [r for r in rows if r["stage"] != "prefilter"]
    n = sum(r["expected"] for r in rows)
    m.update(retrieved=len(retained), retrieval_recall=sum(r["expected"] for r in retained)/n if n else None)
    return m


def score(name, output=OUT):
    path = output/name
    pred = read(path/"predictions.csv")
    meta = json.loads((path/"run.json").read_text())
    assert len(pred) == len(set(map(key,pred))) == meta["evaluated"]
    inferred = json.loads((path/"inferred_groups.json").read_text())
    direct = {key(r) for r in pred if int(r["predicted"])}
    groups = list(components(direct))
    result = {"run":meta}
    if name in PAIRED:
        source = (ROOT.parent / (PAIRED[name]+".py")).read_text(encoding="utf-8-sig")
        pairs = sorted([n for n in ast.walk(ast.parse(source)) if isinstance(n,ast.Call)
                        and getattr(n.func,"id","")=="Pair"],key=lambda n:n.lineno)
        labels = {(f"{2*i:03}",f"{2*i+1:03}"):int(ast.literal_eval(p.args[1])) for i,p in enumerate(pairs)}
        assert len(labels) == (36 if name=="original" else 12)
        pred = [r for r in pred if key(r) in labels]
    else:
        folder = ROOT if name=="independent" else EXISTING
        labels = {key(r):int(r["related"]) for r in read(folder/"ground_truth.csv")}
        membership = read(folder/"membership.csv")
        g = {r["report_id"]:r["campaign_id"] for r in membership}
        campaigns = [set(i for i in g if g[i]==c) for c in sorted(set(g.values())-{""})]
        counts = Counter(len(set(combinations(sorted(c),2)) & direct) for c in campaigns)
        def merges(clusters):
            return sum(len({g[i] for i in cluster}-{""})>1 for cluster in clusters)
        result["campaigns"] = dict(total=len(campaigns),full=counts[3],connected=counts[2]+counts[3],
            partial=counts[1],missed=counts[0],direct_graph_merges=merges(groups),
            inferred_merges=merges(inferred),inferred_groups=len(inferred),
            inferred_complete=sum(any(c<=set(group) for group in inferred) for c in campaigns),
            legitimate_in_groups=len({i for group in inferred for i in group if not g[i]}))
    assert set(map(key,pred)) == labels.keys()
    for row in pred:
        row["expected"] = labels[key(row)]
    result["overall"] = stats(pred)
    for scope in ("cross","same"):
        subset = [r for r in pred if (len(set(r["channels"].split("+")))==1)==(scope=="same")]
        result[scope] = stats(subset)
    if name=="independent":
        language = {r["report_id"]:r["language"] for r in membership}
        result["language_endpoint"] = {lang:stats([r for r in pred if lang in {language[i] for i in key(r)}])
                                       for lang in sorted(set(language.values()))}
        result["cross_language"] = stats([r for r in pred if len({language[i] for i in key(r)})==2])
    return result


def summarize(output):
    validate()
    assert check_old() == json.loads((EXISTING/"manifest.json").read_text())
    summary = {n:score(n, output) for n in [*PAIRED,"existing","independent"]}
    (output/"metrics.json").write_text(json.dumps(summary,indent=2))
    with (output/"metrics.csv").open("w",newline="") as f:
        writer = csv.DictWriter(f,["dataset","scope",*summary["existing"]["overall"]])
        writer.writeheader()
        for n,report in summary.items():
            for scope in ("overall","cross","same","cross_language"):
                if scope in report:
                    writer.writerow(dict(dataset=n,scope=scope,**report[scope]))
            for lang,stats_row in report.get("language_endpoint",{}).items():
                writer.writerow(dict(dataset=n,scope=lang,**stats_row))
            print(n,report["overall"],report.get("campaigns",""))


if __name__ == "__main__":
    summarize(OUT)
