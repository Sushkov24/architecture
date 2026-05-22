import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db_session
from app.modules.models import Module
from app.modules.schemas import ModuleCreate, ModuleOut

router = APIRouter(prefix="/modules", tags=["Modules"])


@router.post("", response_model=ModuleOut, status_code=status.HTTP_201_CREATED)
async def create_module(payload: ModuleCreate, db: AsyncSession = Depends(get_db_session)) -> Module:
    module = Module(course_id=payload.course_id, title=payload.title)
    db.add(module)
    try:
        await db.commit()
        await db.refresh(module)
    except SQLAlchemyError as exc:
        await db.rollback()
        raise HTTPException(status_code=500, detail="Database error while creating module") from exc
    return module


@router.get("", response_model=list[ModuleOut])
async def list_modules(
    course_id: uuid.UUID | None = Query(default=None),
    db: AsyncSession = Depends(get_db_session),
) -> list[Module]:
    stmt = select(Module)
    if course_id is not None:
        stmt = stmt.where(Module.course_id == course_id)
    result = await db.execute(stmt.order_by(Module.title.asc()))
    return list(result.scalars().all())
