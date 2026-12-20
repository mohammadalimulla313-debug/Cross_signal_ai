"""Standard library only. Does not import the application or any fixtures."""
import argparse
import ast
from collections import Counter, defaultdict
import csv
from datetime import datetime, timedelta
from hashlib import sha256
import io
from itertools import combinations
import json
from pathlib import Path
import random
import re

ROOT = Path(__file__).resolve().parent
SEED = 3332026
CHANNELS = ("email", "sms", "call_transcript")
TOPICS = "ekyc upi jobs courier subsidy investment loan legal study refund".split()
FILES = ("reports.csv", "membership.csv", "ground_truth.csv")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read(name, header):
    with (ROOT / name).open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        check(next(reader) == header.split(), name + " header")
        rows = list(reader)
    check(all(len(row) == len(header.split()) for row in rows), name + " columns")
    return rows


def words(text):
    return tuple(re.findall(r"[a-z0-9]+", text.lower()))


def phrases(tokens):
    return set(zip(*(tokens[i:] for i in range(6))))


def prior_check(messages, groups):
    old = set()
    for name in ("test_cross_channel_baseline", "held_out_corroboration",
                 "frozen_semantic", "frozen_references"):
        source = (ROOT.parent / (name + ".py")).read_text(encoding="utf-8-sig")
        pairs = [n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Call)
                 and isinstance(n.func, ast.Name) and n.func.id == "Pair"]
        check(len(pairs) == (36 if name == "test_cross_channel_baseline" else 12), name)
        for pair in pairs:
            old.update(ast.literal_eval(arg) for arg in pair.args[-2:])
            check(ast.literal_eval(pair.args[0]) not in groups, "reused scenario ID")
    prior = {words(t) for t in old}
    shingles = set().union(*(phrases(t) for t in prior))
    old_text = "\n".join(old).lower()
    for msg in messages:
        tokens = words(msg)
        check(tokens not in prior and not phrases(tokens) & shingles, "prior text: " + msg)
        for code in re.findall(r"\b(?:[A-Z0-9]+(?:/[A-Z0-9]+)+|[A-Z0-9-]{6,})\b", msg):
            if any(c.isdigit() for c in code) or "-" in code:
                check(code.lower() not in old_text, "prior code: " + code)
        for host in re.findall(r"[\w.-]+\.invalid", msg):
            check(host not in old_text, "prior host: " + host)
        for phone in re.findall(r"00000[ -]?\d{5}", msg):
            check(re.sub(r"\D", "", phone) not in re.sub(r"[ -]", "", old_text), "prior phone")


def validate():
    reports = read(FILES[0], "report_id channel report_timestamp original_content")
    members = read(FILES[1], "report_id campaign_id scenario")
    truth = read(FILES[2], "report_a_id report_b_id related")
    ids = [r[0] for r in reports]
    check(len(ids) == len(set(ids)) == 120, "report keys")
    check(sorted(ids) == sorted(r[0] for r in members), "membership coverage")
    ordered = sorted(ids)
    random.Random(SEED).shuffle(ordered)
    check(ordered == ids, "report shuffle")
    channels = {}
    texts = []
    for rid, channel, stamp, msg in reports:
        check(re.fullmatch("[0-9a-f]{16}", rid) and rid not in msg, "opaque key")
        check(channel in CHANNELS and msg.strip(), rid)
        time = datetime.fromisoformat(stamp)
        check(time.utcoffset() == timedelta(hours=5, minutes=30)
              and "2025-11-01" <= stamp < "2025-11-11" and 7 <= time.hour < 22, stamp)
        check(msg.isprintable() or msg.replace("\n", "").isprintable(), "hidden characters")
        for host in re.findall(r"[\w-]+(?:\.[a-zA-Z]+)+", msg):
            check(host.endswith(".invalid"), "non-reserved host: " + host)
        for number in re.findall(r"(?:\+91 )?\d(?:[ -]?\d){9,}", msg):
            check(re.fullmatch(r"(?:\+91 )?00000[ -]?\d{5}", number), "unsafe number")
        channels[rid] = channel
        texts.append(msg)
    check(len(set(map(words, texts))) == 120, "duplicate content")
    check(Counter(channels.values()) == dict.fromkeys(CHANNELS, 40), "channel totals")
    groups = defaultdict(list)
    label = {}
    counts = Counter()
    for rid, group, topic in members:
        check(topic in TOPICS, topic)
        if group:
            check(re.fullmatch("g[0-9a-f]{10}", group), group)
            groups[group].append(rid)
        label[rid] = group
        counts[topic, bool(group)] += 1
    check(len(groups) == 30 and list(label.values()).count("") == 30, "group counts")
    check(all(counts[t, True] == 9 and counts[t, False] == 3 for t in TOPICS), "topics")
    topics = {rid: t for rid, _, t in members}
    mixes = Counter()
    for g, keys in groups.items():
        check(len(keys) == 3 and len({topics[k] for k in keys}) == 1, "group " + g)
        check(all(g not in msg for msg in texts), "leaked group")
        mixes[tuple(sorted(channels[k] for k in keys))] += 1
    expected = Counter({tuple(sorted(CHANNELS)): 18})
    for a in CHANNELS:
        expected[a, a, a] = 2
        for b in CHANNELS:
            if a != b:
                expected[tuple(sorted((a, a, b)))] = 1
    check(mixes == expected, "channel combinations")
    check(Counter(channels[k] for k in ids if not label[k]) == dict.fromkeys(CHANNELS, 10),
          "standalone channels")
    prior_check(texts, groups)
    rebuilt = [[a, b, str(int(bool(label[a]) and label[a] == label[b]))]
               for a, b in combinations(sorted(ids), 2)]
    check(truth == rebuilt, "missing, reordered, duplicate, reversed, self or mislabelled pair")
    check(len(truth) == 7140 and Counter(t[2] for t in truth) == {"1": 90, "0": 7050}, "pairs")
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["report_a_id", "report_b_id", "related"])
    writer.writerows(rebuilt)
    check(out.getvalue().encode() == (ROOT / FILES[2]).read_bytes(), "truth bytes")
    return {"version": "3B.3A-1.0", "created": "2026-12-20", "seed": SEED,
            "synthetic": True, "declaration": "Entirely fictional. No real case or personal data.",
            "reports": len(ids), "campaign_reports": 90, "standalone_legitimate": 30,
            "channels": dict(Counter(channels.values())), "campaigns": len(groups),
            "campaigns_by_channel_count": {"3": 18, "2": 6, "1": 6},
            "pairs": len(truth), "related": 90, "unrelated": 7050,
            "sha256": {f: sha256((ROOT / f).read_bytes()).hexdigest() for f in FILES}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", action="store_true", help="Create manifest once, never overwrite")
    args = parser.parse_args()
    result = validate()
    manifest = ROOT / "manifest.json"
    if args.freeze:
        with manifest.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(result, stream, indent=2, sort_keys=True)
            stream.write("\n")
    check(result == json.loads(manifest.read_text(encoding="utf-8")), "manifest mismatch")
    print("PASS", json.dumps(result, sort_keys=True))
