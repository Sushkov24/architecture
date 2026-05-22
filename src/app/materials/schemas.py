import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.materials.models import MaterialStatus


class MaterialCreate(BaseModel):
    lesson_id: uuid.UUID
    filename: str = Field(min_length=1, max_length=512)
    content_type: str = Field(default="application/octet-stream")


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
