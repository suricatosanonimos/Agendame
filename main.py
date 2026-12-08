import os

from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator, Optional

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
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

# Usa o caminho calculado pelo config.py (garante consistência)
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

    env_path = Path(__file__).resolve().parent / ".env"  # main.py está na raiz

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
        # Isso faz com que {{ url_for('nome_rota') }} nos templates
        # gere apenas caminhos relativos (ex: "/trial"), e não URLs
        # absolutas (ex: "http://localhost:8000/trial"), evitando
        # ERR_CONNECTION_REFUSED no Codespaces.
        templates_config.bind_app(self.app)

        # ⚠️ IMPORTANTE (Codespaces / Proxy):
        # Este middleware faz o FastAPI/Starlette respeitar os headers
        # X-Forwarded-Host / X-Forwarded-Proto enviados pelo proxy do Codespaces.
        # Sem ele, `request.url_for()` e `request.base_url` retornam
        # "localhost:8000" em vez da URL pública do Codespaces.
        # DEVE ser adicionado antes de qualquer outro middleware/rota.
        self.app.add_middleware(ProxyHeadersMiddleware, trusted_hosts="*")

        # ORDEM IMPORTA:
        # 1) static files (monta /static)
        # 2) middlewares (CORS + Auth)
        # 3) rotas
        # 4) exception handlers
        self.setup_static_files()
        self.setup_middlewares()
        self.setup_routes()
        self.setup_exception_handlers()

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

        # Middleware de CORS
        self.app.add_middleware(
            CORSMiddleware,
            allow_origins=allow_origins,
            allow_credentials=True,
            allow_methods=['GET', 'POST', 'PUT', 'DELETE', 'OPTIONS'],
            allow_headers=['*'],
        )

        # Middleware de autenticação
        self.app.add_middleware(AuthMiddleware)

    # --------------------------------------------------

    def setup_routes(self) -> None:
        """Registro central de rotas."""
        register_routes(self.app)

    # --------------------------------------------------

    def setup_exception_handlers(self) -> None:
        """Configura handlers de exceção global"""

        from fastapi.exceptions import RequestValidationError

        @self.app.exception_handler(RequestValidationError)
        async def validation_exception_handler(
            request: Request, exc: RequestValidationError
        ):
            return JSONResponse(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                content={'detail': exc.errors(), 'body': exc.body},
            )

        @self.app.exception_handler(404)
        async def not_found_exception_handler(
            request: Request, exc: Exception
        ):
            if request.url.path.startswith(
                '/api/'
            ) or request.url.path.startswith('/auth/'):
                print('API 404 Not Found')

            return templates.TemplateResponse(
                '404.html', {'request': request}, status_code=404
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