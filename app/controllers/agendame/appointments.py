import logging
from copy import deepcopy
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Union

from fastapi import HTTPException, status
from tortoise.expressions import Q

from app.controllers.agendame.services import Services
from app.controllers.company.company_data import MyCompany
from app.models.trial import TrialAccount
from app.models.user import (Appointment, BusinessSettings, Client, Service,
                             User)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

# Dias da semana na mesma ordem de `date.weekday()` (0 = segunda-feira) e com
# as mesmas chaves usadas no JSON `business_hours` de User e TrialAccount.
WEEKDAYS = (
    'monday',
    'tuesday',
    'wednesday',
    'thursday',
    'friday',
    'saturday',
    'sunday',
)

# Horário padrão (igual ao default dos models). Usado como fallback.
DEFAULT_BUSINESS_HOURS: Dict[str, Dict[str, Optional[str]]] = {
    'monday': {'open': '09:00', 'close': '18:00'},
    'tuesday': {'open': '09:00', 'close': '18:00'},
    'wednesday': {'open': '09:00', 'close': '18:00'},
    'thursday': {'open': '09:00', 'close': '18:00'},
    'friday': {'open': '09:00', 'close': '18:00'},
    'saturday': {'open': '09:00', 'close': '17:00'},
    'sunday': {'open': None, 'close': None},
}

# Configurações padrão usadas quando a empresa não tem BusinessSettings.
DEFAULT_BUSINESS_SETTINGS = {
    'time_slot_duration': 60,
    'max_daily_appointments': 20,
    'min_booking_hours': 1,
    'max_booking_days': 30,
}

# Status que ocupam um horário na agenda.
ACTIVE_STATUSES = ['scheduled', 'confirmed']


