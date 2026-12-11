from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.controllers.agendame.appointments import Appointments
from app.service.jwt.depends import SystemUser, get_current_user

router = APIRouter(tags=['profile'])


class DayHours(BaseModel):
    """Horário de um dia. Para fechar o dia, envie open e close como null."""

    open: Optional[str] = None  # formato HH:MM, ex.: '09:00'
    close: Optional[str] = None  # formato HH:MM, ex.: '18:00'


@router.put(
    '/agendame/business-hours/profile',
    response_model=Dict[str, Any],
)
async def update_business_hours(
    business_hours: Dict[str, DayHours],
    current_user: SystemUser = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Atualiza os horários de funcionamento do negócio do dono logado.

    A atualização é parcial: só os dias enviados são alterados.
    Dias válidos: monday, tuesday, wednesday, thursday, friday, saturday, sunday.

    Exemplo de corpo:
        {
            "monday": {"open": "08:00", "close": "19:00"},
            "sunday": {"open": null, "close": null}
        }
    """
    try:
        # A empresa vem sempre do usuário autenticado, nunca da requisição
        appointments_domain = Appointments(target_company_id=current_user.id)

        return await appointments_domain.update_business_hours(
            {
                day: {'open': hours.open, 'close': hours.close}
                for day, hours in business_hours.items()
            }
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Erro ao atualizar horários de funcionamento: {str(e)}',
        )