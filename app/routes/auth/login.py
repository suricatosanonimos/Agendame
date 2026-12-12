import logging
import os
from typing import Optional
from urllib.parse import quote

from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.security import OAuth2PasswordRequestForm

from app.core.config import templates
from app.models.trial import TrialAccount
from app.schemas.auth.schemas_login import LoginResponse
from app.service.auth.auth_login import (
    checking_account,
    checking_account_trial,
)
from app.service.auth.auth_register import SignupFreeTrial
from app.service.jwt.depends import SystemUser, get_current_user
from app.controllers.company.company_data import MyCompany
from app.utils.i_requests import company_exist
from app.models.user import User

logger = logging.getLogger(__name__)


router = APIRouter(tags=['Autenticação'])
router_login = APIRouter(tags=['Autenticação'], prefix='/auth')


# ======================================================
# Helpers
# ======================================================

def _is_production() -> bool:
    return os.getenv('ENVIRONMENT', 'development') == 'production'


def _cookie_kwargs() -> dict:
    """Parâmetros comuns de cookie consistentes entre set e delete."""
    prod = _is_production()
    return {
        'httponly': True,
        'secure': prod,
        'samesite': 'none' if prod else 'lax',
        'path': '/',
    }


# ======================================================
# INFO DO USUÁRIO LOGADO
# ======================================================
@router_login.get('/me')
async def get_current_user_info(
    current_user: SystemUser = Depends(get_current_user),
):
    """Retorna as informações do usuário atual, incluindo status de trial."""
    
    # 1. O current_user (SystemUser) tem o ID. 
    # Buscamos o objeto real (User ou TrialAccount) no banco de dados.
    # O company_exist já faz essa busca inteligente.
    real_company = await company_exist(companyID=current_user.id)
    
    if not real_company:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuário não encontrado no banco de dados."
        )

    # 2. Instancia o MyCompany com o objeto REAL do banco
    current_account = MyCompany(real_company)

    # 3. Calcula os dias restantes em tempo real se for conta trial
    days_remaining = None
    if current_account.company_trial():
        trial_service = SignupFreeTrial(data=None)
        days_remaining = await trial_service.count_days_remaining(
            account_target_id=current_account.company_id()
        )

    # 4. Retorna os dados unificados usando o MyCompany
    return {
        'id': current_account.company_id(),
        'username': current_user.username, # username pode vir do JWT
        'email': current_account.company_email(),
        'business_name': current_account.company_name(),
        'slug': current_account.company_slug(),
        'is_trial': current_account.company_trial(),
        'days_remaining': days_remaining,
        'is_active': current_account.is_active(),
    }


# ======================================================
# PÁGINA HTML DE LOGIN
# ======================================================

@router.get('/login', response_class=HTMLResponse, name='login_page')
async def get_login_page(
    request: Request,
    error: Optional[str] = None,
    success: Optional[str] = None,
    next_url: Optional[str] = None,
):
    """Exibe a página HTML de login."""
    logger.debug(
        'login page: error=%s success=%s next=%s',
        error, success, next_url,
    )
    return templates.TemplateResponse(
        'login.html',
        {
            'request': request,
            'error': error,
            'success': success,
            'next_url': next_url or '/agendame/dashboard',
        },
    )


# ======================================================
# LOGIN (API JSON) — POST /auth/login
# ======================================================

