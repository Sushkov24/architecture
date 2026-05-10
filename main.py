import json
import os
import uuid
from datetime import UTC, datetime
from typing import Any

import pika
from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import Select, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from database import engine, get_db_session
from models import Base, Lesson, Material, MaterialStatus, Module
from s3_service import S3Service, S3ServiceError
from schemas import (
    LessonCreate,
    LessonOut,
    LessonUpdate,
    MaterialCreate,
    MaterialOut,
    MaterialUpdate,
    MaterialUpload,
    MaterialUploadOut,
    ModuleCreate,
    ModuleOut,
    ModuleUpdate,
)

app = FastAPI(title="Content Service", version="1.0.0")
s3_service = S3Service()

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "broker")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "guest")
RABBITMQ_PASSWORD = os.getenv("RABBITMQ_PASSWORD", "guest")
CONTENT_EXCHANGE = os.getenv("CONTENT_EXCHANGE", "content.updates")


@app.on_event("startup")
async def on_startup() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        s3_service.ensure_bucket()
    except S3ServiceError as exc:
        raise RuntimeError("S3 bucket setup failed") from exc


def _publish_event(event_type: str, entity_type: str, entity_id: uuid.UUID, payload: dict[str, Any]) -> None:
    message = {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "entity_type": entity_type,
        "entity_id": str(entity_id),
        "timestamp": datetime.now(UTC).isoformat(),
        "payload": payload,
    }

    credentials = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASSWORD)
    parameters = pika.ConnectionParameters(
        host=RABBITMQ_HOST,
        port=RABBITMQ_PORT,
        credentials=credentials,
    )

    connection = None
    channel = None
    try:
        connection = pika.BlockingConnection(parameters)
        channel = connection.channel()
        channel.exchange_declare(exchange=CONTENT_EXCHANGE, exchange_type="fanout", durable=True)
        channel.basic_publish(
            exchange=CONTENT_EXCHANGE,
            routing_key="",
            body=json.dumps(message).encode("utf-8"),
            properties=pika.BasicProperties(content_type="application/json", delivery_mode=2),
        )
    except Exception:
        # Event delivery failure should not break core write operations.
        pass
    finally:
        if channel is not None and channel.is_open:
            channel.close()
        if connection is not None and connection.is_open:
            connection.close()


async def _fetch_one_or_404(session: AsyncSession, stmt: Select[Any], entity_name: str) -> Any:
    result = await session.execute(stmt)
    obj = result.scalar_one_or_none()
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{entity_name} not found")
    return obj


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/modules", response_model=ModuleOut, status_code=status.HTTP_201_CREATED)
async def create_module(payload: ModuleCreate, db: AsyncSession = Depends(get_db_session)) -> Module:
    module = Module(course_id=payload.course_id, title=payload.title)
    db.add(module)
    try:
        await db.commit()
        await db.refresh(module)
    except SQLAlchemyError as exc:
        await db.rollback()
        raise HTTPException(status_code=500, detail="Database error during module creation") from exc

    _publish_event("created", "module", module.id, {"course_id": str(module.course_id), "title": module.title})
    return module


@app.get("/modules", response_model=list[ModuleOut])
async def list_modules(course_id: uuid.UUID | None = None, db: AsyncSession = Depends(get_db_session)) -> list[Module]:
    stmt = select(Module)
    if course_id is not None:
        stmt = stmt.where(Module.course_id == course_id)

    result = await db.execute(stmt.order_by(Module.title.asc()))
    return list(result.scalars().all())


@app.get("/modules/{module_id}", response_model=ModuleOut)
async def get_module(module_id: uuid.UUID, db: AsyncSession = Depends(get_db_session)) -> Module:
    return await _fetch_one_or_404(db, select(Module).where(Module.id == module_id), "Module")


