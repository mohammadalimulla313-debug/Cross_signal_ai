"""Development regressions for semantic eligibility."""
from backend.app.models import Relationship, Report
from backend.app.services.correlation_engine import run_cross_channel_correlation
from backend.app.services.semantic_similarity import SEMANTIC_ENGINE
from backend.tests.test_corroboration import ingest
from backend.tests.test_indicator_rarity import make_report
from backend.tests.test_cross_channel_baseline import Pair, E, S, C


def test_script_gate(test_client):
    _, sessions = test_client
    script = "Bring copper whistles beside frozen waterfalls wearing striped scarves"
    cases = [
        Pair("kyc", False, (S,E), 0, "Complete KYC verification now", "Complete KYC verification today"),
        Pair("card", False, (E,C), 0, "Your card was blocked", "Your card was blocked"),
        Pair("courier", False, (S,S), 0, "Parcel arriving shortly", "Parcel arriving shortly today"),
        Pair("login", False, (E,E), 0, "Unusual login detected", "Unusual login detected"),
        Pair("bank", False, (C,S), 0, "Chase verify your account details", "Chase verify your account details"),
        Pair("repeat", True, (C,E), 4, script, script + " tonight"),
        Pair("exact", True, (S,S), 1, script, script),
        Pair("technical", True, (E,S), 1, "Card blocked +1 212 555 0171", "Card blocked +1 212 555 0171"),
        Pair("paraphrase", True, (C,C), 1, "Collect baggage +1 312 555 0172", "Recover suitcase +1 312 555 0172"),
    ]
    with sessions() as db:
        keys = ingest(db, cases)
        run_cross_channel_correlation(db)
    with sessions() as db:
        saved = {(r.report_a_id, r.report_b_id): r for r in db.query(Relationship)}
        for key, case in keys.items():
            assert (key in saved) == case.related, case.scenario
        key = next(k for k, p in keys.items() if p.scenario == "exact")
        rel = saved[key]
        assert "seven distinct" in rel.explanation_text
        for text, status in [("Check your account details", "suppressed"), (script, "candidate")]:
            for rid in key:
                report = db.get(Report, rid)
                report.original_content = report.preprocessed_text = text
            db.commit()
            run_cross_channel_correlation(db, report_ids=list(key))
            assert rel.status == status


def test_empty_and_short(test_client):
    matrix, _ = SEMANTIC_ENGINE.compute_similarity_matrix(["the", "a", "!"])
    assert matrix.shape == (3, 3)
    _, sessions = test_client
    with sessions() as db:
        # Simulate legacy rows below today's ingestion minimum.
        for i, text in enumerate(["", "", "Ok", "Ok"]):
            report = make_report(i)
            report.original_content = text
            db.add(report)
        db.commit()
        assert not run_cross_channel_correlation(db)["relationships_saved"]


def test_zero_cutoff_duplicate_is_inactive(test_client):
    _, sessions = test_client
    with sessions() as db:
        text = "Please update profile details"
        ingest(db, [Pair("profile", False, (E,S), 0, text, text)])
        for _ in range(2):
            result = run_cross_channel_correlation(db, min_score=0)
            row = db.query(Relationship).one()
            assert row.status == "suppressed"
            assert result["relationship_ids"] == [row.id]
