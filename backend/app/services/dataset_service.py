"""Dataset management: Public SmishTank ingestion + clearly separated Synthetic Cross-Channel benchmark."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
from sqlalchemy.orm import Session

from ..config import PROJECT_ROOT
from ..ml.train_classifier import train_and_save_classifier
from ..models import Report
from .campaign_dna import analyze_campaign_dna
from .classifier import classify_report
from .cluster_service import generate_candidate_clusters
from .correlation_engine import run_cross_channel_correlation
from .entity_normalizer import parse_timestamp_safe
from .file_processor import ingest_report_record

PUBLIC_SMISHTANK_CSV = PROJECT_ROOT / "SmishViz-Project" / "dataset" / "analysisdataset.csv"

SYNTHETIC_CROSS_CHANNEL_CORPUS: List[Dict[str, Any]] = [
    # Campaign 1: Parcel Redelivery across Email + SMS + Call Transcript
    {
        "channel": "email",
        "filename": "campaign1_parcel_email.eml",
        "text": "From: alerts@usps-parcel-hub.xyz\nSubject: Parcel Hold Notice #8821\nDate: 2026-10-12 09:15:00\nYour USPS shipment could not be delivered on October 12, 2026. Pay a $3.50 redelivery fee at https://usps-parcel-hub.xyz/confirm or call +1-917-555-0143.",
        "timestamp": "2026-10-12T09:15:00+00:00",
        "category": "Delivery",
        "label": "suspicious",
        "campaign": "camp_parcel_hub",
        "gold_entities": [("email", "alerts@usps-parcel-hub.xyz"), ("url", "https://usps-parcel-hub.xyz/confirm"), ("domain", "usps-parcel-hub.xyz"), ("phone", "+19175550143"), ("organisation", "USPS"), ("amount", "USD 3.50"), ("date", "2026-10-12")],
    },
    {
        "channel": "sms",
        "filename": "campaign1_parcel_sms.txt",
        "text": "USPS Notice: Your package is delayed at warehouse. Update address & pay $3.50 fee before Oct 13, 2026 at https://usps-parcel-hub.xyz/confirm",
        "timestamp": "2026-10-12T14:20:00+00:00",
        "category": "Delivery",
        "label": "suspicious",
        "campaign": "camp_parcel_hub",
        "gold_entities": [("organisation", "USPS"), ("amount", "USD 3.50"), ("url", "https://usps-parcel-hub.xyz/confirm"), ("domain", "usps-parcel-hub.xyz")],
    },
    {
        "channel": "call_transcript",
        "filename": "campaign1_parcel_call.txt",
        "text": "Agent: Hello, calling from postal redelivery desk at +1-917-555-0143. Your parcel requires a $3.50 verification fee on usps-parcel-hub.xyz today.",
        "timestamp": "2026-10-13T10:05:00+00:00",
        "category": "Delivery",
        "label": "suspicious",
        "campaign": "camp_parcel_hub",
        "gold_entities": [("phone", "+19175550143"), ("amount", "USD 3.50"), ("domain", "usps-parcel-hub.xyz")],
    },

    # Campaign 2: Banking KYC Lock across SMS + Email + Call Transcript
    {
        "channel": "sms",
        "filename": "campaign2_bank_sms.txt",
        "text": "Security Alert: Suspicious login on your Bank of America profile. Verify immediately at https://bofa-kyc-portal.top/verify or call +1-312-555-0194.",
        "timestamp": "2026-10-15T11:00:00+00:00",
        "category": "Account Alert",
        "label": "suspicious",
        "campaign": "camp_bofa_kyc",
        "gold_entities": [("organisation", "Bank of America"), ("url", "https://bofa-kyc-portal.top/verify"), ("domain", "bofa-kyc-portal.top"), ("phone", "+13125550194")],
    },
    {
        "channel": "email",
        "filename": "campaign2_bank_email.eml",
        "text": "From: security@bofa-kyc-portal.top\nSubject: Urgent Account Lock\nYour account is locked as of 2026-10-15. Restore access via https://bofa-kyc-portal.top/verify within 24 hours.",
        "timestamp": "2026-10-15T13:45:00+00:00",
        "category": "Account Alert",
        "label": "suspicious",
        "campaign": "camp_bofa_kyc",
        "gold_entities": [("email", "security@bofa-kyc-portal.top"), ("domain", "bofa-kyc-portal.top"), ("url", "https://bofa-kyc-portal.top/verify"), ("date", "2026-10-15")],
    },
    {
        "channel": "call_transcript",
        "filename": "campaign2_bank_call.txt",
        "text": "Caller (+1-312-555-0194): This is fraud prevention calling regarding your blocked card. Please open bofa-kyc-portal.top and confirm your $450.00 hold.",
        "timestamp": "2026-10-15T16:10:00+00:00",
        "category": "Account Alert",
        "label": "suspicious",
        "campaign": "camp_bofa_kyc",
        "gold_entities": [("phone", "+13125550194"), ("domain", "bofa-kyc-portal.top"), ("amount", "USD 450.00")],
    },

    # Campaign 3: Tax Refund / Crypto Settlement across Email + SMS
    {
        "channel": "email",
        "filename": "campaign3_tax_email.eml",
        "text": "From: claims@irs-settlement-desk.icu\nSubject: Tax Refund $1,240.00 Approved\nClaim your IRS refund of $1,240.00 before November 1, 2026 at https://irs-settlement-desk.icu/claim.",
        "timestamp": "2026-10-20T08:00:00+00:00",
        "category": "Finance/Crypto",
        "label": "suspicious",
        "campaign": "camp_irs_desk",
        "gold_entities": [("email", "claims@irs-settlement-desk.icu"), ("organisation", "IRS"), ("amount", "USD 1240.00"), ("url", "https://irs-settlement-desk.icu/claim"), ("domain", "irs-settlement-desk.icu"), ("date", "2026-11-01")],
    },
    {
        "channel": "sms",
        "filename": "campaign3_tax_sms.txt",
        "text": "IRS Notice: Your $1,240.00 refund is pending verification. Submit details at https://irs-settlement-desk.icu/claim or email claims@irs-settlement-desk.icu.",
        "timestamp": "2026-10-20T15:30:00+00:00",
        "category": "Finance/Crypto",
        "label": "suspicious",
        "campaign": "camp_irs_desk",
        "gold_entities": [("organisation", "IRS"), ("amount", "USD 1240.00"), ("url", "https://irs-settlement-desk.icu/claim"), ("domain", "irs-settlement-desk.icu"), ("email", "claims@irs-settlement-desk.icu")],
    },

    # Hard Negatives (Must NOT create strong false-positive links!)
    {
        "channel": "sms",
        "filename": "hn1_shortener_sms.txt",
        "text": "Exclusive promo deal! Claim your $50 voucher today via https://bit.ly/promo-alpha-11.",
        "timestamp": "2026-10-18T10:00:00+00:00",
        "category": "Advertisement",
        "label": "suspicious",
        "campaign": "hard_neg_1",
        "gold_entities": [("amount", "USD 50"), ("url", "http://bit.ly/promo-alpha-11"), ("domain", "bit.ly")],
    },
    {
        "channel": "email",
        "filename": "hn2_shortener_email.eml",
        "text": "From: mailer@promo-blast-99.click\nSubject: VIP Membership Renewal\nClick https://bit.ly/renew-beta-22 to review your billing statement.",
        "timestamp": "2026-10-18T10:30:00+00:00",
        "category": "Advertisement",
        "label": "suspicious",
        "campaign": "hard_neg_2",
        "gold_entities": [("email", "mailer@promo-blast-99.click"), ("domain", "promo-blast-99.click"), ("url", "https://bit.ly/renew-beta-22"), ("domain", "bit.ly")],
    },
    {
        "channel": "call_transcript",
        "filename": "hn3_common_bank_call.txt",
        "text": "Caller: Hi, calling regarding Bank of America card services. For help call public customer care 1-800-555-0100 or visit https://secure-check-alpha.online/help.",
        "timestamp": "2026-10-01T09:00:00+00:00",
        "category": "Account Alert",
        "label": "suspicious",
        "campaign": "hard_neg_3",
        "gold_entities": [("organisation", "Bank of America"), ("phone", "+18005550100"), ("url", "https://secure-check-alpha.online/help"), ("domain", "secure-check-alpha.online")],
    },
    {
        "channel": "sms",
        "filename": "hn4_common_bank_sms.txt",
        "text": "Bank of America alert: Update your PIN at https://pin-update-omega.club/auth or call toll-free 1-800-555-0100.",
        "timestamp": "2026-10-25T18:00:00+00:00",
        "category": "Account Alert",
        "label": "suspicious",
        "campaign": "hard_neg_4",
        "gold_entities": [("organisation", "Bank of America"), ("phone", "+18005550100"), ("url", "https://pin-update-omega.club/auth"), ("domain", "pin-update-omega.club")],
    },

    # Clearly labelled Benign (non_suspicious) cross-channel records for ML classifier & baseline
    {
        "channel": "sms",
        "filename": "benign_1_sms.txt",
        "text": "Reminder: Your dental checkup with Dr. Patel is scheduled for 2026-10-28 at 10:30 AM. Reply YES to confirm.",
        "timestamp": "2026-10-26T09:00:00+00:00",
        "category": "Benign",
        "label": "non_suspicious",
        "campaign": "benign_clinic",
        "gold_entities": [("date", "2026-10-28")],
    },
    {
        "channel": "email",
        "filename": "benign_2_email.eml",
        "text": "From: noreply@university.edu\nSubject: Semester Lab Schedule\nHi class, please review the syllabus uploaded to the campus portal before Monday.",
        "timestamp": "2026-10-21T12:00:00+00:00",
        "category": "Benign",
        "label": "non_suspicious",
        "campaign": "benign_edu",
        "gold_entities": [("email", "noreply@university.edu"), ("domain", "university.edu")],
    },
    {
        "channel": "call_transcript",
        "filename": "benign_3_call.txt",
        "text": "Agent: Thank you for calling City Library. Your book reservation is ready at the front desk until Friday. Caller: Thanks, I will pick it up tomorrow.",
        "timestamp": "2026-10-22T14:00:00+00:00",
        "category": "Benign",
        "label": "non_suspicious",
        "campaign": "benign_lib",
        "gold_entities": [],
    },
    {
        "channel": "sms",
        "filename": "benign_4_sms.txt",
        "text": "Hi Mom, I landed safely in Chicago and am heading to the hotel now. Talk to you tonight!",
        "timestamp": "2026-10-23T19:00:00+00:00",
        "category": "Benign",
        "label": "non_suspicious",
        "campaign": "benign_personal",
        "gold_entities": [],
    },
    {
        "channel": "email",
        "filename": "benign_5_email.eml",
        "text": "From: team@acme-engineering.com\nSubject: Sprint Retro Notes\nHere are the action items from today's sprint review meeting. No urgent changes needed.",
        "timestamp": "2026-10-24T16:00:00+00:00",
        "category": "Benign",
        "label": "non_suspicious",
        "campaign": "benign_work",
        "gold_entities": [("email", "team@acme-engineering.com"), ("domain", "acme-engineering.com")],
    },
    {
        "channel": "sms",
        "filename": "benign_6_sms.txt",
        "text": "Your pharmacy prescription #4419 is ready for pickup at CVS Main Street during regular hours.",
        "timestamp": "2026-10-25T11:30:00+00:00",
        "category": "Benign",
        "label": "non_suspicious",
        "campaign": "benign_rx",
        "gold_entities": [("organisation", "CVS")],
    },
    {
        "channel": "call_transcript",
        "filename": "benign_7_call.txt",
        "text": "Caller: Hi, can I reschedule my internet technician visit to Tuesday afternoon? Agent: Certainly, moved to Tuesday at 2 PM.",
        "timestamp": "2026-10-26T15:00:00+00:00",
        "category": "Benign",
        "label": "non_suspicious",
        "campaign": "benign_isp",
        "gold_entities": [],
    },
    {
        "channel": "email",
        "filename": "benign_8_email.eml",
        "text": "From: billing@waterutility.org\nSubject: Monthly Water Statement\nYour monthly statement of $42.10 is available in your customer portal.",
        "timestamp": "2026-10-27T08:00:00+00:00",
        "category": "Benign",
        "label": "non_suspicious",
        "campaign": "benign_util",
        "gold_entities": [("email", "billing@waterutility.org"), ("domain", "waterutility.org"), ("amount", "USD 42.10")],
    },
]

# Additional labelled benign messages used solely to balance supervised TF-IDF + LogReg training
EXTRA_BENIGN_TRAINING_SAMPLES: List[str] = [
    "Hey, are we still meeting for coffee at 4 PM near campus?",
    "Your package from the bookstore arrived at the apartment mailroom.",
    "Team standup moved to Conference Room B today at 10:00 AM.",
    "Monthly electricity bill receipt: $68.40 paid automatically via autopay.",
    "Thanks for attending the IEEE student seminar on machine learning.",
    "Flight BA214 departs on time from Terminal 3 at 07:45.",
    "Your library book 'Pattern Recognition' is due next Monday.",
    "Lunch order is confirmed for 12:30 PM at the cafeteria.",
    "Reminder: Parent-teacher conference is scheduled for November 5.",
    "Your gym membership has been renewed for another month.",
    "Good morning! Please share the slides before the 2 PM project demo.",
    "Order #99210 from Local Bakery has been picked up. Enjoy!",
    "Lab server maintenance will occur Sunday between 2 AM and 4 AM.",
    "Happy birthday! Wishing you a wonderful year ahead.",
    "Meeting minutes attached for the quarterly budget planning session.",
    "Weather alert: Light rain expected tonight, carry an umbrella.",
    "Your train ticket PNR 481209 is confirmed for Coach B2 Seat 14.",
    "Thank you for submitting your assignment on time.",
    "Hi, please call me back when you are free after your lecture.",
    "Grocery delivery will arrive between 6 PM and 7 PM today.",
]


def load_public_smishtank_records(db: Session, limit: int = 80) -> Dict[str, Any]:
    """Load public SmishTank SMS dataset records into SQLite with dataset_classification='public'."""
    if not PUBLIC_SMISHTANK_CSV.exists():
        return {"loaded": 0, "skipped": 0, "error": f"Dataset not found at {PUBLIC_SMISHTANK_CSV}"}

    df = pd.read_csv(PUBLIC_SMISHTANK_CSV, encoding="iso-8859-1")
    loaded = 0
    skipped = 0

    for _, row in df.head(limit).iterrows():
        text = str(row.get("MainText") or row.get("Fulltext") or "").strip()
        if not text or text.lower() == "nan":
            skipped += 1
            continue
        msg_id = str(row.get("messageid", "")).strip()
        fname = f"smishtank_{msg_id}.txt"
        # Skip if already imported
        exists = db.query(Report).filter(Report.filename == fname, Report.dataset_classification == "public").first()
        if exists is not None:
            skipped += 1
            continue

        ts_raw = str(row.get("timeReceived") or "").strip()
        rep_ts = parse_timestamp_safe(ts_raw)
        cat = str(row.get("Message Categories") or "Uncategorized").strip()
        brand = str(row.get("Brand") or "").strip()
        url = str(row.get("Url") or "").strip()
        sender = str(row.get("Sender") or "").strip()

        rep = ingest_report_record(
            db,
            original_content=text,
            channel="sms",
            filename=fname,
            source_type="public_dataset",
            dataset_classification="public",
            metadata={
                "smishtank_messageid": msg_id,
                "sender": sender,
                "sender_type": str(row.get("SenderType") or ""),
                "brand": brand if brand.lower() != "nan" else "",
                "url": url if url.lower() != "nan" else "",
                "registrar": str(row.get("Domain Registrar") or ""),
            },
            report_timestamp=rep_ts,
            scam_category=cat if cat.lower() != "nan" else "Uncategorized",
            ground_truth_label="suspicious",  # SmishTank consists of verified smishing reports
            campaign_tag=f"public_{cat.lower().replace(' ', '_')}",
            run_extraction=True,
            actor="dataset_loader",
        )
        classify_report(db, rep)
        loaded += 1

    db.commit()
    return {"loaded": loaded, "skipped": skipped, "dataset_classification": "public"}


def load_synthetic_benchmark_records(db: Session) -> Dict[str, Any]:
    """Load clearly separated synthetic cross-channel dataset (including hard negatives & benign)."""
    loaded = 0
    skipped = 0
    for item in SYNTHETIC_CROSS_CHANNEL_CORPUS:
        exists = (
            db.query(Report)
            .filter(Report.filename == item["filename"], Report.dataset_classification == "synthetic")
            .first()
        )
        if exists is not None:
            skipped += 1
            continue
        rep_ts = parse_timestamp_safe(item["timestamp"])
        rep = ingest_report_record(
            db,
            original_content=item["text"],
            channel=item["channel"],
            filename=item["filename"],
            source_type="synthetic_dataset",
            dataset_classification="synthetic",
            metadata={"synthetic_campaign": item["campaign"]},
            report_timestamp=rep_ts,
            scam_category=item["category"],
            ground_truth_label=item["label"],
            campaign_tag=item["campaign"],
            run_extraction=True,
            actor="synthetic_loader",
        )
        classify_report(db, rep)
        loaded += 1
    db.commit()
    return {"loaded": loaded, "skipped": skipped, "dataset_classification": "synthetic"}


def train_classifier_from_labelled_data(db: Session) -> Dict[str, Any]:
    """Train TF-IDF + LogisticRegression strictly using explicitly labelled records."""
    labelled: List[Tuple[str, str]] = []

    # 1. Labelled DB reports (public SmishTank suspicious + synthetic labelled records)
    db_reports = db.query(Report).filter(Report.ground_truth_label.in_(["suspicious", "non_suspicious"])).order_by(Report.id).all()
    for r in db_reports:
        labelled.append((r.original_content, str(r.ground_truth_label)))

    # 2. If few public records in DB, supplement suspicious samples directly from SmishTank CSV
    suspicious_count = sum(1 for _, lbl in labelled if lbl == "suspicious")
    if suspicious_count < 60 and PUBLIC_SMISHTANK_CSV.exists():
        df = pd.read_csv(PUBLIC_SMISHTANK_CSV, encoding="iso-8859-1")
        for _, row in df.head(120).iterrows():
            txt = str(row.get("MainText") or "").strip()
            if txt and txt.lower() != "nan":
                labelled.append((txt, "suspicious"))

    # 3. Balance with explicitly labelled benign samples
    benign_count = sum(1 for _, lbl in labelled if lbl == "non_suspicious")
    if benign_count < 25:
        for txt in EXTRA_BENIGN_TRAINING_SAMPLES:
            labelled.append((txt, "non_suspicious"))

    metrics = train_and_save_classifier(
        db,
        labelled_samples=labelled,
        dataset_scope="labelled_public_and_synthetic",
    )

    # Refresh classification predictions on existing reports
    for r in db.query(Report).all():
        classify_report(db, r)
    db.commit()
    return metrics


def bootstrap_initial_workspace(db: Session) -> Dict[str, Any]:
    """Bootstrap empty database on first startup with separated public + synthetic data, trained ML, and candidate links."""
    if db.query(Report).count() > 0:
        return {"bootstrapped": False, "existing_reports": db.query(Report).count()}

    pub = load_public_smishtank_records(db, limit=60)
    syn = load_synthetic_benchmark_records(db)
    ml_metrics = train_classifier_from_labelled_data(db)
    corr = run_cross_channel_correlation(db, min_score=0.20, limit_reports=100, actor="bootstrap")
    clusters = generate_candidate_clusters(db, min_score=0.42, actor="bootstrap")
    dna = analyze_campaign_dna(db, min_score=0.25, actor="bootstrap")
    return {
        "bootstrapped": True,
        "public": pub,
        "synthetic": syn,
        "ml_version": ml_metrics.get("version_tag"),
        "relationships_created": corr.get("relationships_saved", 0),
        "clusters_created": len(clusters),
        "campaigns_created": dna.get("generated_count", 0),
    }
