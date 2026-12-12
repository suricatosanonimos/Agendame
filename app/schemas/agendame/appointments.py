from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator

# ==========================================================
# 1. FILTROS E LISTAGENS
# ==========================================================


class AppointmentsToday(BaseModel):
    """
    Schema de filtro para busca de agendamentos.
    Usado no POST /appointments
    """

    day: date | None = Field(
        default=None,
        description="Data dos agendamentos (YYYY-MM-DD). Se None, usa o dia atual.",
    )
    limit: int | None = Field(
        default=100, ge=1, le=500, description="Quantidade máxima de registros"
    )
    offset: int | None = Field(default=0, ge=0, description="Offset para paginação")
    service_id: int | None = Field(
        default=None, description="Filtrar por serviço específico"
    )
    customer_name: str | None = Field(
        default=None, description="Filtro por nome do cliente"
    )
    status: str | None = Field(
        default=None,
        description="Status do agendamento (ex: scheduled, canceled, done)",
    )

    class Config:
        json_schema_extra = {
            "example": {
                "day": "2026-01-28",
                "limit": 20,
                "offset": 0,
                "service_id": 3,
                "customer_name": "joão",
                "status": "scheduled",
            }
        }


class AppointmentsFilter(BaseModel):
    start_date: date | None = Field(None, description="Data inicial (YYYY-MM-DD)")
    end_date: date | None = Field(None, description="Data final (YYYY-MM-DD)")
    status: str | None = Field(None, description="Status do agendamento")
    client_name: str | None = Field(None, description="Nome do cliente")
    service_id: int | None = Field(None, description="ID do serviço")
    offset: int = Field(0, ge=0, description="Offset para paginação")
    limit: int = Field(100, ge=1, le=200, description="Limite de resultados")


# ==========================================================
# 2. RESPOSTAS
# ==========================================================


class AppointmentResponse(BaseModel):
    id: int
    date: date
    time: str
    client: dict
    service: dict
    status: str
    notes: str | None = None
    created_at: str

    class Config:
        from_attributes = True


class AppointmentsListResponse(BaseModel):
    appointments: list[AppointmentResponse]
    total: int
    offset: int
    limit: int


class AppointmentCreatedResponse(BaseModel):
    id: int
    client_name: str
    client_phone: str
    service_name: str
    appointment_date: date
    appointment_time: str
    price: Decimal
    status: str
    confirmation_code: str
    message: str


# ==========================================================
# 3. CRIAÇÃO
# ==========================================================


class CreateAppointmentInternal(BaseModel):
    client_name: str = Field(..., max_length=200, description="Nome do cliente")
    client_phone: str = Field(..., max_length=20, description="Telefone do cliente")
    service_id: int = Field(..., description="ID do serviço")
    appointment_date: date = Field(..., description="Data do agendamento")
    appointment_time: str = Field(..., description="Horário do agendamento (HH:MM)")
    notes: str | None = Field(None, description="Observações")

    @field_validator("appointment_time")
    @classmethod
    def validate_time_format(cls, v: str) -> str:
        if not v or ":" not in v:
            raise ValueError("Formato de hora inválido. Use HH:MM")
        try:
            hour, minute = map(int, v.split(":"))
            if not (0 <= hour <= 23) or not (0 <= minute <= 59):
                raise ValueError("Hora inválida")
        except ValueError as e:
            raise ValueError("Formato de hora inválido. Use HH:MM") from e
        return v


# ==========================================================
# 4. ATUALIZAÇÃO PARCIAL (A SOLUÇÃO)
# ==========================================================


class UpdateAppointmentSchema(BaseModel):
    """
    Schema para atualização parcial.
    Ao usar .model_dump(exclude_unset=True) na rota, apenas os campos
    enviados no JSON serão atualizados no banco.
    """

    client_name: str | None = None
    client_phone: str | None = None
    service_id: int | None = None
    appointment_date: date | None = None
    appointment_time: str | None = None
    price: Decimal | None = None
    status: str | None = None
    notes: str | None = None

    @field_validator("appointment_time", mode="before")
    @classmethod
    def clean_and_validate_time(cls, v):
        # Ignora o "string" padrão do Swagger
        if v is None or str(v).strip().lower() in ("string", ""):
            return None
        try:
            datetime.strptime(str(v), "%H:%M")
        except ValueError as e:
            raise ValueError("Formato de horário inválido. Use HH:MM") from e
        return str(v)

    @field_validator("status", mode="before")
    @classmethod
    def clean_and_validate_status(cls, v):
        # Ignora o "string" padrão do Swagger
        if v is None or str(v).strip().lower() in ("string", ""):
            return None
        valid_statuses = ["scheduled", "confirmed", "completed", "cancelled", "no_show"]
        if v not in valid_statuses:
            raise ValueError(f'Status inválido. Use: {", ".join(valid_statuses)}')
        return v

    @field_validator("client_name", "client_phone", "notes", mode="before")
    @classmethod
    def clean_strings(cls, v):
        # Ignora o "string" padrão do Swagger
        if v is None or str(v).strip().lower() == "string":
            return None
        return str(v).strip()

    class Config:
        arbitrary_types_allowed = True
        # Garante que campos não enviados sejam excluídos ao usar .dict()
        extra = "ignore"
