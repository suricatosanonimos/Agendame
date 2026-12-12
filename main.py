import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator, Optional

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app.core.config import AuthMiddleware, templates, templates_config
from app.database.init_database import (
    close_database,
    init_database,
    print_database_info,
)
from app.routes import router
from app.routes.router import register_routes


# ======================================================
# BASE PATHS
# ======================================================

static_dir = Path(templates_config.static_dir)


# ======================================================
# URL DINÂMICA (Codespaces / Local)
# ======================================================

def get_public_url(port: int = 8000, path: str = '') -> str:
    """Constrói a URL pública dinamicamente (Codespaces ou local)."""
    codespace_name = os.getenv("CODESPACE_NAME")
    forwarding_domain = os.getenv("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN")

    if codespace_name and forwarding_domain:
        base_url = f"https://{codespace_name}-{port}.{forwarding_domain}"
    else:
        base_url = f"http://localhost:{port}"

    return f"{base_url}{path}"


# ======================================================
# LIFESPAN (STARTUP / SHUTDOWN)
# ======================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Gerencia o ciclo de vida da aplicação (startup/shutdown)"""

    env_path = Path(__file__).resolve().parent / ".env"

    if env_path.exists():
        print(f"ENV LOAD: {env_path}")
        load_dotenv(env_path)
    else:
        print(f"ENV: {env_path} [ERRO: .env não encontrado]")

    # Database startup
    ok = await init_database()
    if not ok:
        raise RuntimeError('Falha ao inicializar o banco de dados')

    print_database_info()

    yield

    # Database shutdown
    await close_database()


# ======================================================
# SERVER CLASS
# ======================================================

class Server:
    """
    Responsável por:
    - criar a instância do FastAPI
    - configurar arquivos estáticos
    - configurar middlewares
    - registrar rotas
    - configurar exception handlers
    - iniciar o servidor
    """

    def __init__(self) -> None:
        self.app = FastAPI(
            title='Agendame',
            description='Sistema de agendamento para salões e serviços',
            version='1.0.0',
            lifespan=lifespan,
            docs_url='/docs',
            redoc_url='/redoc',
        )

        # Vincula o app ao url_for global do Jinja2.
        # Gera caminhos relativos (ex: "/trial") em vez de URLs
        # absolutas, evitando ERR_CONNECTION_REFUSED no Codespaces.
        templates_config.bind_app(self.app)

        # ORDEM IMPORTA (Starlette executa na ordem INVERSA de adição):
        # 1) static files
        # 2) middlewares (Auth, depois CORS)
        # 3) rotas
        # 4) exception handlers
        # 5) ProxyHeaders por último (executa primeiro)
        self.setup_static_files()
        self.setup_middlewares()
        self.setup_routes()
        self.setup_exception_handlers()

        # ProxyHeaders ADICIONADO POR ÚLTIMO → executa PRIMEIRO.
        # Garante que X-Forwarded-Host / X-Forwarded-Proto estejam
        # aplicados antes de qualquer outro middleware processar.
        self.app.add_middleware(ProxyHeadersMiddleware, trusted_hosts="*")

    # --------------------------------------------------
    def setup_static_files(self) -> None:
        """Configuração de arquivos estáticos"""

        if not static_dir.exists():
            print(f'Aviso: Diretório static não encontrado: {static_dir}')
            static_dir.mkdir(parents=True, exist_ok=True)
            print(f'Diretório static criado: {static_dir}')

        static_files = StaticFiles(
            directory=str(static_dir),
            html=True,
            check_dir=True,
        )

        self.app.mount('/static', static_files, name='static')

    # --------------------------------------------------
    def setup_middlewares(self) -> None:
        """Configuração global de middlewares"""

        origins_env = os.getenv('ORIGIN', 'http://localhost:8000')
        allow_origins = [origin.strip() for origin in origins_env.split(',') if origin.strip()]

        # ⚠️ Auth primeiro, CORS por último (executa ANTES na prática).
        # Motivo: CORS precisa injetar headers em TODAS as respostas,
        # inclusive nos redirects do Auth. Se CORS executar depois,
        # o navegador bloqueia o redirect por falta dos headers.

        self.app.add_middleware(AuthMiddleware)

        self.app.add_middleware(
            CORSMiddleware,
            allow_origins=allow_origins,
            allow_credentials=True,
            allow_methods=['GET', 'POST', 'PUT', 'DELETE', 'OPTIONS'],
            allow_headers=['*'],
        )

    # --------------------------------------------------
    def setup_routes(self) -> None:
        """Registro central de rotas."""
        register_routes(self.app)

    # --------------------------------------------------
    def setup_exception_handlers(self) -> None:
        """Configura handlers de exceção global"""
        from fastapi.encoders import jsonable_encoder
        from fastapi.exceptions import RequestValidationError

        @self.app.exception_handler(RequestValidationError)
        async def validation_exception_handler(
            request: Request, exc: RequestValidationError
        ):
            # O jsonable_encoder transforma ValueErrors (dentro de 'ctx')
            # em strings legíveis, permitindo a serialização em JSON.
            return JSONResponse(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                content={
                    'detail': jsonable_encoder(exc.errors()),
                    'body': jsonable_encoder(exc.body),
                },
            )

        @self.app.exception_handler(404)
        async def not_found_exception_handler(
            request: Request, exc: Exception
        ):
            path = request.url.path

            # Rotas de API → JSON 404
            is_api = (
                path.startswith('/api/')
                or path.startswith('/auth/')
                or path.startswith('/agendame/appointments')
                or path.startswith('/agendame/services')
                or path.startswith('/agendame/clients')
                or path.startswith('/agendame/company')
                or path.startswith('/agendame/dashboard')
                or path.startswith('/company/')
                or path.startswith('/clients')
                or path.startswith('/dashboard/')
            )

            if is_api:
                return JSONResponse(
                    status_code=status.HTTP_404_NOT_FOUND,
                    content={'detail': 'Recurso não encontrado'},
                )

            # Páginas HTML → redireciona para /404
            return RedirectResponse(
                url='/404',
                status_code=status.HTTP_303_SEE_OTHER,
            )

    # --------------------------------------------------
    def run(self, host: str = '0.0.0.0', port: int = 8000) -> None:
        """Inicia o servidor"""

        public_base = get_public_url(port)
        public_docs = get_public_url(port, '/docs')

        print(f"\n{'=' * 50}")
        print('🚀 Iniciando Agendame')
        print(f'📁 Diretório estático: {static_dir}')
        print(f"🌐 URL: {public_base}")
        print(f'📚 Documentação: {public_docs}')
        print(f"{'=' * 50}\n")

        uvicorn.run(
            'main:app',
            host=host,
            port=port,
            reload=os.getenv('ENVIRONMENT', 'DEVELOPMENT') == 'DEVELOPMENT',
            workers=1,
            # ⚠️ Importante para Codespaces/proxy:
            proxy_headers=True,
            forwarded_allow_ips='*',
        )


# ======================================================
# BOOTSTRAP
# ======================================================

server_instance = Server()
app = server_instance.app


if __name__ == '__main__':
    server_instance.run()