@router_login.post(
    '/login',
    response_model=LoginResponse,
    status_code=status.HTTP_200_OK,
)
async def login_user(form_data: OAuth2PasswordRequestForm = Depends()):
    """Rota responsável por autenticar um usuário se o mesmo tiver uma conta."""
    try:
        # 1. Arquiva trial expirado (se houver)
        is_trial = SignupFreeTrial(data=None)
        archived_now = await is_trial.remove_account_after_trial(
            target_by_email=form_data.username,
        )
        if archived_now:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=(
                    'Sua conta de teste de 7 dias expirou. '
                    'Por favor, registre-se novamente.'
                ),
            )

        # 2. Bloqueia trial já arquivado (independente da data)
        account = await TrialAccount.filter(email=form_data.username).first()
        if account and (not account.subscription_active or account.archived_at):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail='Sua conta de teste foi encerrada. Registre-se novamente.',
            )

        # 3. Tenta autenticar como usuário regular
        verify_auth = await checking_account(
            request=None,
            target={
                'username': form_data.username,
                'email': form_data.username,
                'password': form_data.password,
            },
        )

        # 4. Fallback: trial
        if verify_auth is None:
            verify_auth = await checking_account_trial(
                request=None,
                target={
                    'username': form_data.username,
                    'email': form_data.username,
                    'password': form_data.password,
                },
            )

        # 5. Credenciais inválidas
        if verify_auth is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail='Credenciais inválidas. Verifique seu e-mail e senha.',
            )

        if not isinstance(verify_auth, dict):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail='Erro interno no servidor.',
            )

        # 6. Monta payload
        response_data = {
            'access_token': verify_auth.get('access_token'),
            'token_type': 'bearer',
            'refresh_token': verify_auth.get('refresh_token'),
            'user_id': verify_auth.get('user_id'),
            'username': verify_auth.get('username'),
            'email': verify_auth.get('email'),
            'business_name': verify_auth.get('business_name'),
            'slug': verify_auth.get('slug'),
            'is_trial': verify_auth.get('is_trial', False),
            'days_remaining': None,
        }

        if verify_auth.get('is_trial', False):
            response_data['days_remaining'] = verify_auth.get('days_remaining', 0)

        # 7. Cria resposta + cookies
        response = JSONResponse(content=response_data)
        cookie_kwargs = _cookie_kwargs()

        access_token = verify_auth.get('access_token')
        if access_token:
            response.set_cookie(
                key='access_token',
                value=access_token,
                max_age=60 * 60 * 24 * 7,
                **cookie_kwargs,
            )

        refresh_token = verify_auth.get('refresh_token')
        if refresh_token:
            response.set_cookie(
                key='refresh_token',
                value=refresh_token,
                max_age=60 * 60 * 24 * 30,
                **cookie_kwargs,
            )

        return response

    except HTTPException as e:
        # API: responde JSON com detail (não redireciona)
        logger.warning('Erro no login: %s', e.detail)
        return JSONResponse(
            status_code=e.status_code,
            content={'detail': e.detail},
        )

    except Exception as e:
        logger.exception('Erro inesperado no login: %s', e)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={'detail': 'Erro interno no servidor.'},
        )


# ======================================================
# LOGIN (HTML FORM) — POST /auth/login/web
# ======================================================

@router_login.post('/login/web')
async def login_user_web(form_data: OAuth2PasswordRequestForm = Depends()):
    """
    Variante para formulários HTML: redireciona em vez de retornar JSON.
    Mantém a mesma lógica de autenticação e bloqueio de trial expirado.
    """
    try:
        is_trial = SignupFreeTrial(data=None)
        archived_now = await is_trial.remove_account_after_trial(
            target_by_email=form_data.username,
        )
        if archived_now:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail='Sua conta de teste de 7 dias expirou.',
            )

        account = await TrialAccount.filter(email=form_data.username).first()
        if account and (not account.subscription_active or account.archived_at):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail='Sua conta de teste foi encerrada.',
            )

        verify_auth = await checking_account(
            request=None,
            target={
                'username': form_data.username,
                'email': form_data.username,
                'password': form_data.password,
            },
        )
        if verify_auth is None:
            verify_auth = await checking_account_trial(
                request=None,
                target={
                    'username': form_data.username,
                    'email': form_data.username,
                    'password': form_data.password,
                },
            )

        if verify_auth is None or not isinstance(verify_auth, dict):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail='Credenciais inválidas.',
            )

        response = RedirectResponse(
            url='/agendame/dashboard',
            status_code=status.HTTP_303_SEE_OTHER,
        )
        cookie_kwargs = _cookie_kwargs()

        access_token = verify_auth.get('access_token')
        if access_token:
            response.set_cookie(
                key='access_token',
                value=access_token,
                max_age=60 * 60 * 24 * 7,
                **cookie_kwargs,
            )

        refresh_token = verify_auth.get('refresh_token')
        if refresh_token:
            response.set_cookie(
                key='refresh_token',
                value=refresh_token,
                max_age=60 * 60 * 24 * 30,
                **cookie_kwargs,
            )

        return response

    except HTTPException as e:
        logger.warning('Erro no login web: %s', e.detail)
        return RedirectResponse(
            url=f'/login?error={quote(str(e.detail))}',
            status_code=status.HTTP_303_SEE_OTHER,
        )

    except Exception as e:
        logger.exception('Erro inesperado no login web: %s', e)
        return RedirectResponse(
            url='/login?error=Erro%20interno%20no%20servidor',
            status_code=status.HTTP_303_SEE_OTHER,
        )


