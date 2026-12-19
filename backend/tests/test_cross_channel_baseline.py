"""Synthetic operational baseline. Run pytest -s on this file for per-pair CSV.

Each positive is one fictional incident observed twice. Negatives describe
independent events, including similar scripts from different senders. Only
the designated pairs have labels. No labels are passed into the scorer.

Known baseline errors include missed campaign references and false matches
on brand names, shorteners and near-identical legitimate/scam scripts.
These errors count in the metrics and are not required behavior.
"""

import csv
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

import pytest
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

from backend.app.models import Entity, Relationship, RelationshipEvidence, ReportEntity
from backend.app.services import correlation_engine as engine
from backend.app.services.file_processor import ingest_report_record


class Pair(NamedTuple):
    scenario: str
    related: bool
    channels: tuple[str, str]
    hours: float
    left: str
    right: str


E, S, C = "email", "sms", "call_transcript"

# All contact details are fictional. The shortener brand is plain text with
# fictional codes, so the production shortener list applies without any lookup.
PAIRS = [
    Pair("parcel-phone", True, (E, S), 2,
         "Your customs parcel is held. Call +1 202 555 0101 for release.",
         "Clear the import charge through +1-202-555-0101 before noon."),
    Pair("tax-domain", True, (E, S), 10,
         "Refund adjustment pending at https://refund.example.org/start",
         "Confirm your filing at https://refund.example.org/claim"),
    Pair("rental-mailbox", True, (E, S), 72,
         "Send the apartment deposit receipt to keys@unit.example.com",
         "Arrange your viewing with keys@unit.example.com"),
    Pair("grant-reference", True, (E, S), 48,
         "Award file GRANT-Q7Z grants you a tuition subsidy. Processing charges apply.",
         "Quote GRANT-Q7Z to collect the scholarship before Friday."),
    Pair("unrelated-bank", False, (E, S), 1,
         "Bank of America quarterly statement available in the app.",
         "BofA fraud desk requests a transfer to protect savings."),
    Pair("generic-kyc", False, (E, S), 3,
         "Your account requires KYC verification. Update your identity documents today.",
         "Update your identity documents today. Your account requires KYC verification now."),
    Pair("shortener-prize-vs-rent", False, (E, S), 2,
         "Open bit.ly code QZPRIZE for a lottery payout.",
         "A landlord requests rent using bit.ly code RNTBLUE."),
    Pair("coincident-reminders", False, (E, S), 0,
         "Library borrowing privileges renewed for spring.",
         "The bakery closes early for renovations."),

    Pair("support-phone", True, (S, C), 4,
         "Service ticket ZXQ-44. Dial +1-303-555-0102 for remote support.",
         "Caller: I handle ZXQ-44. My callback number is +1 303 555 0102."),
    Pair("wallet-reference", True, (S, C), 26,
         "Wallet freeze incident WLT-PINE. Reply with your recovery phrase.",
         "Agent: Mention WLT-PINE so my team can unlock the digital purse."),
    Pair("invoice-account", True, (S, C), 8,
         "Pay the overdue invoice via settle@invoice.example.net",
         "Caller: Our new collection address is settle@invoice.example.net"),
    Pair("freight-paraphrase", True, (S, C), 120,
         "Customs inspection failed. See https://freight.example.com/fee",
         "Agent: Your consignment needs clearance through https://freight.example.com/release"),
    Pair("shared-retailer", False, (S, C), 0.5,
         "Amazon delivered your book to the lobby.",
         "Caller: I represent Amazon and offer paid reviews."),
    Pair("card-script", False, (S, C), 1,
         "Your card has been blocked. Verify recent purchases in the official app.",
         "Agent: Your card has been blocked. Verify recent purchases by reading your PIN."),
    Pair("unrelated-calls", False, (S, C), 0,
         "Pay for parking at the garage kiosk.",
         "Caller: Grandmother needs emergency surgery overseas."),
    Pair("bank-months-apart", False, (S, C), 1440,
         "Chase branch hours change this weekend.",
         "Caller: I have a Chase loan offer with an upfront fee."),

    Pair("payment-destination", True, (E, C), 6,
         "Wire the $480 reservation payment to pay@lodging.example.org",
         "Caller: Send $480 to pay@lodging.example.org to hold the room."),
    Pair("supplier-transfer", True, (E, C), 18,
         "Supplier routing update. Send $725 with reference COPPER-QX.",
         "Caller: Accounts payable should use COPPER-QX for the $725 remittance."),
    Pair("police-impersonation", True, (E, C), 96,
         "A warrant has been issued. Contact +1 415 555 0103.",
         "Officer: To settle the charge return my call at +1-415-555-0103."),
    Pair("job-portal", True, (E, C), 14,
         "Upload onboarding papers at https://hiring.example.net/apply",
         "Recruiter: Reserve your equipment at https://hiring.example.net/apply"),
    Pair("shared-software-brand", False, (E, C), 7,
         "Microsoft released a security bulletin for developers.",
         "Caller: Microsoft support needs access to your desktop."),
    Pair("unrelated-refunds", False, (E, C), 192,
         "Your theatre refund of $45 was processed.",
         "Agent: A $45 fee will activate your insurance policy."),
    Pair("unrelated-shortener", False, (E, C), 336,
         "The festival schedule uses bit.ly code ARTMAP.",
         "Caller: Use bit.ly code FASTCASH to double your investment."),
    Pair("independent-deliveries", False, (E, C), 2,
         "Your delivery is scheduled for tomorrow. Confirm your delivery address in the app.",
         "Caller: Your delivery is scheduled for tomorrow. Confirm your delivery address and pay a fee."),

    Pair("email-pharmacy", True, (E, E), 12,
         "Special prescription offer at https://meds.example.org/sale",
         "Order refills today at https://meds.example.org/order"),
    Pair("email-inheritance", True, (E, E), 216,
         "Estate claim executor requests contact via heir@estate.example.com",
         "Send notarized identification to heir@estate.example.com"),
    Pair("email-brand", False, (E, E), 2,
         "PayPal merchant payout summary is ready.",
         "PayPal gift card rewards require a processing charge."),
    Pair("email-unrelated", False, (E, E), 240,
         "Conference registration closes Monday.",
         "Greenhouse irrigation repairs completed."),
    Pair("sms-courier", True, (S, S), 1,
         "Courier redelivery requested. Phone +1-212-555-0104.",
         "Reschedule the shipment with +1 212 555 0104."),
    Pair("sms-voucher", True, (S, S), 2,
         "Claim your winter shopping voucher using code VCH-FOX today.",
         "Claim your winter shopping voucher using code VCH-FOX before midnight."),
    Pair("sms-login", False, (S, S), 1,
         "New login detected. Review your account security in the app.",
         "New login detected. Review your account security and send your password."),
    Pair("sms-unrelated", False, (S, S), 0,
         "Sports practice cancelled because of rain.",
         "Free cryptocurrency giveaway registration begins."),
    Pair("call-charity", True, (C, C), 35,
         "Volunteer: Pledge disaster relief by calling +1 617 555 0105.",
         "Caller: The emergency fund hotline is +1-617-555-0105."),
    Pair("call-bail", True, (C, C), 20,
         "Caller: Bail docket BAIL-JX requires a cash deposit.",
         "Officer: Bring the envelope for BAIL-JX to the courthouse."),
    Pair("call-bank", False, (C, C), 1,
         "Caller: Bank of America is conducting a branch survey.",
         "Agent: Transfer money to a Bank of America safe account."),
    Pair("call-unrelated", False, (C, C), 0,
         "Dentist: Your checkup was moved to Wednesday.",
         "Agent: Upgrade the satellite television package."),
]


