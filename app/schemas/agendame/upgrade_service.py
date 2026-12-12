from datetime import datetime
from decimal import Decimal as PyDecimal

from pydantic import BaseModel


class UpdateServices(BaseModel):
    name: str | None = None
    description: str | None = None
    price: PyDecimal | None = None
    duration_minutes: int | None = None
    is_active: bool | None = None
    updated_at: datetime | None = None

    class Config:
        json_encoders = {PyDecimal: str}
