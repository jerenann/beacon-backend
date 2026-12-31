from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import false
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models, schemas
from app.dependencies import get_db
from app.routers.auth import get_current_user, require_roles


router = APIRouter(prefix="/classes", tags=["Classes"])


def require_active_advisor(db: Session, advisor_id: int):
    advisor = db.get(models.User, advisor_id)

    if (
        advisor is None
        or not advisor.is_active
        or advisor.role != models.UserRole.FACULTY_ADVISOR
    ):
        raise HTTPException(
            400, "Select an active faculty advisor"
        )

    return advisor


@router.get("/", response_model=list[schemas.ClassRead])
def list_classes(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    query = db.query(models.TeachingClass).filter(
        models.TeachingClass.is_active.is_(True)
    )

    if current_user.role == models.UserRole.ADMIN:
        pass
    elif current_user.role == models.UserRole.FACULTY_ADVISOR:
        query = query.filter(
            models.TeachingClass.advisor_id == current_user.id
        )
    elif (
        current_user.role == models.UserRole.COORDINATOR
        and current_user.department
    ):
        query = query.filter(
            models.TeachingClass.department
            == current_user.department
        )
    else:
        query = query.filter(false())

    return query.order_by(
        models.TeachingClass.department,
        models.TeachingClass.batch,
        models.TeachingClass.semester,
        models.TeachingClass.section,
    ).all()


@router.post(
    "/",
    response_model=schemas.ClassRead,
    status_code=status.HTTP_201_CREATED,
)
def create_class(
    data: schemas.ClassCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles(models.UserRole.ADMIN)
    ),
):
    require_active_advisor(db, data.advisor_id)

    values = data.model_dump()
    values["department"] = values["department"].upper()
    values["section"] = values["section"].upper()

    classroom = models.TeachingClass(**values)
    db.add(classroom)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            409, "Class already exists or its references are invalid"
        )

    db.refresh(classroom)
    return classroom


@router.patch(
    "/{class_id}/advisor",
    response_model=schemas.ClassRead,
)
def change_class_advisor(
    class_id: int,
    data: schemas.ClassAdvisorUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles(models.UserRole.ADMIN)
    ),
):
    require_active_advisor(db, data.advisor_id)

    classroom = db.get(models.TeachingClass, class_id)

    if classroom is None:
        raise HTTPException(404, "Class not found")

    classroom.advisor_id = data.advisor_id

    # Keep the legacy column synchronized during the transition.
    db.query(models.Student).filter(
        models.Student.class_id == class_id
    ).update(
        {"advisor_id": data.advisor_id},
        synchronize_session=False,
    )

    db.commit()
    db.refresh(classroom)
    return classroom