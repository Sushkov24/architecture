import uuid

from pydantic import BaseModel, ConfigDict, Field


class ModuleCreate(BaseModel):
    course_id: uuid.UUID
    title: str = Field(min_length=1, max_length=255)


class ModuleOut(BaseModel):
    id: uuid.UUID
    course_id: uuid.UUID
    title: str

    model_config = ConfigDict(from_attributes=True)