@pytest.fixture
def baseline(test_client, monkeypatch):
    _, sessions = test_client
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    labelled = {}
    with sessions() as db:
        for index, pair in enumerate(PAIRS):
            ids = []
            for side, text in enumerate((pair.left, pair.right)):
                report = ingest_report_record(
                    db, original_content=text, channel=pair.channels[side],
                    filename=f"message-{index}-{side}.txt", source_type="synthetic_dataset",
                    dataset_classification="synthetic",
                    report_timestamp=start + timedelta(days=index * 90, hours=side * pair.hours),
                )
                ids.append(report.id)
            labelled[tuple(ids)] = pair
        db.commit()

        # Observe actual production inputs and outputs, including scores discarded
        # below min_score. Neither observer changes the values returned to the engine.
        temporal = engine.analyze_temporal_proximity
        score = engine.compute_weighted_relationship_score
        matrix = engine.SEMANTIC_ENGINE.compute_similarity_matrix
        scored = {}
        current = None
        similarities = None

        def observe_matrix(texts):
            nonlocal similarities
            similarities, version = matrix(texts)
            return similarities, version

        def observe_time(a, b, **kwargs):
            nonlocal current
            current = (a.id, b.id)
            return temporal(a, b, **kwargs)

        def observe_score(**kwargs):
            value = score(**kwargs)
            if current in labelled:
                scored[current] = (kwargs, value)
            return value

        with monkeypatch.context() as observer:
            observer.setattr(engine.SEMANTIC_ENGINE, "compute_similarity_matrix", observe_matrix)
            observer.setattr(engine, "analyze_temporal_proximity", observe_time)
            observer.setattr(engine, "compute_weighted_relationship_score", observe_score)
            result = engine.run_cross_channel_correlation(db)
        n = 2 * len(PAIRS)
        assert result["pairs_evaluated"] == n * (n - 1) // 2

    with sessions() as db:
        candidates = {(r.report_a_id, r.report_b_id): r for r in db.query(Relationship)}
        assert set(result["relationship_ids"]) == {r.id for r in candidates.values()}
        links = defaultdict(set)
        for report_id, entity_id in db.query(ReportEntity.report_id, ReportEntity.entity_id):
            links[report_id].add(entity_id)
        entities = {e.id: e for e in db.query(Entity)}
        evidence = defaultdict(set)
        for item in db.query(RelationshipEvidence).filter_by(evidence_type="shared_entity"):
            evidence[item.relationship_id].add(item.entity_id)
        for (a, b), rel in candidates.items():
            assert rel.status == "candidate"
            assert evidence[rel.id] <= links[a] & links[b]

        rows = []
        for index, (key, pair) in enumerate(labelled.items()):
            a, b = key
            rel = candidates.get(key)
            shared = [entities[i] for i in sorted(links[a] & links[b])]
            if key in scored:
                parts, total = scored[key]
                exact, rarity, semantic, time, intel = (
                    parts[name + "_score"] for name in ("exact_entity", "rarity", "semantic", "temporal", "threat_intel")
                )
                assert intel == 0
                if rel:
                    assert (exact, rarity, semantic, time, intel, total) == (
                        rel.exact_entity_score, rel.rarity_score, rel.semantic_score,
                        rel.temporal_score, rel.threat_intel_score, rel.overall_score,
                    )
                    assert rel.channel_pair == " <-> ".join(sorted(pair.channels))
                    assert bool(evidence[rel.id]) == bool(exact)
            else:
                # Early rejection precedes temporal analysis and weighted scoring.
                # Keep unavailable values empty instead of inventing a final score.
                semantic = engine.clamp_unit(float(similarities[2 * index, 2 * index + 1]))
                assert rel is None and semantic < 0.35
                assert not any(e.entity_type in {"domain", "url", "phone", "email", "organisation"} for e in shared)
                exact = rarity = time = intel = total = None
            rows.append(dict(
                scenario=pair.scenario, left=pair.channels[0], right=pair.channels[1],
                expected=int(pair.related), candidate=int(rel is not None),
                outcome=("TP" if rel else "FN") if pair.related else ("FP" if rel else "TN"),
                stage="saved" if rel else ("prefilter" if total is None else "below_minimum"),
                exact=exact, rarity=rarity, semantic=semantic, temporal=time, intel=intel, final=total,
                priority=rel.priority_tier if rel else None,
                shared=";".join(f"{e.entity_type}:{e.normalized_value}" for e in shared),
                saved_evidence=";".join(entities[i].normalized_value for i in sorted(evidence[rel.id])) if rel else "",
            ))
        return rows


