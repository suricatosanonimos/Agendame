import os

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

# Importa o ambiente Jinja2 compartilhado já configurado em app/core/config.py.
# Esse objeto já tem o url_for global registrado (gera caminhos relativos,
# ex: "/trial", evitando ERR_CONNECTION_REFUSED no Codespaces).
from app.core.config import templates

router = APIRouter()



@router.get('/', response_class=HTMLResponse)
def landpage_agendame(request: Request):
    """Pagina inicial da landpage do Agendame."""
    return templates.TemplateResponse('landpage.html', {'request': request})