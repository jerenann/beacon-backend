from fastapi import HTTPException
from sqlalchemy import false, select, true
from sqlalchemy.orm import Session

from app.models import Student, TeachingClass, User, UserRole


def visible_students_filter(user: User):
    if not user.is_active:
        return false()

    if user.role == UserRole.ADMIN:
        return true()

    if user.role == UserRole.FACULTY_ADVISOR:
        return Student.classroom.has(
            (TeachingClass.advisor_id == user.id)
            & TeachingClass.is_active.is_(True)
        )

    if user.role == UserRole.COORDINATOR:
        department = (user.department or "").strip()

        if department:
            return Student.classroom.has(
                (TeachingClass.department == department)
                & TeachingClass.is_active.is_(True)
            )

    return false()


def get_student_or_404(
    db: Session,
    student_id: int,
    user: User,
) -> Student:
    student = db.scalar(
        select(Student).where(
            Student.id == student_id,
            Student.is_active.is_(True),
            visible_students_filter(user),
        )
    )

    if student is None:
        raise HTTPException(
            status_code=404,
            detail="Student not found",
        )

    return student