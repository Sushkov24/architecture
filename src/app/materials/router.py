import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db_session
from app.core.media_engine import MediaEngineError, media_engine
from app.lessons.models import Lesson
from app.materials.models import Material, MaterialStatus
from app.materials.schemas import MaterialCreate, MaterialOut, MaterialUpload, MaterialUploadOut

router = APIRouter(prefix="/materials", tags=["Materials"])


@router.post("", response_model=MaterialUploadOut, status_code=status.HTTP_201_CREATED)
async def create_material(payload: MaterialCreate, db: AsyncSession = Depends(get_db_session)) -> MaterialUploadOut:
    lesson = await db.scalar(select(Lesson).where(Lesson.id == payload.lesson_id))
    if lesson is None:
        raise HTTPException(status_code=404, detail="Lesson not found")

    material_id = uuid.uuid4()
    s3_key = f"materials/{payload.lesson_id}/{material_id}/{payload.filename}"

    material = Material(id=material_id, lesson_id=payload.lesson_id, s3_path=s3_key, status=MaterialStatus.pending)
    db.add(material)
    try:
        await db.commit()
        await db.refresh(material)
    except SQLAlchemyError as exc:
        await db.rollback()
        raise HTTPException(status_code=500, detail="Database error while creating material") from exc

    try:
        upload_form = media_engine.generate_upload_form(key=s3_key, content_type=payload.content_type)
    except MediaEngineError as exc:
        raise HTTPException(status_code=502, detail="Failed to generate presigned upload data") from exc

    return MaterialUploadOut(
        **MaterialOut.model_validate(material).model_dump(),
        upload=MaterialUpload(url=upload_form["url"], fields=upload_form["fields"]),
    )


@router.get("", response_model=list[MaterialOut])
async def list_materials(
    lesson_id: uuid.UUID = Query(..., description="Filter materials by lesson"),
    db: AsyncSession = Depends(get_db_session),
) -> list[Material]:
    result = await db.execute(
        select(Material).where(Material.lesson_id == lesson_id).order_by(Material.id.asc())
    )
    return list(result.scalars().all())