# ======================================================
# LOGOUT (GET) — redireciona para /login
# ======================================================

@router_login.get('/logout')
async def logout_user(request: Request):
    """Rota para logout do usuário."""
    try:
        current_user = await get_current_user(request)
    except Exception:
        current_user = None

    response = RedirectResponse(
        url='/login',
        status_code=status.HTTP_303_SEE_OTHER,
    )

    # Remove cookies com os MESMOS atributos usados na criação
    response.delete_cookie(
        key='access_token',
        **_cookie_kwargs(),
    )
    response.delete_cookie('refresh_token', path='/')
    response.delete_cookie('user_id', path='/')

    response.headers['Cache-Control'] = (
        'no-store, no-cache, must-revalidate, max-age=0'
    )
    response.headers['Pragma'] = 'no-cache'

    logger.info(
        'Logout: user=%s',
        current_user.email if current_user else 'desconhecido',
    )

    return response


# ======================================================
# LOGOUT (POST) — para APIs
# ======================================================

@router_login.post('/logout')
async def logout_user_api(request: Request):
    """Rota de logout para APIs (POST)."""
    try:
        current_user = await get_current_user(request)
    except Exception:
        current_user = None

    response = JSONResponse(
        status_code=status.HTTP_200_OK,
        content={
            'message': 'Logout realizado com sucesso',
            'user': current_user.email if current_user else None,
        },
    )

    response.delete_cookie(
        key='access_token',
        **_cookie_kwargs(),
    )
    response.delete_cookie('refresh_token', path='/')
    response.delete_cookie('user_id', path='/')

    return response





# Schema para receber os dados do Frontend
class UpdateCompanySchema(BaseModel):
    business_name: str
    business_type: str
    phone: str
    whatsapp: str | None = None

@router_login.put('/update')
async def update_company_data(
    data: UpdateCompanySchema,
    current_user: SystemUser = Depends(get_current_user),
):
    """
    Atualiza os dados da empresa (seja conta Trial ou Pagante).
    """
    # 1. Busca o model real no banco de dados
    if current_user.is_trial:
        company = await TrialAccount.filter(id=current_user.id).first()
    else:
        company = await User.filter(id=current_user.id).first()

    if not company:
        raise HTTPException(status_code=404, detail="Empresa não encontrada.")

    # 2. Atualiza os campos
    company.business_name = data.business_name.strip()
    company.business_type = data.business_type.strip()
    company.phone = data.phone.strip()
    if data.whatsapp:
        company.whatsapp = data.whatsapp.strip()

    # 3. Salva no banco
    await company.save()

    # 4. Retorna os dados atualizados no formato esperado pelo frontend
    # O companyTab.js espera: result.user.business_name, etc.
    return {
        "message": "Dados atualizados com sucesso",
        "user": {
            "id": company.id,
            "username": company.username,
            "email": company.email,
            "business_name": company.business_name,
            "business_type": company.business_type,
            "business_slug": company.business_slug,
            "phone": company.phone,
            "whatsapp": company.whatsapp,
            "is_trial": current_user.is_trial
        }
    }