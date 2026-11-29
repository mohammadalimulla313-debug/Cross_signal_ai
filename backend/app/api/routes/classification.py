"""ML Scam Classification prediction, training, and metrics endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ...core.permissions import require_roles
from ...core.security import rate_limit_expensive
from ...database import get_db
from ...models import User
from ...ml.evaluate import get_latest_model_metrics, list_model_versions
from ...ml.predict import predict_suspicious_message
from ...schemas.report import ClassificationPredictRequest, ClassificationPredictResponse
from ...services.dataset_service import train_classifier_from_labelled_data

router = APIRouter(prefix="/classification", tags=["classification"])


@router.post("/predict", response_model=ClassificationPredictResponse)
def predict_message(payload: ClassificationPredictRequest) -> ClassificationPredictResponse:
    res = predict_suspicious_message(payload.text)
    return ClassificationPredictResponse(**res)


@router.post("/train")
def train_classifier(
    request: Request,
    _admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    rate_limit_expensive(request)
    return train_classifier_from_labelled_data(db)


@router.get("/metrics")
def classification_metrics(db: Session = Depends(get_db)):
    return {
        "latest": get_latest_model_metrics(db),
        "versions": list_model_versions(db),
    }
