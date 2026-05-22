from fastapi import FastAPI

from app.core.db import engine
from app.core.config import settings
from app.lessons import models as lesson_models  # noqa: F401
from app.materials import models as material_models  # noqa: F401
from app.models_base import Base
from app.modules import models as module_models  # noqa: F401
from app.modules.router import router as modules_router
from app.lessons.router import router as lessons_router
from app.materials.router import router as materials_router

app = FastAPI(title="Content Service", version="2.0.0")


@app.on_event("startup")
async def startup() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(modules_router, prefix=settings.api_prefix)
app.include_router(lessons_router, prefix=settings.api_prefix)
app.include_router(materials_router, prefix=settings.api_prefix)
