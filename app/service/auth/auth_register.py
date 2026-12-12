import logging
import math
from datetime import datetime, timedelta, timezone
from typing import Any, Dict

from fastapi import HTTPException, status

from app.models.trial import TrialAccount
from app.models.user import User
from app.service.jwt.auth import get_hashed_password

logger = logging.getLogger(__name__)


TRIAL_DAYS = 7

# Campos obrigatórios para o trial
_REQUIRED_FIELDS = (
    'username',
    'email',
    'password',
    'business_name',
    'business_type',
    'phone',
)


# ============================================================
# Helpers
# ============================================================

def _now_utc() -> datetime:
    """Retorna datetime atual aware em UTC."""
    return datetime.now(timezone.utc)


def _as_aware_utc(value: datetime | None) -> datetime | None:
    """
    Normaliza um datetime vindo do banco para aware UTC.

    Tortoise pode retornar naive (SQLite) ou aware (Postgres).
    - naive  → assume que já está em UTC
    - aware  → converte preservando o instante
    """
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


# ============================================================
# Signup de conta paga (User)
# ============================================================

async def create_account(target: Dict[str, Any] | None) -> Dict[str, Any]:
    """create_account: responsável por criar conta de um usuário."""
    try:
        if not target or not isinstance(target, dict):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail='Dados obrigatórios ausentes.',
            )

        if await User.filter(email=target.get('email')).exists():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail='Esse e-mail já está cadastrado.',
            )

        await User.create(
            username=target.get('username'),
            email=target.get('email'),
            password=get_hashed_password(str(target.get('password'))),
            business_name=target.get('business_name'),
            business_type=target.get('business_type'),
            phone=target.get('phone'),
            whatsapp=target.get('whatsapp'),
            business_slug=target.get('business_slug'),
        )

        return {
            'username': target.get('username'),
            'email': target.get('email'),
            'status': True,
            'is_trial': False,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error('Erro ao criar conta: %s', e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Error: {e}',
        )


# ============================================================
# Signup de trial (7 dias)
# ============================================================

class SignupFreeTrial:
    """
    Classe responsável por criar conta de sete dias grátis
    e gerenciar o ciclo de vida do trial.
    """

    def __init__(self, data: Dict[str, Any] | None) -> None:
        self.data = data

    # --------------------------------------------------------
    # Cálculo de dias restantes
    # --------------------------------------------------------

    async def count_days_remaining(self, account_target_id: int) -> int:
        """
        Retorna quantos dias inteiros (arredondados para cima)
        faltam para o trial expirar. Retorna 0 se expirado,
        inexistente ou sem subscription_end.
        """
        account = await TrialAccount.filter(id=account_target_id).first()

        if not account or not account.subscription_end:
            return 0

        now = _now_utc()
        end = _as_aware_utc(account.subscription_end)

        # 'end' só pode ser None se subscription_end for None — já tratado acima
        if end is None or now >= end:
            return 0

        return math.ceil((end - now).total_seconds() / 86400)

    # --------------------------------------------------------
    # Expiração / arquivamento
    # --------------------------------------------------------

    async def remove_account_after_trial(self, target_by_email: str) -> bool:
        """
        Arquiva a conta trial se já passou do subscription_end.

        Estratégia: soft delete (subscription_active=False + archived_at)
        para não deixar órfãos em Client/Service/Appointment/BusinessSettings.

        Retorna True se arquivou, False caso contrário.
        """
        try:
            account = await TrialAccount.filter(email=target_by_email).first()

            if not account or not account.subscription_end:
                return False

            now = _now_utc()
            end = _as_aware_utc(account.subscription_end)

            if end is None or now < end:
                return False

            account.subscription_active = False
            account.archived_at = now
            await account.save(update_fields=['subscription_active', 'archived_at'])

            logger.info(
                'Trial expirado e arquivado: id=%s email=%s',
                account.id,
                target_by_email,
            )
            return True

        except Exception as e:
            logger.error('Erro ao arquivar trial: %s', e)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f'Error: {e}',
            )

    # --------------------------------------------------------
    # Criação
    # --------------------------------------------------------

    async def create(self) -> Dict[str, Any]:
        """Cria conta de 7 dias grátis."""
        try:
            # 1. Validação do payload ANTES de bater no banco
            if not isinstance(self.data, dict) or not self.data:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail='Dados obrigatórios ausentes.',
                )

            missing = [f for f in _REQUIRED_FIELDS if not self.data.get(f)]
            if missing:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f'Campos obrigatórios ausentes: {", ".join(missing)}.',
                )

            email = self.data['email']

            # 2. Duplicidade
            if await TrialAccount.filter(email=email).exists():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail='Esse e-mail já está cadastrado.',
                )

            slug = self.data.get('business_slug')
            if slug and await TrialAccount.filter(business_slug=slug).exists():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail='Esse business_slug já está em uso.',
                )

            # 3. Datas calculadas no servidor (nunca vêm do cliente)
            now_utc = _now_utc()
            subscription_start = now_utc
            subscription_end = now_utc + timedelta(days=TRIAL_DAYS)

            # 4. Criação
            account = await TrialAccount.create(
                username=self.data['username'],
                email=email,
                password=get_hashed_password(str(self.data['password'])),
                business_name=self.data['business_name'],
                business_type=self.data['business_type'],
                phone=self.data['phone'],
                whatsapp=self.data.get('whatsapp'),
                business_slug=slug,
                subscription_start=subscription_start,
                subscription_end=subscription_end,
            )

            # 5. days_remaining calculado do objeto em memória (sem re-query)
            days = math.ceil(
                (subscription_end - now_utc).total_seconds() / 86400
            )

            return {
                'username': account.username,
                'email': account.email,
                'days_remaining': days,
                'status': True,
                'is_trial': True,
            }

        except HTTPException:
            raise
        except Exception as e:
            logger.error('Erro ao criar trial: %s', e)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f'Error: {e}',
            )