def test_synthetic_baseline(baseline):
    """Print every labelled outcome, including early exits and subthreshold pairs."""
    assert len({row["scenario"] for row in baseline}) == len(PAIRS)
    by_channel = Counter((row["left"], row["right"], row["expected"]) for row in baseline)
    for a, b in ((E, S), (S, C), (E, C), (E, E), (S, S), (C, C)):
        assert by_channel[a, b, 0] == by_channel[a, b, 1] > 0
    writer = csv.DictWriter(sys.stdout, fieldnames=list(baseline[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(baseline)
    groups = {
        "all": baseline,
        "cross": [r for r in baseline if r["left"] != r["right"]],
        "same": [r for r in baseline if r["left"] == r["right"]],
    }
    for name, rows in groups.items():
        truth = [r["expected"] for r in rows]
        predictions = [r["candidate"] for r in rows]
        assert truth.count(0) == truth.count(1) > 0
        tn, fp, fn, tp = confusion_matrix(truth, predictions, labels=[0, 1]).ravel()
        counts = Counter(row["outcome"] for row in rows)
        assert (tp, tn, fp, fn) == tuple(counts[key] for key in ("TP", "TN", "FP", "FN"))
        p, r, f1, _ = precision_recall_fscore_support(truth, predictions, average="binary", zero_division=0)
        print(f"Synthetic {name}: TP={tp} TN={tn} FP={fp} FN={fn} precision={p:.4f} recall={r:.4f} "
              f"F1={f1:.4f} accuracy={(tp + tn) / len(rows):.4f} FPR={fp / (fp + tn):.4f}")


def test_operational_evidence_and_discounts(baseline, test_client, monkeypatch):
    rows = {r["scenario"]: r for r in baseline}
    strong = ("parcel-phone", "support-phone", "payment-destination", "tax-domain",
              "email-pharmacy", "sms-courier", "call-charity")
    for name in strong:
        row = rows[name]
        assert row["candidate"] and row["saved_evidence"], name
        assert row["exact"] > 0 and row["rarity"] > 0
    for name in ("unrelated-bank", "shared-retailer", "shortener-prize-vs-rent"):
        weak = rows[name]
        assert weak["shared"]
        assert 0 < weak["exact"] < rows["parcel-phone"]["exact"]
        assert 0 < weak["rarity"] < rows["parcel-phone"]["rarity"]
    assert rows["unrelated-bank"]["rarity"] < rows["shared-retailer"]["rarity"]
    for row in baseline:
        if not row["shared"]:
            assert not row["saved_evidence"] and not row["exact"] and not row["rarity"]
    assert not rows["coincident-reminders"]["candidate"]
    assert not rows["sms-unrelated"]["candidate"]

    # Four reports mention this bank. Selecting only two must not make it rarer.
    # Observe the component without requiring the false positive to be saved.
    _, sessions = test_client
    score = engine.compute_weighted_relationship_score
    rarity = []

    def observe_rarity(**kwargs):
        rarity.append(kwargs["rarity_score"])
        return score(**kwargs)

    monkeypatch.setattr(engine, "compute_weighted_relationship_score", observe_rarity)
    with sessions() as db:
        ids = [i for i, in db.query(ReportEntity.report_id).join(Entity)
               .filter(Entity.normalized_value == "Bank of America").order_by(ReportEntity.report_id)]
        assert len(ids) == 4
        result = engine.run_cross_channel_correlation(db, report_ids=ids[:2])
        assert result["pairs_evaluated"] == 1
        assert rarity == [rows["unrelated-bank"]["rarity"]]
