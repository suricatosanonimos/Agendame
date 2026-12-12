from datetime import datetime

from pydantic import BaseModel


class ServiceItem(BaseModel):
    id: int
    name: str
    description: str | None
    price: str
    duration_minutes: int
    order: int
    is_active: bool
    created_at: datetime | None
    updated_at: datetime | None


# TODO: Remove esse Schemas
class ServiceListResponse(BaseModel):
    status: str
    services: list[ServiceItem]
