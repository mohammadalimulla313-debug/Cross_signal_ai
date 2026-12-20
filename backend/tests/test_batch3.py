"""Development-only fixtures. No held-out messages are used here."""
import json
from pathlib import Path

import pytest

from backend.app.core.exceptions import ValidationFailedError
from backend.app.ml.model_loader import load_classifier_bundle
from backend.app.ml.train_classifier import train_and_save_classifier, validate_labelled_samples
from backend.app.models import Report, Relationship
from backend.app.services.campaign_dna import analyze_campaign_dna
from backend.app.services.correlation_engine import (
    get_scoring_config, run_cross_channel_correlation, save_scoring_config,
)
from backend.app.services.evaluation_service import run_benchmark_evaluation
from backend.tests.test_corroboration import ingest
from backend.tests.test_cross_channel_baseline import Pair, E, S, C


def samples():
    subjects = "maple ash pine rose oak fir holly cedar".split()
    return [(f"Pay recruitment interview fee now via transfer {subjects[i%8]} {100+i}", "suspicious")
            for i in range(16)] + [
        (f"Library reading schedule available for students {subjects[i%6]} {300+i}", "non_suspicious")
        for i in range(12)]


def test_classifier_artifacts_and_split(test_client):
    _, sessions = test_client
    from backend.app.ml.train_classifier import _split
    data = samples()
    train, test, _, _ = _split(*validate_labelled_samples(data), .25, 42)
    assert {t.rsplit(" ",1)[0] for t in train}.isdisjoint(t.rsplit(" ",1)[0] for t in test)
    copy = (data[0][0].upper() + "!", data[0][1])
    assert len(validate_labelled_samples(data+[copy])[0]) == len(data)
    with pytest.raises(ValidationFailedError, match="Conflicting"):
        validate_labelled_samples(data+[(copy[0], "non_suspicious")])
    with sessions() as db:
        first = train_and_save_classifier(db, data+[copy])
        version = Path(first["versioned_artifact_path"])
        original = version.read_bytes()
        second = train_and_save_classifier(db, data+[copy])
        assert first["training"] == second["training"]
        assert first["version_tag"] != second["version_tag"]
        assert version.read_bytes() == original
        assert set(second["per_class"]) >= {"suspicious","non_suspicious"}
        assert sum(second["confusion_matrix"].values()) == second["test_size"]
        assert load_classifier_bundle()["version_tag"] == second["version_tag"]
        Path(second["versioned_artifact_path"]).write_bytes(b"invalid")
        assert load_classifier_bundle() is None
        Path(second["artifact_path"]).write_bytes(b"\x80unsafe binary")
        assert load_classifier_bundle() is None


def test_operational_evaluation_config(test_client):
    _, sessions = test_client
    with sessions() as db:
        cfg = get_scoring_config(db)
        with pytest.raises(ValidationFailedError):
            save_scoring_config(db, dict(cfg, low_priority_threshold=.9))
        with pytest.raises(ValidationFailedError):
            save_scoring_config(db, {k:0 if k.startswith("weight_") else v for k,v in cfg.items()})
        cfg["weight_rarity"] = .35
        save_scoring_config(db,cfg)
        result = run_benchmark_evaluation(db)
        assert result["scoring_config"] == cfg
        assert result["operational_predictions"] > 0
        assert result["relationship_ablation"][-1]["pr_auc"] is None
        assert not db.query(Report).count() and not db.query(Relationship).count()
        print(json.dumps(result["relationship_ablation"][-1]))


def test_multilingual_instructions_and_counterevidence(test_client):
    _, sessions = test_client
    examples = [
        Pair("remote",True,(C,S),3,"Install remote screen for pension refund",
             "पेंशन रिफंड के लिए रिमोट स्क्रीन शेयर करें"),
        Pair("upi",True,(E,C),12,"Paid fernlake@fiction", "fernlake@fiction पर पैसे भेजना"),
        Pair("ref",True,(S,C),9,"Complaint ID ZX-89MT3", "शिकायत संख्या zx/89mt3"),
        Pair("unrelated",False,(E,C),1,"Pay crop insurance training fee to fern@fiction",
             "Pay crop insurance training fee to pond@fiction"),
        Pair("generic",False,(S,S),1,"Pay processing fee today", "Pay processing fee now"),
    ]
    with sessions() as db:
        keys = ingest(db, examples)
        run_cross_channel_correlation(db)
        active = {(r.report_a_id,r.report_b_id):r for r in db.query(Relationship)}
        for k,pair in keys.items():
            assert (k in active) == pair.related, pair.scenario
            if pair.scenario == "remote":
                assert "Shared instruction" in active[k].explanation_text