def _bad_request(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def _not_found(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


class Appointments:
    """Camada de domínio para gerenciamento de agendamentos."""

    def __init__(
        self,
        target_company_id: Optional[int] = None,
        target_company_name: Optional[str] = None,
        target_company_business_slug: Optional[str] = None,
    ) -> None:
        self.target_company_id = target_company_id
        self.target_company_name = target_company_name
        self.target_company_business_slug = target_company_business_slug
        self.services_domain = Services(
            target_company_id=target_company_id,
            target_company_name=target_company_name,
            target_company_business_slug=target_company_business_slug,
        )
        self._company_type = None  # 'user' ou 'trial'

    # -----------------------------------------------------------------------
    # Helpers de "dono" (User x TrialAccount)
    #
    # User e TrialAccount têm tabelas (e IDs) separadas. Por isso toda consulta
    # deve filtrar pelo tipo correto (user_id OU trial_account_id), senão o ID 5
    # de um trial pode "enxergar" dados do User de ID 5.
    # -----------------------------------------------------------------------

    @staticmethod
    def _owner_q(company_id: int, is_trial: Optional[bool] = None) -> Q:
        """
        Filtro de dono para consultas.

        - is_trial=True  -> trial_account_id = company_id
        - is_trial=False -> user_id = company_id
        - is_trial=None  -> comportamento legado (user_id OU trial_account_id),
          mantido apenas para chamadas antigas que não informam o tipo.
        """
        if is_trial is None:
            return Q(user_id=company_id) | Q(trial_account_id=company_id)
        if is_trial:
            return Q(trial_account_id=company_id)
        return Q(user_id=company_id)

    @staticmethod
    def _owner_data(company_id: int, is_trial: bool) -> Dict[str, Optional[int]]:
        """Campos de dono para criação de registros (um sempre fica None)."""
        return {
            'user_id': None if is_trial else company_id,
            'trial_account_id': company_id if is_trial else None,
        }

    @staticmethod
    async def _get_owner_record(
        company_id: int, is_trial: bool
    ) -> Optional[Union[User, TrialAccount]]:
        """Retorna o registro do dono (TrialAccount ou User), se existir."""
        model = TrialAccount if is_trial else User
        return await model.get_or_none(id=company_id)

    # -----------------------------------------------------------------------
    # Resolução da empresa
    # -----------------------------------------------------------------------

    async def _get_company_by_identifier(
        self, identifier: str, search_type: str = 'auto'
    ) -> tuple[MyCompany, bool]:
        """
        Busca a empresa por slug, username ou nome e retorna (company, is_trial).

        A busca começa em User e só depois em TrialAccount. Em cada tabela,
        os campos são testados na ordem: business_slug, username, business_name
        (ou apenas o campo pedido em `search_type`).
        """
        search_fields = {
            'slug': ['business_slug'],
            'username': ['username'],
            'name': ['business_name'],
        }.get(search_type, ['business_slug', 'username', 'business_name'])

        for model, is_trial in ((User, False), (TrialAccount, True)):
            for field_name in search_fields:
                owner = await model.filter(**{field_name: identifier}).first()
                if owner:
                    company = await MyCompany.create(company_id=owner.id)
                    self._company_type = 'trial' if is_trial else 'user'
                    return company, is_trial

        raise _not_found(f'Empresa não encontrada: {identifier}')

    async def _get_company(self) -> tuple[MyCompany, bool]:
        """
        Carrega a empresa alvo (`target_company_id`) e informa se é trial.

        Procura primeiro em User e depois em TrialAccount.
        """
        if self.target_company_id:
            if await User.filter(id=self.target_company_id).exists():
                self._company_type = 'user'
                is_trial = False
            elif await TrialAccount.filter(id=self.target_company_id).exists():
                self._company_type = 'trial'
                is_trial = True
            else:
                raise _not_found('Empresa não encontrada')

            company = await MyCompany.create(company_id=self.target_company_id)
            return company, is_trial

        # Nenhum identificador informado
        raise _not_found('Empresa não encontrada')

    # -----------------------------------------------------------------------
    # Horários de funcionamento e configurações
    # -----------------------------------------------------------------------

    async def _get_business_hours(
        self, company_id: int, is_trial: bool
    ) -> Dict:
        """Obtém os horários de funcionamento (ou o padrão, se não houver)."""
        owner = await self._get_owner_record(company_id, is_trial)
        if owner and owner.business_hours:
            return owner.business_hours
        return deepcopy(DEFAULT_BUSINESS_HOURS)

    async def _get_business_settings(
        self, company_id: int, is_trial: Optional[bool] = None
    ) -> Dict:
        """
        Obtém as configurações de agenda da empresa.

        Valores vazios/zerados caem no padrão de DEFAULT_BUSINESS_SETTINGS.
        """
        settings = await BusinessSettings.filter(
            self._owner_q(company_id, is_trial)
        ).first()

        if not settings:
            return dict(DEFAULT_BUSINESS_SETTINGS)

        return {
            key: getattr(settings, key) or default
            for key, default in DEFAULT_BUSINESS_SETTINGS.items()
        }

    @staticmethod
    def _validate_business_hours(
        business_hours: Dict[str, Any],
    ) -> Dict[str, Dict[str, Optional[str]]]:
        """
        Valida e normaliza os horários enviados pelo dono do negócio.

        Regras:
        - as chaves devem ser dias válidos (monday ... sunday);
        - dia fechado: {'open': None, 'close': None};
        - dia aberto: 'open' e 'close' em HH:MM, com abertura < fechamento.

        Horários como '9:00' são normalizados para '09:00'.
        """
        if not isinstance(business_hours, dict) or not business_hours:
            raise _bad_request('Informe ao menos um dia da semana')

        validated: Dict[str, Dict[str, Optional[str]]] = {}

        for day, hours in business_hours.items():
            if day not in WEEKDAYS:
                raise _bad_request(f'Dia da semana inválido: {day}')
            if not isinstance(hours, dict):
                raise _bad_request(
                    f"Formato inválido para '{day}'. Use "
                    "{'open': 'HH:MM', 'close': 'HH:MM'}"
                )

            open_time = hours.get('open')
            close_time = hours.get('close')

            # Dia fechado
            if not open_time and not close_time:
                validated[day] = {'open': None, 'close': None}
                continue

            if not open_time or not close_time:
                raise _bad_request(
                    f"Em '{day}', informe abertura e fechamento "
                    '(ou deixe os dois vazios para fechar o dia)'
                )

            try:
                open_dt = datetime.strptime(open_time, '%H:%M')
                close_dt = datetime.strptime(close_time, '%H:%M')
            except (ValueError, TypeError):
                raise _bad_request(
                    f"Horário inválido em '{day}'. Use o formato HH:MM"
                )

            if open_dt >= close_dt:
                raise _bad_request(
                    f"Em '{day}', a abertura deve ser antes do fechamento"
                )

            validated[day] = {
                'open': open_dt.strftime('%H:%M'),
                'close': close_dt.strftime('%H:%M'),
            }

        return validated

    async def update_business_hours(
        self, business_hours: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Atualiza os horários de funcionamento do negócio do dono logado.

        A atualização é parcial: só os dias enviados são alterados, os demais
        mantêm o horário atual. A empresa é a do `target_company_id`, que deve
        vir do usuário autenticado (nunca de um parâmetro da requisição).

        Exemplo de entrada:
            {
                'monday': {'open': '08:00', 'close': '19:00'},
                'sunday': {'open': None, 'close': None},  # fechado
            }

        Agendamentos já criados não são alterados por esta mudança.
        """
        company, is_trial = await self._get_company()
        company_id = company.company_id()

        owner = await self._get_owner_record(company_id, is_trial)
        if not owner:
            raise _not_found('Empresa não encontrada')

        new_hours = self._validate_business_hours(business_hours)

        owner.business_hours = {
            **deepcopy(DEFAULT_BUSINESS_HOURS),
            **(owner.business_hours or {}),
            **new_hours,
        }
        await owner.save(update_fields=['business_hours', 'updated_at'])

        return {
            'success': True,
            'message': 'Horários de funcionamento atualizados com sucesso',
            'business_hours': owner.business_hours,
        }

    # -----------------------------------------------------------------------
    # Disponibilidade de horários
    # -----------------------------------------------------------------------

    def _generate_time_slots(
        self,
        open_time: str,
        close_time: str,
        slot_duration: int,
        target_date: Optional[date] = None,
        min_booking_hours: int = 1,
    ) -> List[str]:
        """
        Gera os slots de horário entre abertura e fechamento.

        Se a data for hoje, descarta slots anteriores a "agora + antecedência
        mínima" (`min_booking_hours`).
        """
        if not open_time or not close_time or slot_duration <= 0:
            return []

        try:
            current_slot = datetime.strptime(open_time, '%H:%M')
            end = datetime.strptime(close_time, '%H:%M')
        except ValueError:
            return []

        step = timedelta(minutes=slot_duration)

        # Comparação com datetime completo evita erro quando "agora + horas"
        # passa da meia-noite.
        min_datetime = None
        if target_date == date.today():
            min_datetime = datetime.now() + timedelta(hours=min_booking_hours)

        slots = []
        while current_slot + step <= end:
            if (
                min_datetime is None
                or datetime.combine(target_date, current_slot.time())
                >= min_datetime
            ):
                slots.append(current_slot.strftime('%H:%M'))
            current_slot += step

        return slots

    def _filter_available_slots(
        self,
        all_slots: List[str],
        booked_slots: List[str],
        service_duration: int,
        max_daily: int,
    ) -> List[str]:
        """
        Remove dos slots os horários já ocupados.

        Retorna lista vazia se o limite diário de agendamentos foi atingido.
        (`service_duration` é mantido na assinatura por compatibilidade, mas
        ainda não é usado no cálculo.)
        """
        if len(booked_slots) >= max_daily:
            return []

        booked = set(booked_slots)
        return [slot for slot in all_slots if slot not in booked]

    async def _get_booked_times(
        self,
        company_id: int,
        target_date: date,
        service_id: int,
        is_trial: Optional[bool] = None,
    ) -> List[str]:
        """Obtém os horários já ocupados para o serviço na data informada."""
        appointments = await Appointment.filter(
            self._owner_q(company_id, is_trial),
            appointment_date=target_date,
            service_id=service_id,
            status__in=ACTIVE_STATUSES,
        ).values('appointment_time')

        return [appt['appointment_time'] for appt in appointments]

    async def get_available_times(
        self,
        service_id: int,
        target_date: date,
        identifier: Optional[str] = None,
        search_type: str = 'auto',
    ) -> Dict[str, Any]:
        """
        Retorna os horários disponíveis de um serviço em uma data específica.
        """
        if identifier:
            company, is_trial = await self._get_company_by_identifier(
                identifier, search_type
            )
        else:
            company, is_trial = await self._get_company()

        company_id = company.company_id()

        service = await Service.filter(
            self._owner_q(company_id, is_trial),
            id=service_id,
            is_active=True,
        ).first()

        if not service:
            raise _not_found('Serviço não encontrado')

        # NÃO PERMITIR AGENDAMENTO EM DATAS PASSADAS, MESMO QUE O HORÁRIO ESTEJA ABERTO.
        if target_date < date.today():
             return {
                'date': target_date.isoformat(),
                'service': service.name,
                'available_times': [],
                'message': 'Não é possível agendar em datas passadas',
            }

        

        settings = await self._get_business_settings(company_id, is_trial)
        business_hours = await self._get_business_hours(company_id, is_trial)

        # Nome do dia em inglês, igual às chaves do JSON de horários
        day_name = WEEKDAYS[target_date.weekday()]
        day_hours = business_hours.get(day_name) or {}

        if not day_hours.get('open'):
        
            return {
                    'date': target_date.isoformat(),
                    'service': service.name,
                    'available_times': [],
                    'message': 'Empresa não funciona neste dia',
                }

        min_booking_hours = settings.get('min_booking_hours', 1)

        all_time_slots = self._generate_time_slots(
            day_hours['open'],
            day_hours.get('close'),
            settings['time_slot_duration'],
            target_date,
            min_booking_hours,
        )

        booked_times = await self._get_booked_times(
            company_id, target_date, service_id, is_trial
        )

        available_times = self._filter_available_slots(
            all_time_slots,
            booked_times,
            service.duration_minutes,
            settings['max_daily_appointments'],
        )

        return {
            'date': target_date.isoformat(),
            'service': {
                'id': service.id,
                'name': service.name,
                'duration_minutes': service.duration_minutes,
                'price': str(service.price),
            },
            'available_times': available_times,
            'business_hours': day_hours,
            'total_available': len(available_times),
            'is_today': target_date == date.today(),
            'min_booking_hours': min_booking_hours,
        }

    # -----------------------------------------------------------------------
    # Criação de agendamentos e clientes
    # -----------------------------------------------------------------------

    async def create_appointment(
        self,
        service_id: int,
        appointment_date: date,
        appointment_time: str,
        client_name: str,
        client_phone: str,
        identifier: Optional[str] = None,
        search_type: str = 'auto',
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Cria um novo agendamento (e o cliente, se ainda não existir).
        """
        logger.debug(
            'create_appointment: service_id=%s date=%s time=%s identifier=%s '
            'search_type=%s',
            service_id,
            appointment_date,
            appointment_time,
            identifier,
            search_type,
        )

        if identifier:
            company, is_trial = await self._get_company_by_identifier(
                identifier, search_type
            )
        else:
            company, is_trial = await self._get_company()

        company_id = company.company_id()
        logger.debug('Empresa ID: %s, is_trial: %s', company_id, is_trial)

        service = await Service.filter(
            self._owner_q(company_id, is_trial),
            id=service_id,
            is_active=True,
        ).first()

        if not service:
            logger.debug('Serviço não encontrado - ID: %s', service_id)
            raise _not_found('Serviço não encontrado ou indisponível')

        client = await self._get_or_create_client(
            company_id, is_trial, client_name, client_phone
        )

        appointment_data = {
            **self._owner_data(company_id, is_trial),
            'service_id': service_id,
            'appointment_date': appointment_date,
            'appointment_time': appointment_time,
            'client_name': client_name,
            'client_phone': client_phone,
            'price': service.price,
            'status': 'scheduled',
            'notes': notes,
            'whatsapp_sent': False,
            'client_id': client.id if client else None,
        }

        try:
            appointment = await Appointment.create(**appointment_data)
            logger.debug('Agendamento criado - ID: %s', appointment.id)
        except Exception as e:
            logger.exception('Erro ao criar agendamento')
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f'Erro ao criar agendamento: {str(e)}',
            )

        if appointment_date < date.today():
            raise _bad_request('Não é permitido criar agendamento em data passada')

        if client:
            client.total_appointments += 1
            await client.save()

        company_info = await self._get_owner_record(company_id, is_trial)

        return {
            'success': True,
            'appointment_id': appointment.id,
            'confirmation': {
                'company': {
                    'name': company_info.business_name
                    if company_info
                    else 'Salão',
                    'phone': company_info.phone if company_info else '',
                    'whatsapp': company_info.whatsapp if company_info else '',
                },
                'client': {'name': client_name, 'phone': client_phone},
                'service': {
                    'name': service.name,
                    'duration': service.duration_minutes,
                    'price': str(service.price),
                },
                'appointment': {
                    'date': appointment_date.isoformat(),
                    'time': appointment_time,
                    'confirmation_code': f'AGD{appointment.id:06d}',
                },
                'message': f"✅ Agendamento confirmado! Seu horário para {service.name} está marcado para {appointment_date.strftime('%d/%m/%Y')} às {appointment_time}.",
            },
        }

    async def _get_or_create_client(
        self, company_id: int, is_trial: bool, name: str, phone: str
    ) -> Optional[Client]:
        """
        Busca o cliente pelo telefone na empresa ou cria um novo.

        Se o cliente já existe e o nome mudou, o nome é atualizado.
        Retorna None se a criação falhar (o agendamento segue sem cliente).
        """
        client = await Client.filter(
            self._owner_q(company_id, is_trial), phone=phone
        ).first()

        if client:
            if client.full_name != name:
                client.full_name = name
                await client.save()
            return client

        try:
            client = await Client.create(
                full_name=name.strip(),
                phone=phone.strip(),
                total_appointments=0,
                is_active=True,
                **self._owner_data(company_id, is_trial),
            )
            logger.debug('Cliente criado - ID: %s', client.id)
            return client
        except Exception:
            logger.exception('Erro ao criar cliente')
            return None

    # -----------------------------------------------------------------------
    # Consulta e atualização de agendamentos
    # -----------------------------------------------------------------------

    async def get_company_appointments(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        status: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Lista os agendamentos da empresa (uso interno), com filtros opcionais
        de período e status, ordenados por data e hora.
        """
        company, is_trial = await self._get_company()
        company_id = company.company_id()

        query = Appointment.filter(self._owner_q(company_id, is_trial))

        if start_date:
            query = query.filter(appointment_date__gte=start_date)
        if end_date:
            query = query.filter(appointment_date__lte=end_date)
        if status:
            query = query.filter(status=status)

        appointments = (
            await query.order_by('appointment_date', 'appointment_time')
            .select_related('service', 'client')
            .all()
        )

        return [
            {
                'id': apt.id,
                'date': apt.appointment_date.isoformat(),
                'time': apt.appointment_time,
                'client': {
                    'name': apt.client_name,
                    'phone': apt.client_phone,
                    'client_id': apt.client_id,
                },
                'service': {
                    'id': apt.service_id,
                    'name': apt.service.name
                    if apt.service
                    else 'Serviço não encontrado',
                    'price': str(apt.price),
                },
                'status': apt.status,
                'notes': apt.notes,
                'created_at': apt.created_at.isoformat()
                if apt.created_at
                else None,
            }
            for apt in appointments
        ]

    async def _relink_client_by_phone(
        self,
        company_id: int,
        is_trial: bool,
        appointment_id: int,
        client_id: int,
        schema,
        fallback_name: str,
    ) -> None:
        """
        Reassocia o agendamento ao cliente do novo telefone.

        Se o telefone mudou, usa o cliente já existente com esse telefone
        (atualizando o nome, se informado) ou cria um novo cliente.
        """
        client = await Client.filter(id=client_id).first()
        if not client or client.phone == schema.client_phone:
            return

        new_client = await Client.filter(
            self._owner_q(company_id, is_trial), phone=schema.client_phone
        ).first()

        if new_client:
            if schema.client_name:
                new_client.full_name = schema.client_name
                await new_client.save()
        else:
            new_client = await Client.create(
                full_name=schema.client_name or fallback_name,
                phone=schema.client_phone,
                total_appointments=1,
                is_active=True,
                **self._owner_data(company_id, is_trial),
            )

        await Appointment.filter(id=appointment_id).update(
            client_id=new_client.id
        )

    async def update_one_appointments(self, target_appointment: int, schema):
        """Atualiza as informações de um agendamento já cadastrado."""
        company, is_trial = await self._get_company()
        company_id = company.company_id()
        owner_q = self._owner_q(company_id, is_trial)

        search_appointment = await Appointment.filter(
            owner_q, id=target_appointment
        ).first()

        if not search_appointment:
            raise _not_found('Agendamento não encontrado')

        try:
            # Campos simples: só entram na atualização se foram enviados
            update_data = {}
            for field_name in (
                'client_name',
                'client_phone',
                'appointment_date',
                'appointment_time',
                'status',
                'notes',
            ):
                value = getattr(schema, field_name)
                if value is not None:
                    update_data[field_name] = value

            # Troca de serviço: valida o serviço e atualiza o preço
            if schema.service_id is not None:
                service = await Service.filter(
                    owner_q, id=schema.service_id, is_active=True
                ).first()
                if not service:
                    raise _bad_request('Serviço não encontrado ou indisponível')
                update_data['service_id'] = schema.service_id
                update_data['price'] = service.price

            # Preço informado manualmente tem prioridade sobre o do serviço
            if schema.price is not None:
                try:
                    update_data['price'] = Decimal(str(schema.price))
                except (InvalidOperation, ValueError):
                    raise _bad_request('Formato inválido para preço')

            # Se data/hora mudou, garante que o horário não está ocupado
            if schema.appointment_date or schema.appointment_time:
                existing = await (
                    Appointment.filter(
                        owner_q,
                        appointment_date=schema.appointment_date
                        or search_appointment.appointment_date,
                        appointment_time=schema.appointment_time
                        or search_appointment.appointment_time,
                        service_id=schema.service_id
                        or search_appointment.service_id,
                        status__in=ACTIVE_STATUSES,
                    )
                    .exclude(id=target_appointment)
                    .first()
                )

                if existing:
                    raise _bad_request(
                        'Horário já ocupado por outro agendamento'
                    )

            # `updated_at` precisa ser preenchido à mão: o auto_now do Tortoise
            # não é aplicado em update() feito direto pelo queryset.
            update_data['updated_at'] = datetime.utcnow()
            await Appointment.filter(id=target_appointment).update(
                **update_data
            )

            updated_appointment = (
                await Appointment.filter(id=target_appointment)
                .select_related('service', 'client')
                .first()
            )

            # Telefone alterado: reassocia o agendamento ao cliente correto
            if (
                schema.client_phone is not None
                and updated_appointment.client_id
            ):
                await self._relink_client_by_phone(
                    company_id,
                    is_trial,
                    target_appointment,
                    updated_appointment.client_id,
                    schema,
                    search_appointment.client_name,
                )

            return {
                'success': True,
                'message': 'Agendamento atualizado com sucesso',
                'appointment': {
                    'id': updated_appointment.id,
                    'client_name': updated_appointment.client_name,
                    'client_phone': updated_appointment.client_phone,
                    'service_id': updated_appointment.service_id,
                    'service_name': updated_appointment.service.name
                    if updated_appointment.service
                    else None,
                    'appointment_date': updated_appointment.appointment_date.isoformat(),
                    'appointment_time': updated_appointment.appointment_time,
                    'price': str(updated_appointment.price),
                    'status': updated_appointment.status,
                    'notes': updated_appointment.notes,
                },
            }

        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f'Erro ao atualizar agendamento: {str(e)}',
            )



    async def delete_one_appointment(
        self, target_appointment: int
    ) -> Dict[str, Any]:
        """
        Remove um agendamento da empresa alvo.

        Retorna 404 se o agendamento não existir ou pertencer a outra empresa.
        """
        company, is_trial = await self._get_company()

        appointment = await Appointment.filter(
            self._owner_q(company.company_id(), is_trial),
            id=target_appointment,
        ).first()

        if not appointment:
            raise _not_found('Agendamento não encontrado')

        await appointment.delete()

        return {
            'success': True,
            'message': 'Agendamento removido com sucesso',
            'appointment_id': target_appointment,
        }