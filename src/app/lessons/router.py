import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db_session
from app.lessons.models import Lesson
from app.lessons.schemas import LessonCreate, LessonOut
from app.modules.models import Module

router = APIRouter(prefix="/lessons", tags=["Lessons"])


@router.post("", response_model=LessonOut, status_code=status.HTTP_201_CREATED)
async def create_lesson(payload: LessonCreate, db: AsyncSession = Depends(get_db_session)) -> Lesson:
    module = await db.scalar(select(Module).where(Module.id == payload.module_id))
    if module is None:
        raise HTTPException(status_code=404, detail="Module not found")

    lesson = Lesson(module_id=payload.module_id, title=payload.title, lesson_type=payload.lesson_type)
    db.add(lesson)
    try:
        await db.commit()
        await db.refresh(lesson)
    except SQLAlchemyError as exc:
        await db.rollback()
        raise HTTPException(status_code=500, detail="Database error while creating lesson") from exc
    return lesson


@router.get("", response_model=list[LessonOut])
async def list_lessons(
    module_id: uuid.UUID = Query(..., description="Filter lessons by parent module"),
    db: AsyncSession = Depends(get_db_session),
) -> list[Lesson]:
    result = await db.execute(
        select(Lesson).where(Lesson.module_id == module_id).order_by(Lesson.title.asc())
    )
    return list(result.scalars().all())
