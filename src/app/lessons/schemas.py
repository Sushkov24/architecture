import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.lessons.models import LessonType


class LessonCreate(BaseModel):
    module_id: uuid.UUID
    title: str = Field(min_length=1, max_length=255)
    lesson_type: LessonType


class LessonOut(BaseModel):
    id: uuid.UUID
    module_id: uuid.UUID
    title: str
    lesson_type: LessonType

    model_config = ConfigDict(from_attributes=True)
