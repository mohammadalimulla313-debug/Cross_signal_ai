"""Read-only 3B.3C diagnostics. Run as a standalone process with backend Python."""
import csv
from collections import Counter, defaultdict
from datetime import datetime
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
import statistics
import sys

D = Path(__file__).resolve().parent
ROOT = D.parent
OLD = ROOT / "results"


def guard(event, args):
    if event in ("sqlite3.connect", "socket.connect", "socket.getaddrinfo", "socket.sendto"):
        raise RuntimeError(event)


sys.addaudithook(guard)
sys.modules["spacy"] = None  # same optional-model isolation as 3B.3B
sys.path.insert(0, str(ROOT.parents[2]))
from backend.app.services.entity_extractor import extract_entities_from_text as extract


def fingerprints():
    return {p.name: sha256(p.read_bytes()).hexdigest() for p in OLD.iterdir() if p.is_file()}


def read(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def write(name, rows):
    with (D / (name+".csv")).open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def key(row):
    return row["report_a_id"], row["report_b_id"]


def fmt(h):
    return h["entity_type"]+":"+h["normalized_value"]


def describe(hits):
    return json.dumps([[h["entity_type"],h["original_value"],h["normalized_value"],
                        h["extraction_method"]] for h in hits], ensure_ascii=False)


def probes():
    tests = []
    def add(kind, group, samples):
        for text in samples:
            hits = extract(text)
            values = [h["original_value"] for h in hits if h["entity_type"] == kind]
            expected = text.split()[-1] if kind=="upi" else text
            if kind=="campaign_reference":
                expected = text[text.index("RX"):]
            tests.append(dict(family=group, sample=text, expected_type=kind,
                              expected_span=expected,partial=int(bool(values) and expected not in values),
                              found=int(expected in values),
                              entities=describe(hits)))
    for digits, group in [("9876501234","Indian shape"),("0000012345","dummy leading zeros")]:
        for prefix in ("", "+91 "):
            add("phone",group,[prefix+digits, prefix+digits[:5]+" "+digits[5:],
                              prefix+digits[:5]+"-"+digits[5:],
                              prefix+digits[:3]+" "+digits[3:6]+" "+digits[6:]])
    for host in ("example.org","example.in","lab.example.org","lab.example.in","lab.example.co.in","lab.invalid"):
        add("domain","bare host",[host])
        add("url","schemeless path",[host+"/case"])
        add("url","complete URL",["https://"+host+"/case"])
    add("email","mailbox",["case@example.org","case@lab.invalid"])
    add("upi","UPI-style",["Pay sample42@demo","UPI: sample42@lab.invalid"])
    add("campaign_reference","label", [s+" RX83TL9" for s in
        ("Reference", "Application ID", "Slip", "Manifest", "Consignment", "Token", "Quote")])
    add("campaign_reference","separator",["Payment ref RX"+s+"83TL9" for s in ("-", "_", "–", "/", " ")])
    write("extraction_coverage",tests)
    for group in dict.fromkeys(t["family"] for t in tests):
        matches = [t["found"] for t in tests if t["family"]==group]
        print(group, sum(matches), len(matches), "partial",sum(t["partial"] for t in tests if t["family"]==group))


# Manual coding of narrative motifs in campaign_recovery order, keyed by stable ID.
# Pair codes in sorted report order AB, AC, BC. P = event retelling with
# similar terms, T = event retelling with changed terms, X = fragment only.
# Indices mark code-switching reports (1-based), not ground truth annotations.
CODES = """g05372b0a15|night shift advance and holiday surcharge|TTP|
g097944962b|mistaken meal refund and test mandate|PTT|1
g1797efeaf0|instrument skin customs clearance|TPT|
g1af15ec22e|prison SIM and video hearing bond|PTT|1
g1c0bfff74f|hostel linen payment|TTT|
g344fccb134|fish box beneficiary share|PTT|
g35f74a69ca|film voice rights and weekly income|PTT|
g3e2b9a3474|cooker lid and screen viewing|TTT|
g3f3254a9ae|well depth survey for pump grant|TTP|
g4a928807dc|silk shipment transit seal|TPT|
g4e611c50bf|exam train pass and station fee|TPT|1
g54ab50b070|duplicate surname and cheque restriction|TTT|
g62b93239b9|scooter hire salary attachment|PTT|
g6e17956e6c|venue noise complaint settlement|XTT|
g7db956d0d7|seed parcel pest clearance|TTP|
g7e7472c638|airport job entry badge|TTT|
g82315d570c|timber buyback and fencing|TTX|1
g8489fc7f85|solar grant and tagging fee|TTP|3
g982fcdef84|loan instalment insurance|TPP|2
g986daa34d7|onion auction investment|PTT|
g9ef972b2f3|mobile bank fingerprint visit|XTT|
ga49d685036|jar return and reverse QR|TPT|
gbaf1e86c79|paid video identity backdrop|TTT|
gbb33ec7a01|speaker rental refund request|TPT|1
gcea7c1396b|subtitling licence payment|TXT|
ge2bafec350|double airport toll|TTP|1
ge5e8ca6984|machine loan stamp|TTT|
ge608d18bae|rainwear gift coupon|TTP|
ge9c6172be8|dissertation binding deposit|PTT|
gf8665dc195|mapping job uniform fee|TTP|"""
notes = {g:(theme,tag,lang) for g,theme,tag,lang in (s.split("|") for s in CODES.splitlines())}


def visible(text):
    result = set()
    for raw in re.findall(r"\b00000[ -]?\d{5}\b",text):
        result.add("phone:"+re.sub(r"\D","",raw))
    for host,path in re.findall(r"\b([a-z]+\.invalid)(/[a-z/]+)?",text):
        result.add("host:"+host)
        if path:
            result.add("path:"+host+path)
    for code in re.findall(r"\b[A-Z0-9/]{6,}\b",text):
        if re.search("[A-Z]",code) and re.search("[0-9]",code):
            result.add("reference:"+code)
    result.update("descriptor:"+x for x in re.findall(r"\b[A-Z]{3,}-[A-Z]{3,}\b",text))
    result.update("mail:"+x for x in re.findall(r"[a-z]+@[a-z]+\.invalid",text))
    return result


def join(items):
    return ";".join(sorted(items))


def inspect_pair(a,b):
    r = predictions[a,b]
    t = [reports[k]["original_content"] for k in (a,b)]
    times = [datetime.fromisoformat(reports[k]["report_timestamp"]) for k in (a,b)]
    v = visible(t[0]) & visible(t[1])
    # Human-readable cues only. Never used in the threshold replay.
    names = {s for s in re.findall(r"\b[A-Z][a-z]+[A-Z][a-zA-Z]+\b", t[0]) if s in t[1]}
    v.update("name:"+s for s in names)
    return dict(**r, channel_a=reports[a]["channel"],channel_b=reports[b]["channel"],
                text_a=t[0], text_b=t[1], extracted_a=describe(hits[a]), extracted_b=describe(hits[b]),
                shared_visible=join(v),delta_minutes=abs((times[1]-times[0]).total_seconds())/60,
                entered_scoring=int(bool(r["final"])), eligible_shared=join(eligible[a,b]))


def review():
    missed, campaigns = [], []
    for row in read(OLD/"campaign_recovery.csv"):
        g = row["campaign"]
        theme, tags, languages = notes[g]
        ids = row["reports"].split(";")
        links, gaps, direct = [],set(),0
        for idx,(a,b) in enumerate(combinations(ids,2)):
            p = inspect_pair(a,b)
            visible_keys = {x.partition(":")[0] for x in p["shared_visible"].split(";")}
            phone, host = "phone" in visible_keys, "host" in visible_keys
            ref = "reference" in visible_keys
            technical = phone or host or "mail" in visible_keys
            mixed = any(str(ids.index(k)+1) in languages for k in (a,b))
            tag = tags[idx]
            if p["predicted"]=="1":
                direct += 1
                links.append("TP "+p["shared_entities"])
                continue
            factors = []
            if phone:
                assert not all(any(h["entity_type"]=="phone" for h in hits[k]) for k in (a,b))
                factors.append("A")
            if host:
                factors.extend(["J","C"])
            if ref:
                factors.append("E")
            if mixed:
                factors.append("G")
            if tag == "X":
                factors.append("K")
            else:
                factors.append("F")
            if p["stage"]=="corroboration":
                factors.insert(0,"H")
            else:
                factors.append("I")
            primary = factors[0]
            links.append(primary+" "+(p["shared_visible"] or "narrative only"))
            gaps.update(factors[:1])
            missed.append(dict(**p,expected=truth[a,b],campaign=g,scenario=row["scenario"],motif=theme,
                country_code_mismatch=int(phone and (("+91" in p["text_a"]) != ("+91" in p["text_b"]))),
                primary=primary,secondary=join(factors[1:]),
                attribution="inferred" if primary in "FGK" else "observed mechanism",
                paraphrase=int(tag!="X"),different_terms=int(tag=="T"),
                short=int(min(len(p["text_a"].split()),len(p["text_b"].split()))<=12),
                hinglish=int(mixed),no_visible_technical=int(not technical),
                diagnosis={
                    "A":"5+5 spacing or hyphenation blocks extraction on at least one side",
                    "J":"Unschemed reserved host absent from bare suffix list",
                    "E":("Slash separator and unrecognized context" if "/" in p["shared_visible"]
                         else "Instruction only on one side; slip not recognized" if hits[a] or hits[b]
                         else "Slip, consignment or manifest context not recognized"),
                    "H":"No qualifying shared script despite scoring above minimum; bare host lost",
                    "F":"Related narratives have insufficient TF-IDF overlap; cause inferred",
                    "G":"Code switching may reduce lexical overlap; language effect not isolated",
                    "K":"Only fragments of the incident overlap; identity uncertain from text",
                }[primary]))
        assert direct==int(row["direct_links"])
        if direct==3:
            route="already complete"
        elif all(x.startswith(("A ","E ","J ")) for x in links):
            route="three observable keys; confirm host specificity or reference context"
        elif any(x.startswith(("TP ","A ","E ","J ","H ")) for x in links):
            route="one direct anchor; third report needs narrative support before graph linkage"
        else:
            route="narrative review only; insufficient for automatic linkage"
        campaigns.append(dict(**row,theme=theme,missed=3-direct,AB=links[0],AC=links[1],BC=links[2],
                              primary_gaps=join(gaps),assessment=route))
    assert len(missed)==75 and {key(x) for x in missed}=={key(x) for x in read(OLD/"false_negatives.csv")}
    write("false_negative_analysis",missed)
    write("campaign_failure_analysis",campaigns)
    print(Counter(p["primary"] for p in missed))
    print(Counter(p["assessment"] for p in campaigns))
    for col in "paraphrase different_terms short hinglish no_visible_technical".split():
        print(col,sum(p[col] for p in missed))
    wrong=[]
    for r in read(OLD/"false_positives.csv"):
        a,b=key(r)
        shared=eligible[a,b]
        host,=shared
        assert host.startswith("domain:")
        domain=host.split(":")[1]
        wrong.append(dict(**inspect_pair(a,b),expected=0,scenario_a=r["scenario_a"],scenario_b=r["scenario_b"],
            visible_reports=sum(domain in t["original_content"] for t in reports.values()),
            extracted_df=sum(host in e for e in normalized.values()),shared_full_url=False,
            mechanism="Different resource paths; one unflagged host supplies exact and rarity evidence"))
    write("false_positive_analysis",wrong)

def sweep():
    dist=[]
    for label, subset in {
        "related":[p for k,p in predictions.items() if truth[k]],
        "unrelated":[p for k,p in predictions.items() if not truth[k]],
        "TP":[p for k,p in predictions.items() if truth[k] and int(p["predicted"])],
        "FN":[p for k,p in predictions.items() if truth[k] and not int(p["predicted"])]
    }.items():
        s=sorted(float(p["semantic_score"]) for p in subset)
        q=statistics.quantiles(s,n=100,method="inclusive")
        dist.append(dict(group=label,n=len(s),minimum=min(s),p25=q[24],median=q[49],p75=q[74],
                         p90=q[89],maximum=max(s),mean=statistics.mean(s)))
        print(label,*(round(x,5) for x in list(dist[-1].values())[1:]))
    write("semantic_distributions",dist)
    table=[]
    for threshold in (.35,.30,.25,.20,.15,.10):
        retained={k for k,p in predictions.items() if eligible[k] or float(p["semantic_score"])>=threshold}
        if threshold==.35:
            assert retained=={k for k,p in predictions.items() if p["final"]}
            base=len(retained)
        n=len(retained)
        pos=sum(truth[k] for k in retained)
        table.append(dict(threshold=threshold,candidates=n,related=pos,unrelated=n-pos,
                          candidate_recall=pos/90,reduction=1-n/7140,
                          extra_vs_default=n-base,work_ratio=n/base))
        print(threshold,n,pos,n-pos,round(pos/90,4),round(1-n/7140,6),n-base,round(n/base,2))
    write("candidate_threshold_analysis",table)


if __name__ == "__main__":
    before=fingerprints()
    reports={r["report_id"]:r for r in read(ROOT/"reports.csv")}
    predictions={key(r):r for r in read(OLD/"predictions.csv")}
    truth={key(r):int(r["related"]) for r in read(ROOT/"ground_truth.csv")}
    assert len(predictions)==7140 and predictions.keys()==truth.keys()
    hits={k:extract(v["original_content"]) for k,v in reports.items()}
    normalized={k:{fmt(h) for h in rows} for k,rows in hits.items()}
    eligible={}
    for (a,b),r in predictions.items():
        shared=normalized[a]&normalized[b]
        assert join(shared)==r["shared_entities"]
        eligible[a,b]={s for s in shared if s.split(":")[0] in
                       ("domain","url","phone","email","organisation") or
                       (s.startswith("campaign_reference:") and any(
                           fmt(h)==s and h["extraction_method"]=="reference_label" for h in hits[a]+hits[b]))}
    probes()
    sweep()
    review()
    assert fingerprints()==before
    print("Unchanged prior results:",len(before))
