# app/routes/register_trial.py

import os
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse
from tortoise.exceptions import IntegrityError

from app.core.config import templates
from app.schemas.auth.schemas_register import CrateUser, CrateUserResponse
from app.service.auth.auth_register import SignupFreeTrial, create_account

# (Opcional) coloque aqui o helper de envio de e-mail quando implementar o TODO
# from app.utils.mailer import send_welcome_email


router = APIRouter(tags=['Templates'], prefix='')


# ============================================================
# Página HTML da landpage trial
# ============================================================

@router.get(
    '/agendame/trial',
    response_class=HTMLResponse,
    name='create_trial_account',
)
async def get_trial_page(request: Request):
    """Exibe a página HTML da landpage de trial."""
    return templates.TemplateResponse(
        'register-trial.html', {'request': request}
    )


# ============================================================
# Criação de conta trial (7 dias grátis)
# ============================================================

@router.post(
    '/auth/signup/free-trial',
    status_code=status.HTTP_201_CREATED,
    response_model=CrateUserResponse,
    summary='Cria conta trial de 7 dias',
    description=(
        'Cria uma conta TrialAccount com 7 dias grátis. '
        'O `business_slug` é gerado automaticamente a partir do '
        '`business_name` caso não seja informado. '
        'Telefone e WhatsApp são normalizados no padrão BR.'
    ),
)
async def signup_trial(
    target: CrateUser,
    background_tasks: BackgroundTasks,
):
    # 1. Transforma o schema validado em dict
    data = target.model_dump()

    # 2. Executa o serviço
    service = SignupFreeTrial(data=data)

    try:
        result = await service.create()
    except HTTPException:
        # Erros de negócio (409 e-mail duplicado, 422 campos, etc.)
        raise
    except IntegrityError as e:
        # Corrida: e-mail ou slug cadastrado entre o check e o create
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail='E-mail ou business_slug já cadastrado.',
        ) from e
    except Exception as e:
        # Qualquer outra falha inesperada
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Error: {e}',
        ) from e

    # 3. (TODO) e-mail de confirmação — não bloqueia a resposta
    # background_tasks.add_task(send_welcome_email, target.email)

    return result