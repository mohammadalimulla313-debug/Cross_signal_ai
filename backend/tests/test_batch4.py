"""Development checks only. Optional real models run outside the isolated suite."""
import pytest
from pydantic import ValidationError
from sqlalchemy import event

from backend.app.config import Settings, get_settings
from backend.app.core.exceptions import ValidationFailedError
from backend.app.models import Relationship
from backend.app.services.correlation_engine import run_cross_channel_correlation
from backend.app.services.file_processor import parse_uploaded_payload
from backend.app.services.graph_builder import build_evidence_graph
from backend.app.services.semantic_similarity import SEMANTIC_ENGINE
from backend.tests.test_corroboration import ingest
from backend.tests.test_cross_channel_baseline import Pair, S, C


def test_complementary_steps(test_client):
    _, sessions = test_client
    examples = [
        Pair("follow-up", True, (S,C), 2, "Pay fee for port crane operator training",
             "Share receipt for port crane operator training"),
        Pair("notice", False, (S,C), 3, "Bank transfer completed. Check balance",
             "Your bank transfer was successful. Check your balance."),
        Pair("payment",False,(S,C),2,"Pay fee for port crane operator training to tin@fiction",
             "Share receipt for port crane operator training payment to wood@fiction"),
    ]
    with sessions() as db:
        keys = ingest(db, examples)
        run_cross_channel_correlation(db)
        links = {(r.report_a_id,r.report_b_id):r for r in db.query(Relationship)}
        for key, example in keys.items():
            assert (key in links) == example.related
            if example.related:
                assert "Complementary" in links[key].explanation_text


def test_health_lazy_fallback(test_client, tmp_path, monkeypatch):
    client, _ = test_client
    monkeypatch.setattr(get_settings(),"semantic_provider","hybrid")
    monkeypatch.setattr(get_settings(),"semantic_model_path",str(tmp_path/"absent"))
    def health():
        return client.get("/api/health").json()["subsystems"]["semantic_model"]
    assert health()["active"] is None and not SEMANTIC_ENGINE._st_checked
    SEMANTIC_ENGINE.compute_similarity("cat","dog")
    assert health()["active"]=="tfidf" and health()["fallback"] and health()["status"]=="degraded"


def test_configuration_guards():
    for cfg in [dict(allowed_origins="*"), dict(semantic_provider="unknown"),
                dict(environment="production",secret_key="short"),
                dict(environment="production", require_auth=False)]:
        with pytest.raises(ValidationError):
            Settings(_env_file=None,**cfg)


@pytest.mark.parametrize("filename,data,channel", [
    ("data.csv",b'content,timestamp\n"broken',"sms"),
    ("data.csv",b'content,timestamp\nabc,123,other',"sms"),
    ("data.csv",b'content,Content\nabc,abc',"sms"),
    ("invalid.eml",b"random payload","email"),
])
def test_bad_upload(filename,data,channel):
    with pytest.raises(ValidationFailedError):
        parse_uploaded_payload(filename,data,channel)


def test_graph_and_page_queries(test_client, investigator_token):
    client,sessions = test_client
    client.headers["Authorization"]="Bearer "+investigator_token
    assert client.get("/api/graph/expand/report_bad").status_code==422
    assert client.get("/api/graph").json()["stats"]["connected_components"]==0
    with sessions() as db:
        ingest(db,[Pair("sale",True,(S,C),1,"Pay lake@fiction reference XTR-55QZ8",
                       "Transfer to lake@fiction. Docket XTR-55QZ8")])
        run_cross_channel_correlation(db)
        rel = db.query(Relationship).one()
        graph = build_evidence_graph(db)
        assert {"upi","campaign_reference"} <= {n["node_type"] for n in graph["nodes"]}
        link, = [e for e in graph["edges"] if e["relationship_id"]]
        assert link["metadata"]["evidence_ids"]
        assert graph["stats"]["connected_components"] == 1
        single = build_evidence_graph(db,explicit_report_ids=[rel.report_a_id])
        assert sum(n["node_type"]=="report" for n in single["nodes"])==1
        cluster = client.post("/api/clusters/generate?min_score=0.25").json()["items"][0]
        limited = client.get(f"/api/graph/{cluster['id']}?limit_reports=1").json()
        assert sum(n["node_type"]=="report" for n in limited["nodes"]) == 1
        full = client.get(f"/api/graph/{cluster['id']}").json()
        assert sum(n["node_type"]=="report" for n in full["nodes"]) == 2
        rel.status = "suppressed"
        db.commit()
        assert not any(e["relationship_id"] for e in build_evidence_graph(db)["edges"])
        counts=[]
        def count(conn,cursor,sql,*args):
            if sql.lstrip().upper().startswith("SELECT"):
                counts[-1]+=1
        event.listen(db.get_bind(),"before_cursor_execute",count)
        try:
            for path in ("reports","entities"):
                for size in (1,25):
                    counts.append(0)
                    data=client.get(f"/api/{path}?limit={size}").json()
                    assert len(data["items"])==min(size,data["total"])
                assert counts[-1]==counts[-2]
        finally:
            event.remove(db.get_bind(),"before_cursor_execute",count)


def test_cors_and_oversize(test_client):
    client,_ = test_client
    for origin,allowed in [("http://localhost:5173",True),("https://other.example",False)]:
        response=client.options("/api/reports",headers={"Origin":origin,
            "Access-Control-Request-Method":"GET","Access-Control-Request-Headers":"authorization"})
        assert (response.headers.get("access-control-allow-origin")==origin)==allowed
    limit = get_settings().max_upload_bytes
    assert parse_uploaded_payload("big.txt",b"a"*limit,"sms")
    with pytest.raises(ValidationFailedError):
        parse_uploaded_payload("big.txt",b"a"*(limit+1),"sms")
