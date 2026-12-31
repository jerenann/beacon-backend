from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models, schemas
from app.dependencies import get_db
from app.permissions import (
    get_student_or_404,
    visible_students_filter,
)
from app.routers.auth import get_current_user, require_roles
from app.services.audit import create_audit_log


router = APIRouter(prefix="/students", tags=["Students"])


@router.post(
    "/",
    response_model=schemas.StudentRead,
    status_code=status.HTTP_201_CREATED,
)
def create_student(
    data: schemas.StudentCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles(models.UserRole.ADMIN)
    ),
):
    classroom = db.get(models.TeachingClass, data.class_id)

    if classroom is None or not classroom.is_active:
        raise HTTPException(400, "Select an active class")

    advisor = db.get(models.User, classroom.advisor_id)

    if (
        advisor is None
        or not advisor.is_active
        or advisor.role != models.UserRole.FACULTY_ADVISOR
    ):
        raise HTTPException(
            400, "The class needs an active faculty advisor"
        )

    student = models.Student(
        student_id=data.student_id.strip(),
        full_name=data.full_name.strip(),
        class_id=classroom.id,
        admission_year=data.admission_year,
        department=classroom.department,
        program=classroom.program,
        semester=classroom.semester,
        batch=classroom.batch,
        class_name=classroom.section,
        advisor_id=classroom.advisor_id,
    )

    if not student.student_id or not student.full_name:
        raise HTTPException(400, "Student ID and name are required")

    db.add(student)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            409, "Student ID already exists or references are invalid"
        )

    db.refresh(student)

    create_audit_log(
        db=db,
        user_id=current_user.id,
        action="CREATE_STUDENT",
        entity_type="Student",
        entity_id=str(student.id),
        details=f"Created student {student.student_id}",
    )

    return student


@router.get("/", response_model=list[schemas.StudentRead])
def list_students(
    department: str | None = None,
    semester: int | None = None,
    class_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    query = (
        db.query(models.Student)
        .join(models.TeachingClass)
        .filter(
            models.Student.is_active.is_(True),
            models.TeachingClass.is_active.is_(True),
            visible_students_filter(current_user),
        )
    )

    if department:
        query = query.filter(
            models.TeachingClass.department
            == department.strip().upper()
        )

    if semester is not None:
        query = query.filter(
            models.TeachingClass.semester == semester
        )

    if class_id is not None:
        query = query.filter(
            models.TeachingClass.id == class_id
        )

    return query.order_by(models.Student.student_id).all()


@router.get(
    "/{student_db_id}",
    response_model=schemas.StudentRead,
)
def get_student(
    student_db_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    return get_student_or_404(
        db, student_db_id, current_user
    )