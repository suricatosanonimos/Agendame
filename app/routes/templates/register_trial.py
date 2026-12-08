# register_trial.py

import os

from pathlib import Path

from fastapi import APIRouter, Request, status
from fastapi.responses import HTMLResponse, JSONResponse

# Importa o ambiente Jinja2 compartilhado já configurado em app/core/config.py.
# Esse objeto já tem o url_for global registrado (gera caminhos relativos,
# ex: "/trial", evitando ERR_CONNECTION_REFUSED no Codespaces).
from app.core.config import templates

from app.schemas.auth.schemas_register import CrateUser
from app.service.auth.auth_register import SignupFreeTrial, create_account


router = APIRouter(tags=['Templates'], prefix='')


# ======================================================
# BASE PATHS (mantidos para compatibilidade / debug)
# ======================================================
# Observação: continuam definidos para não quebrar imports existentes,
# mas não são mais usados para criar um novo Jinja2Templates.

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
template_dir = os.path.join(BASE_DIR, 'templates')


@router.get(
    '/agendame/trial', response_class=HTMLResponse, name='create_trial_account'
)
async def get_login_page(request: Request):
    """Exibe a página HTML da landpage."""
    return templates.TemplateResponse(
        'register-trial.html', {'request': request}
    )


##################
# Rota responsável por criar conta de sete dias grátis
##################
@router.post('/auth/signup/free-trial', status_code=status.HTTP_201_CREATED)
async def signup_trial(target: CrateUser):

    # Podemos remover isso depois
    data = {
        'username': target.username,
        'email': target.email,
        'password': target.password,
        'business_name': target.business_name,
        'business_type': target.business_type,
        'phone': target.phone,
        'whatsapp': target.whatsapp,
        'business_slug': target.business_slug,
    }

    create = SignupFreeTrial(data=data)
    result = await create.create()

    return result