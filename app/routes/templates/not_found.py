# not_found.py
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse


from app.core.config import templates


router = APIRouter(tags=['Not Found'])

@router.get('/404', response_class=HTMLResponse)
async def not_found(request: Request):
    """
    Página de erro 404
    """
    return templates.TemplateResponse(
        '404.html',
        {
            'request': request,
            'title': 'Página não encontrada',
            'description': 'A página que você está procurando não foi encontrada.',
        },
        status_code=404,
    )