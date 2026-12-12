import os

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.core.config import templates
from app.models.user import User
from app.models.trial import TrialAccount


router = APIRouter(prefix='', tags=['agendame_chat'])


async def _validate_company_exists(company_slug: str):
    """
    Verifica se a empresa existe no banco (User ou TrialAccount).
    Lança 404 se não encontrar.
    """
    # Busca primeiro na tabela de usuários pagantes
    company = await User.filter(business_slug=company_slug).first()
    
    # Se não achou, busca na tabela de trials
    if not company:
        company = await TrialAccount.filter(business_slug=company_slug).first()
        
    if not company:
        # Empresa não existe → levanta 404 para o main.py redirecionar para /404
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail='Empresa não encontrada'
        )
    
    return company


@router.get('/agendame/{company_slug}', response_class=HTMLResponse)
async def render_agendame_chat(request: Request, company_slug: str):
    """
    Rota para renderizar a página de chat de agendamento.
    Exemplo: /agendame/corte-supremo-barber-spa
    """
    # Valida se a empresa existe antes de renderizar
    await _validate_company_exists(company_slug)

    return templates.TemplateResponse(
        'agendame.html', {'request': request, 'company_slug': company_slug}
    )


@router.get('/{company_slug}', response_class=HTMLResponse)
async def render_agendame_chat_short(request: Request, company_slug: str):
    """
    Rota alternativa: /corte-supremo-barber-spa
    """
    # Valida se a empresa existe antes de renderizar
    await _validate_company_exists(company_slug)

    return templates.TemplateResponse(
        'agendame.html', {'request': request, 'company_slug': company_slug}
    )