def test_dedicated_host_triangle(test_client):
    _, sessions = test_client
    with sessions() as db:
        ingest(db, [Pair("triangle",True,(S,E),1,"Read https://chalk.example/a", "Forms https://chalk.example/b"),
                    Pair("other",False,(C,S),1,"Open https://chalk.example/c","Ordinary meeting")])
        run_cross_channel_correlation(db)
        result = analyze_campaign_dna(db)
        assert len(result["items"][0]["report_ids"]) == 3
        assert result["items"][0]["shared_indicators"][0]["independent"]


def test_unverified_feed_excluded(test_client):
    from backend.app.models import ThreatIntelligenceResult
    _, sessions = test_client
    with sessions() as db:
        ingest(db, [Pair("feed",True,(S,E),1,"Read https://pine.example/a", "Open https://pine.example/a")])
        db.add(ThreatIntelligenceResult(indicator_value="pine.example", source="simulation",
                                        lookup_status="confirmed_match", indicator_type="domain"))
        db.commit()
        run_cross_channel_correlation(db)
        row = db.query(Relationship).one()
        assert row.threat_intel_score == 0
        assert not any(item.evidence_type == "threat_intel" for item in row.evidence_items)


def test_investigator_workflow(test_client):
    client, sessions = test_client
    with sessions() as db:
        train_and_save_classifier(db, samples())
        save_scoring_config(db, dict(get_scoring_config(db), weight_semantic=.5))
    login = client.post("/api/auth/login", json={
        "email":"investigator@crosssignal.ai", "password":"Investigator@123"})
    client.headers["Authorization"] = "Bearer " + login.json()["access_token"]
    ids = []
    for channel, name in [(S,"notice"), (C,"interview")]:
        text = f"Pay recruitment interview fee now via transfer {name} oak@example.org +1 202 555 0128"
        result = client.post("/api/reports/upload",files={"file":(name+".txt",text.encode(),"text/plain")},
                             data={"channel":channel,"dataset_classification":"synthetic"})
        assert result.status_code == 200, result.text
        report = result.json()["reports"][0]
        assert report["entity_count"] >= 2 and report["classification_label"] == "suspicious"
        assert report["scam_category"] == "Recruitment"
        ids.append(report["id"])
    pred = client.post("/api/classification/predict",json={"text":text}).json()
    assert pred["confidence"] >= .5 and pred["top_features"]
    result = client.post("/api/correlation/run",json={"include_threat_intel":False}).json()
    assert result["relationships_saved"] == 1
    row, = client.get("/api/correlation/results").json()["items"]
    items = row["evidence_items"]
    assert round(sum(e["weight_contribution"] for e in items),4) == row["overall_score"]
    explanation = next(e["details"] for e in items if e["evidence_type"]=="semantic")
    assert round(sum(explanation["score_components"].values()),4) == row["overall_score"]
    assert explanation["priority"] == row["priority_tier"]
    assert explanation["score_components"]["threat_intel"] == 0
    assert client.get("/api/graph").json()["edges"]
    campaign, = client.post("/api/campaigns/analyse").json()["items"]
    assert campaign["report_ids"] == ids and campaign["channel_diversity"] == 2
    case = client.post("/api/cases",json=dict(title="Training review", description="Synthetic",
                       lead_analyst="Investigator", report_ids=ids, cluster_ids=[])).json()
    decision = client.post(f"/api/correlation/{row['id']}/decision",
                           json=dict(decision="confirmed",reason="Verified shared contact evidence"))
    assert decision.json()["status"] == "confirmed"
    pdf = client.get(f"/api/exports/case/{case['id']}/pdf?sections=summary,reports,decisions,limitations")
    assert pdf.content.startswith(b"%PDF")
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").status_code == 401
