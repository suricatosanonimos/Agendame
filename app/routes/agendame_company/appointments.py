from datetime import date, timedelta
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.controllers.agendame.appointments import Appointments
from app.schemas.agendame.appointments import (AppointmentCreatedResponse,
                                               AppointmentsFilter,
                                               AppointmentsListResponse,
                                               CreateAppointmentInternal,
                                               UpdateAppointmentSchema)
from app.service.jwt.depends import SystemUser, get_current_user

router = APIRouter(tags=['Agendame - Agendamentos'])

# Status aceitos para um agendamento
VALID_STATUSES = (
    'scheduled',
    'confirmed',
    'completed',
    'cancelled',
    'no_show',
)

# ORDEM DAS ROTAS (importante no FastAPI):
# as rotas com caminho fixo (/today, /upcoming, /available-times, /create ...)
# precisam vir ANTES das rotas dinâmicas (/{appointment_id}). Se a dinâmica
# vier primeiro, ela "captura" o caminho fixo e retorna erro 422.


# ---------------------------------------------------------------------------
# Listagens (painel da empresa)
# ---------------------------------------------------------------------------


@router.post('/agendame/appointments', response_model=AppointmentsListResponse)
async def get_company_appointments(
    filter_data: AppointmentsFilter,
    current_user: SystemUser = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Busca agendamentos da empresa do usuário logado.
    Pode filtrar por data, status, cliente ou serviço, com paginação.
    """
    try:
        appointments_domain = Appointments(target_company_id=current_user.id)

        # Data e status são filtrados no banco
        appointments_list = await appointments_domain.get_company_appointments(
            start_date=filter_data.start_date,
            end_date=filter_data.end_date,
            status=filter_data.status,
        )

        # Nome do cliente e serviço são filtrados aqui
        filtered_appointments = [
            apt
            for apt in appointments_list
            if (
                not filter_data.client_name
                or filter_data.client_name.lower()
                in apt['client']['name'].lower()
            )
            and (
                not filter_data.service_id
                or apt['service']['id'] == filter_data.service_id
            )
        ]

        # Paginação
        offset, limit = filter_data.offset, filter_data.limit

        return {
            'appointments': filtered_appointments[offset : offset + limit],
            'total': len(filtered_appointments),
            'offset': offset,
            'limit': limit,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Erro ao buscar agendamentos: {str(e)}',
        )


@router.get(
    '/agendame/appointments/today', response_model=AppointmentsListResponse
)
async def get_today_appointments(
    current_user: SystemUser = Depends(get_current_user),
    status_filter: Optional[str] = Query(
        None, description='Filtrar por status'
    ),
) -> Dict[str, Any]:
    """
    Busca agendamentos de hoje da empresa.
    """
    try:
        appointments_domain = Appointments(target_company_id=current_user.id)

        today = date.today()
        appointments_list = await appointments_domain.get_company_appointments(
            start_date=today, end_date=today, status=status_filter
        )

        return {
            'appointments': appointments_list,
            'total': len(appointments_list),
            'offset': 0,
            'limit': len(appointments_list),
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Erro ao buscar agendamentos de hoje: {str(e)}',
        )


@router.get('/agendame/appointments/upcoming')
async def get_upcoming_appointments(
    days: int = Query(7, description='Número de dias a frente'),
    current_user: SystemUser = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Busca agendamentos de hoje até os próximos `days` dias.
    """
    try:
        appointments_domain = Appointments(target_company_id=current_user.id)

        today = date.today()
        end_date = today + timedelta(days=days)

        # O filtro de período já é feito na consulta
        appointments_list = await appointments_domain.get_company_appointments(
            start_date=today, end_date=end_date
        )

        return {
            'appointments': appointments_list,
            'total': len(appointments_list),
            'start_date': today.isoformat(),
            'end_date': end_date.isoformat(),
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Erro ao buscar agendamentos futuros: {str(e)}',
        )


# ---------------------------------------------------------------------------
# Disponibilidade e criação (painel da empresa)
# ---------------------------------------------------------------------------


@router.get('/agendame/appointments/available-times')
async def get_available_times(
    service_id: int,
    # O parâmetro da URL continua sendo `date` (alias); o nome interno evita
    # sombrear o tipo `date` do Python.
    target_date: date = Query(
        ..., alias='date', description='Data para verificar disponibilidade'
    ),
    current_user: SystemUser = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Retorna horários disponíveis para um serviço em uma data específica.
    """
    try:
        appointments_domain = Appointments(target_company_id=current_user.id)

        return await appointments_domain.get_available_times(
            service_id=service_id, target_date=target_date
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Erro ao buscar horários disponíveis: {str(e)}',
        )


@router.post(
    '/agendame/appointments/create', response_model=AppointmentCreatedResponse
)
async def create_appointment_internal(
    appointment_data: CreateAppointmentInternal,
    current_user: SystemUser = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Cria um novo agendamento internamente (pelo painel da empresa).
    """
    try:
        appointments_domain = Appointments(target_company_id=current_user.id)

        result = await appointments_domain.create_appointment(
            service_id=appointment_data.service_id,
            appointment_date=appointment_data.appointment_date,
            appointment_time=appointment_data.appointment_time,
            client_name=appointment_data.client_name,
            client_phone=appointment_data.client_phone,
            notes=appointment_data.notes,
        )

        confirmation = result['confirmation']

        return {
            'id': result['appointment_id'],
            'client_name': appointment_data.client_name,
            'client_phone': appointment_data.client_phone,
            'service_name': confirmation['service']['name'],
            'appointment_date': appointment_data.appointment_date,
            'appointment_time': appointment_data.appointment_time,
            'price': confirmation['service']['price'],
            'status': 'scheduled',
            'confirmation_code': confirmation['appointment'][
                'confirmation_code'
            ],
            'message': confirmation['message'],
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Erro ao criar agendamento: {str(e)}',
        )


# ---------------------------------------------------------------------------
# Rotas públicas (chat da empresa) - não exigem autenticação
# ---------------------------------------------------------------------------


@router.post('/agendame/appointments/public/create')
async def create_public_appointment(
    service_id: int,
    appointment_date: date,
    appointment_time: str,
    client_name: str,
    client_phone: str,
    company_slug: str = Query(..., description='Slug da empresa'),
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Cria um agendamento público (pelo chat da empresa).
    A empresa é identificada pelo slug.
    """
    try:
        appointments_domain = Appointments(
            target_company_business_slug=company_slug
        )

        return await appointments_domain.create_appointment(
            service_id=service_id,
            appointment_date=appointment_date,
            appointment_time=appointment_time,
            client_name=client_name,
            client_phone=client_phone,
            identifier=company_slug,
            search_type='slug',
            notes=notes,
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Erro ao criar agendamento: {str(e)}',
        )


@router.get('/agendame/appointments/public/available-times')
async def get_public_available_times(
    service_id: int,
    target_date: date = Query(
        ..., alias='date', description='Data para verificar disponibilidade'
    ),
    company_slug: str = Query(..., description='Slug da empresa'),
) -> Dict[str, Any]:
    """
    Retorna horários disponíveis para agendamento público.
    A empresa é identificada pelo slug.
    """
    try:
        appointments_domain = Appointments(
            target_company_business_slug=company_slug
        )

        return await appointments_domain.get_available_times(
            service_id=service_id,
            target_date=target_date,
            identifier=company_slug,
            search_type='slug',
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Erro ao buscar horários disponíveis: {str(e)}',
        )


# ---------------------------------------------------------------------------
# Rotas por ID (sempre por último, por serem dinâmicas)
# ---------------------------------------------------------------------------


@router.put('/agendame/appointments/{appointment_id}/status')
async def update_appointment_status(
    appointment_id: int,
    # Na URL o parâmetro continua sendo `status` (alias). O nome interno evita
    # sombrear o módulo `status` do FastAPI usado nos erros abaixo.
    status_value: str = Query(
        ..., alias='status', description='Novo status do agendamento'
    ),
    current_user: SystemUser = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Atualiza o status de um agendamento.
    Status válidos: scheduled, confirmed, completed, cancelled, no_show
    """
    try:
        if status_value not in VALID_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Status inválido. Use: {', '.join(VALID_STATUSES)}",
            )

        appointments_domain = Appointments(target_company_id=current_user.id)

        # Retorna 404 se o agendamento não existir ou não for da empresa
        await appointments_domain.update_one_appointments(
            target_appointment=appointment_id,
            schema=UpdateAppointmentSchema(status=status_value),
        )

        return {
            'success': True,
            'message': f"Status do agendamento atualizado para '{status_value}'",
            'appointment_id': appointment_id,
            'status': status_value,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Erro ao atualizar status: {str(e)}',
        )


@router.put('/agendame/appointments/{appointment_id}')
async def update_appointment(
    appointment_id: int,
    update_data: UpdateAppointmentSchema,
    current_user: SystemUser = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Atualiza um agendamento existente.
    """
    try:
        appointments_domain = Appointments(target_company_id=current_user.id)

        return await appointments_domain.update_one_appointments(
            target_appointment=appointment_id, schema=update_data
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Erro ao atualizar agendamento: {str(e)}',
        )


@router.get('/agendame/appointments/{appointment_id}')
async def get_appointment_details(
    appointment_id: int,
    current_user: SystemUser = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Busca detalhes de um agendamento específico.
    """
    try:
        appointments_domain = Appointments(target_company_id=current_user.id)

        appointments_list = (
            await appointments_domain.get_company_appointments()
        )
        appointment = next(
            (apt for apt in appointments_list if apt['id'] == appointment_id),
            None,
        )

        if not appointment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail='Agendamento não encontrado',
            )

        return appointment

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Erro ao buscar detalhes do agendamento: {str(e)}',
        )


@router.delete('/agendame/appointments/{appointment_id}')
async def delete_appointment(
    appointment_id: int,
    current_user: SystemUser = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Remove um agendamento da empresa do usuário logado.
    """
    try:
        appointments_domain = Appointments(target_company_id=current_user.id)

        return await appointments_domain.delete_one_appointment(
            target_appointment=appointment_id
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Erro ao remover agendamento: {str(e)}',
        )