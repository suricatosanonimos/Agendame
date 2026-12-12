# app/service/jwt/depends.py
import logging
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel, EmailStr

from app.models.trial import TrialAccount
from app.models.user import User
from app.service.jwt.jwt_decode_token import DecodeToken

# Criamos um schema que pode aceitar token de header OU cookie
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl='auth/login',
    scheme_name='JWT',
    auto_error=False,  # IMPORTANTE: Não lançar erro automaticamente
)

logger = logging.getLogger(__name__)


class SystemUser(BaseModel):
    id: int
    username: str
    email: EmailStr
    photo: Optional[str] = None
    status: bool = True
    phone: str
    name: str
    slug: str
    is_trial: bool

    model_config = {'from_attributes': True}

# app/service/jwt/depends.py

async def get_current_user(
    request: Request, token: Optional[str] = Depends(oauth2_scheme)
) -> SystemUser:
    """
    Obtém o usuário atual verificando token em:
    1. Header Authorization (Bearer)
    2. Cookie access_token

    Aceita tanto usuários regulares quanto trial.

    Sempre lança HTTPException(401) se a autenticação falhar,
    nunca retorna None.
    """

    # Se não tem token no header, tenta do cookie
    if not token:
        token = request.cookies.get('access_token')

    if not token:
        logger.debug('get_current_user: Nenhum token encontrado')
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail='Token não fornecido',
            headers={'WWW-Authenticate': 'Bearer'},
        )

    try:
        # Decodifica o token
        token_data = DecodeToken(token)

        # O subject do token deve ser o user_id
        user_id = token_data.user_id
        is_trial = token_data.is_trial
        user_model = TrialAccount if is_trial else User
        user = await user_model.get_or_none(id=user_id)

        # Faz fallback para tokens antigos ou claims inconsistentes.
        if not user:
            fallback_model = User if is_trial else TrialAccount
            user = await fallback_model.get_or_none(id=user_id)
            is_trial = fallback_model is TrialAccount

        if not user:
            logger.info('get_current_user: Usuário não encontrado em nenhuma tabela')
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail='Usuário não encontrado',
            )

        # Para trial, alguns campos podem ser diferentes
        if is_trial:
            phone = getattr(user, 'phone', '') or ''
            business_name = getattr(user, 'business_name', user.username)
            business_slug = getattr(user, 'business_slug', user.username)
            name = getattr(user, 'name', user.username)
            username = getattr(user, 'username', user.email.split('@')[0])
        else:
            phone = user.phone or ''
            business_name = user.business_name or user.username
            business_slug = user.business_slug or user.username
            name = business_name
            username = user.username

        return SystemUser(
            id=user.id,
            username=username,
            email=user.email,
            phone=phone,
            name=name,
            slug=business_slug,
            is_trial=is_trial,
        )

    except HTTPException:
        # Re-lança o HTTPException do DecodeToken sem mascarar.
        # Assim o cliente recebe 401 em vez de 500.
        raise
    except Exception as e:
        logger.critical(f'get_current_user: Exception: {str(e)}')
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail='Token inválido ou expirado',
        )