@app.patch("/modules/{module_id}", response_model=ModuleOut)
async def update_module(
    module_id: uuid.UUID,
    payload: ModuleUpdate,
    db: AsyncSession = Depends(get_db_session),
) -> Module:
    module = await _fetch_one_or_404(db, select(Module).where(Module.id == module_id), "Module")
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(module, field, value)

    try:
        await db.commit()
        await db.refresh(module)
    except SQLAlchemyError as exc:
        await db.rollback()
        raise HTTPException(status_code=500, detail="Database error during module update") from exc

    _publish_event("updated", "module", module.id, updates)
    return module


@app.delete("/modules/{module_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_module(module_id: uuid.UUID, db: AsyncSession = Depends(get_db_session)) -> None:
    module = await _fetch_one_or_404(db, select(Module).where(Module.id == module_id), "Module")

    try:
        await db.delete(module)
        await db.commit()
    except SQLAlchemyError as exc:
        await db.rollback()
        raise HTTPException(status_code=500, detail="Database error during module deletion") from exc

    _publish_event("deleted", "module", module_id, {})


@app.post("/modules/{module_id}/lessons", response_model=LessonOut, status_code=status.HTTP_201_CREATED)
async def create_lesson(
    module_id: uuid.UUID,
    payload: LessonCreate,
    db: AsyncSession = Depends(get_db_session),
) -> Lesson:
    await _fetch_one_or_404(db, select(Module).where(Module.id == module_id), "Module")
    lesson = Lesson(module_id=module_id, title=payload.title, lesson_type=payload.lesson_type)
    db.add(lesson)

    try:
        await db.commit()
        await db.refresh(lesson)
    except SQLAlchemyError as exc:
        await db.rollback()
        raise HTTPException(status_code=500, detail="Database error during lesson creation") from exc

    _publish_event(
        "created",
        "lesson",
        lesson.id,
        {"module_id": str(lesson.module_id), "title": lesson.title, "lesson_type": lesson.lesson_type.value},
    )
    return lesson


@app.get("/modules/{module_id}/lessons", response_model=list[LessonOut])
async def list_module_lessons(module_id: uuid.UUID, db: AsyncSession = Depends(get_db_session)) -> list[Lesson]:
    await _fetch_one_or_404(db, select(Module).where(Module.id == module_id), "Module")
    result = await db.execute(select(Lesson).where(Lesson.module_id == module_id).order_by(Lesson.title.asc()))
    return list(result.scalars().all())


@app.get("/lessons/{lesson_id}", response_model=LessonOut)
async def get_lesson(lesson_id: uuid.UUID, db: AsyncSession = Depends(get_db_session)) -> Lesson:
    return await _fetch_one_or_404(db, select(Lesson).where(Lesson.id == lesson_id), "Lesson")


@app.patch("/lessons/{lesson_id}", response_model=LessonOut)
async def update_lesson(
    lesson_id: uuid.UUID,
    payload: LessonUpdate,
    db: AsyncSession = Depends(get_db_session),
) -> Lesson:
    lesson = await _fetch_one_or_404(db, select(Lesson).where(Lesson.id == lesson_id), "Lesson")
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(lesson, field, value)

    try:
        await db.commit()
        await db.refresh(lesson)
    except SQLAlchemyError as exc:
        await db.rollback()
        raise HTTPException(status_code=500, detail="Database error during lesson update") from exc

    serializable_updates = {
        key: value.value if hasattr(value, "value") else value for key, value in updates.items()
    }
    _publish_event("updated", "lesson", lesson.id, serializable_updates)
    return lesson


@app.delete("/lessons/{lesson_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lesson(lesson_id: uuid.UUID, db: AsyncSession = Depends(get_db_session)) -> None:
    lesson = await _fetch_one_or_404(db, select(Lesson).where(Lesson.id == lesson_id), "Lesson")

    try:
        await db.delete(lesson)
        await db.commit()
    except SQLAlchemyError as exc:
        await db.rollback()
        raise HTTPException(status_code=500, detail="Database error during lesson deletion") from exc

    _publish_event("deleted", "lesson", lesson_id, {})


@app.post("/lessons/{lesson_id}/materials", response_model=MaterialUploadOut, status_code=status.HTTP_201_CREATED)
async def create_material(
    lesson_id: uuid.UUID,
    payload: MaterialCreate,
    db: AsyncSession = Depends(get_db_session),
) -> MaterialUploadOut:
    await _fetch_one_or_404(db, select(Lesson).where(Lesson.id == lesson_id), "Lesson")

    material_id = uuid.uuid4()
    object_key = f"materials/{lesson_id}/{material_id}/{payload.filename}"

    material = Material(
        id=material_id,
        lesson_id=lesson_id,
        s3_path=object_key,
        status=MaterialStatus.pending,
    )
    db.add(material)

    try:
        await db.commit()
        await db.refresh(material)
    except SQLAlchemyError as exc:
        await db.rollback()
        raise HTTPException(status_code=500, detail="Database error during material creation") from exc

    try:
        presigned = s3_service.generate_presigned_post(key=material.s3_path, content_type=payload.content_type)
    except S3ServiceError as exc:
        raise HTTPException(status_code=502, detail="Failed to generate upload URL") from exc

    _publish_event(
        "created",
        "material",
        material.id,
        {
            "lesson_id": str(material.lesson_id),
            "s3_path": material.s3_path,
            "status": material.status.value,
        },
    )

    return MaterialUploadOut(
        **MaterialOut.model_validate(material).model_dump(),
        upload=MaterialUpload(url=presigned["url"], fields=presigned["fields"]),
    )


@app.get("/lessons/{lesson_id}/materials", response_model=list[MaterialOut])
async def list_lesson_materials(lesson_id: uuid.UUID, db: AsyncSession = Depends(get_db_session)) -> list[Material]:
    await _fetch_one_or_404(db, select(Lesson).where(Lesson.id == lesson_id), "Lesson")
    result = await db.execute(select(Material).where(Material.lesson_id == lesson_id))
    return list(result.scalars().all())


@app.get("/materials/{material_id}", response_model=MaterialOut)
async def get_material(material_id: uuid.UUID, db: AsyncSession = Depends(get_db_session)) -> Material:
    return await _fetch_one_or_404(db, select(Material).where(Material.id == material_id), "Material")


@app.patch("/materials/{material_id}", response_model=MaterialOut)
async def update_material(
    material_id: uuid.UUID,
    payload: MaterialUpdate,
    db: AsyncSession = Depends(get_db_session),
) -> Material:
    material = await _fetch_one_or_404(db, select(Material).where(Material.id == material_id), "Material")
    material.status = payload.status

    try:
        await db.commit()
        await db.refresh(material)
    except SQLAlchemyError as exc:
        await db.rollback()
        raise HTTPException(status_code=500, detail="Database error during material update") from exc

    _publish_event("updated", "material", material.id, {"status": material.status.value})
    return material


@app.delete("/materials/{material_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_material(material_id: uuid.UUID, db: AsyncSession = Depends(get_db_session)) -> None:
    material = await _fetch_one_or_404(db, select(Material).where(Material.id == material_id), "Material")

    try:
        await db.delete(material)
        await db.commit()
    except SQLAlchemyError as exc:
        await db.rollback()
        raise HTTPException(status_code=500, detail="Database error during material deletion") from exc

    _publish_event("deleted", "material", material_id, {})


@app.get("/materials/{material_id}/download-link")
async def generate_download_link(
    material_id: uuid.UUID,
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    material = await _fetch_one_or_404(db, select(Material).where(Material.id == material_id), "Material")
    try:
        download_url = s3_service.generate_presigned_get_url(material.s3_path)
    except S3ServiceError as exc:
        raise HTTPException(status_code=502, detail="Failed to generate download URL") from exc

    return {"download_url": download_url}
