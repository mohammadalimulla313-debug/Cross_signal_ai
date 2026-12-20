"""Isolated semantic retrieval, provider and campaign tests."""
from types import SimpleNamespace
import sys

import numpy as np
import pytest

from backend.app.config import get_settings
from backend.app.models import Relationship
from backend.app.services.campaign_dna import analyze_campaign_dna
from backend.app.services.cluster_service import generate_candidate_clusters
from backend.app.services.correlation_engine import run_cross_channel_correlation
from backend.app.services.semantic_similarity import SemanticSimilarityEngine
from backend.tests.test_corroboration import ingest
from backend.tests.test_cross_channel_baseline import Pair, E, S, C


@pytest.mark.parametrize("fail", [False, True])
def test_local_provider_double(monkeypatch, tmp_path, fail):
    calls = []

    class Fake:
        def __init__(self, path, **kwargs):
            assert path == str(tmp_path.resolve())
            assert kwargs == {"local_files_only": True, "trust_remote_code": False}
            calls.append("init")

        def encode(self, texts, **kwargs):
            calls.append((texts, kwargs["batch_size"]))
            if fail:
                raise RuntimeError("local failure")
            return np.tile([1., 0.], (len(texts), 1))

    monkeypatch.setitem(sys.modules, "sentence_transformers", SimpleNamespace(SentenceTransformer=Fake))
    for key, value in dict(semantic_provider="sentence_transformer", semantic_model_path=str(tmp_path),
                           semantic_cache_size=1, semantic_batch_size=2).items():
        monkeypatch.setattr(get_settings(), key, value)
    engine = SemanticSimilarityEngine()
    assert not calls
    matrix, version = engine.compute_similarity_matrix(["one flight", "flight two", "one flight"])
    assert matrix.shape == (3,3)
    assert calls == ["init", (["one flight","flight two"], 2)]
    if fail:
        assert version.startswith("tfidf") and not engine._embedding_cache
    else:
        assert version.startswith("sentence-transformers")
        assert list(engine._embedding_cache) == ["flight two"]
        engine.compute_similarity_matrix(["flight two","flight two"])
        assert len(calls) == 2


def test_missing_local_model(monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "semantic_provider", "sentence_transformer")
    monkeypatch.setattr(get_settings(), "semantic_model_path", str(tmp_path / "missing"))
    assert SemanticSimilarityEngine().compute_similarity("hello", "hello")[1].startswith("tfidf")


def test_context_and_guardrails(test_client):
    _, sessions = test_client
    pairs = [
        Pair("translation",True,(E,C),2,"Pay fee for crop insurance training", "फसल बीमा प्रशिक्षण के लिए शुल्क जमा करें"),
        Pair("mixed",True,(S,C),3,"Pay vehicle insurance fee", "Vehicle beema charge jamaa karo"),
        Pair("upi",True,(C,E),2,"भुगतान fern@fiction पर करें", "Transfer to fern@fiction"),
        Pair("otp",False,(S,S),1,"Never share this OTP with anyone requesting bank account details",
             "Never share this OTP with anyone requesting bank account details"),
        Pair("service",False,(E,S),2,"Package delivery scheduled tomorrow. Confirm your address.",
             "Confirm your address. Package delivery scheduled tomorrow."),
        Pair("payment",False,(S,S),1,"Approve payment request for your account","Approve payment request now"),
    ]
    with sessions() as db:
        keys = ingest(db,pairs)
        run_cross_channel_correlation(db)
        rows = {(r.report_a_id,r.report_b_id): r for r in db.query(Relationship)}
        for k,p in keys.items():
            assert (k in rows) == p.related, p.scenario
            if p.scenario=="translation":
                assert "contextual" in rows[k].explanation_text


def test_campaign_path_and_weak_bridge(test_client):
    client,sessions = test_client
    cases = [
        Pair("one",True,(S,C),1,"Dial +1 202 555 0119", "Ring +1 202 555 0119 or oak@example.org"),
        Pair("two",False,(E,S),1,"Use oak@example.org", "Refund via +1 303 555 0164"),
        Pair("three",False,(E,C),1,"Hotline +1 303 555 0164", "Routine opening times"),
    ]
    with sessions() as db:
        ids = [i for k in ingest(db,cases) for i in k]
        run_cross_channel_correlation(db)
        bridge = Relationship(report_a_id=ids[2],report_b_id=ids[3],channel_pair="email <-> sms",
                              overall_score=.6,priority_tier="medium",status="candidate")
        db.add(bridge)
        db.commit()
        before = db.query(Relationship).count()
        result = analyze_campaign_dna(db)
        expected = {tuple(ids[:3]),tuple(ids[3:5])}
        assert {tuple(r["report_ids"]) for r in result["items"]} == expected
        generated = generate_candidate_clusters(db,min_score=.25)
        assert {tuple(sorted(x.report_id for x in c.report_links)) for c in generated} == expected
        assert db.query(Relationship).count()==before
        assert not db.query(Relationship).filter_by(report_a_id=ids[0],report_b_id=ids[2]).count()
        from sqlalchemy import event
        from backend.app.api.routes.correlation import list_correlation_results

        counts = []
        def count(conn, cursor, statement, *args):
            if statement.lstrip().upper().startswith("SELECT"):
                counts[-1] += 1

        event.listen(db.get_bind(), "before_cursor_execute", count)
        try:
            for limit in (1, before):
                db.expire_all()
                counts.append(0)
                page = list_correlation_results(db=db, min_score=0, limit=limit, offset=0)
                assert len(page["items"]) == limit
        finally:
            event.remove(db.get_bind(), "before_cursor_execute", count)
        assert counts[0] == counts[1] <= 5
        bridge.status="confirmed"
        db.commit()
        assert analyze_campaign_dna(db)["generated_count"]==1
        bridge.status="suppressed"
        db.commit()
        assert analyze_campaign_dna(db)["generated_count"]==2
    from backend.app.core.permissions import create_access_token
    from backend.app.models import User
    with sessions() as db:
        token = create_access_token(db.query(User).filter_by(role="investigator").one())
    client.headers["Authorization"] = "Bearer " + token
    assert {"items","generated_count"} <= client.post("/api/campaigns/analyse").json().keys()
    assert {"items","total"} <= client.get("/api/campaigns").json().keys()
    assert {"edges","nodes","stats"} <= client.get("/api/graph").json().keys()
