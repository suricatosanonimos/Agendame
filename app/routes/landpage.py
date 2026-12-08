import os

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

# Importa o ambiente Jinja2 compartilhado já configurado em app/core/config.py.
# Esse objeto já tem o url_for global registrado (gera caminhos relativos,
# ex: "/trial", evitando ERR_CONNECTION_REFUSED no Codespaces).
from app.core.config import templates, templates_config

router = APIRouter()


# ======================================================
# BASE PATHS (mantidos para compatibilidade / debug)
# ======================================================
# Observação: continuam definidos para não quebrar imports existentes,
# mas não são mais usados para criar um novo Jinja2Templates.

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
template_dir = os.path.join(BASE_DIR, 'templates')


@router.get('/', response_class=HTMLResponse)
def landpage_agendame(request: Request):
    return templates.TemplateResponse('landpage.html', {'request': request})