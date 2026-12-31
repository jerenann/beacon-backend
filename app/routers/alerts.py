from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import models, schemas
from app.dependencies import get_db
from app.permissions import visible_students_filter
from app.routers.auth import get_current_user


router = APIRouter(prefix="/alerts", tags=["Alerts"])


def accessible_alerts(db, current_user):
    return (
        db.query(models.Alert)
        .join(
            models.Student,
            models.Alert.student_db_id == models.Student.id,
        )
        .filter(
            models.Student.is_active.is_(True),
            visible_students_filter(current_user),
        )
    )


@router.get("/", response_model=list[schemas.AlertRead])
def list_alerts(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    return accessible_alerts(
        db, current_user
    ).order_by(models.Alert.created_at.desc()).all()


@router.patch(
    "/{alert_id}/read",
    response_model=schemas.AlertRead,
)
def mark_alert_as_read(
    alert_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    alert = accessible_alerts(db, current_user).filter(
        models.Alert.id == alert_id
    ).first()

    if alert is None:
        raise HTTPException(404, "Alert not found")

    alert.status = models.AlertStatus.READ
    db.commit()
    db.refresh(alert)
    return alert