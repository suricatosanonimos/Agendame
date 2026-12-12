from fastapi import FastAPI

# ==========================================================
# IMPORTS DE ROTAS
# ==========================================================
# Templates (HTML)
from app.routes.templates.home import router as home_router
from app.routes.templates.health import router as health_router
from app.routes.templates.register_trial import router as trial_router

# Autenticação
from app.routes.auth.login import router as login_api_router
from app.routes.auth.login import router_login as login_html_router
from app.routes.auth.register import router as register_router

# Landpage
from app.routes.landpage import router as landpage_router

# Módulo Agendame (Company)
from app.routes.agendame_company.agendame_service import router as adm_services_router
from app.routes.agendame_company.appointments import router as appointments_router
from app.routes.agendame_company.info_company import router as info_company_router
from app.routes.agendame_company.register_services import router as create_services_router

# Módulo Clientes (Público)
from app.routes.customers.public_services import router as public_routes

# Chat/Dashboard
from app.routes.agendame import router as agendame_chat_router

# Pagina de 404 
from app.routes.templates.not_found import router as not_found_router

# IMPORTANTE: Descomente e ajuste o caminho se você tiver uma rota específica para o dashboard/stats
# from app.routes.agendame_company.dashboard_stats import router as dashboard_stats_router


def register_routes(app: FastAPI) -> None:
    """
    Centraliza o registro de todas as rotas da aplicação.
    """
    
    # ==========================================================
    # 1. ROTAS DE API (Devem vir primeiro para não serem engolidas)
    # ==========================================================
    
    # Autenticação (API)
    app.include_router(login_api_router)
    
    # Company - API
    app.include_router(create_services_router)
    app.include_router(adm_services_router)
    app.include_router(appointments_router)
    app.include_router(info_company_router)
    
    # Clientes Públicos
    app.include_router(public_routes)
    
    # Dashboard Stats (Se existir, descomente a importação acima e a linha abaixo)
    # app.include_router(dashboard_stats_router)

    # ==========================================================
    # 2. ROTAS DE TEMPLATES HTML (Páginas)
    # ==========================================================
    
    # Auth (HTML)
    app.include_router(login_html_router)
    app.include_router(register_router)
    
    # Landpage e Trial
    app.include_router(landpage_router)
    app.include_router(trial_router)
    
    # Home e Health
    app.include_router(home_router)
    app.include_router(health_router)

    # Página de 404 (HTML)
    app.include_router(not_found_router)
    
    # Chat / Agendame (HTML) - Geralmente tem rotas como /agendame/dashboard
    app.include_router(
        agendame_chat_router, 
        prefix='', 
        tags=['agendame_chat']
    )

    