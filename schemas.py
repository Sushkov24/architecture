import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from models import LessonType, MaterialStatus


class ModuleBase(BaseModel):
    title: str = Field(min_length=1, max_length=255)


class ModuleCreate(ModuleBase):
    course_id: uuid.UUID


class ModuleUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)


class ModuleOut(ModuleBase):
    id: uuid.UUID
    course_id: uuid.UUID

    model_config = ConfigDict(from_attributes=True)


class LessonBase(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    lesson_type: LessonType


class LessonCreate(LessonBase):
    pass


class LessonUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    lesson_type: LessonType | None = None


class LessonOut(LessonBase):
    id: uuid.UUID
    module_id: uuid.UUID

    model_config = ConfigDict(from_attributes=True)


class MaterialCreate(BaseModel):
    filename: str = Field(min_length=1, max_length=512)
    content_type: str = Field(default="application/octet-stream", min_length=1, max_length=255)


class MaterialUpdate(BaseModel):
    status: MaterialStatus


class MaterialOut(BaseModel):
    id: uuid.UUID
    lesson_id: uuid.UUID
    s3_path: str
    status: MaterialStatus

    model_config = ConfigDict(from_attributes=True)


class MaterialUpload(BaseModel):
    url: str
    fields: dict[str, str]


class MaterialUploadOut(MaterialOut):
    upload: MaterialUpload


class EventPayload(BaseModel):
    event_id: uuid.UUID
    event_type: str
    entity_type: str
    entity_id: uuid.UUID
    timestamp: str
    payload: dict[str, Any]
