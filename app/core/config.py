import os
import logging
from pathlib import Path
from typing import List, Optional
from urllib.parse import quote

from fastapi import Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger(__name__)
# ======================================================
# URL_FOR RELATIVO (Codespaces / proxy reverso)
# ======================================================
# Substitui o url_for do Starlette no Jinja2 para gerar
# caminhos relativos em vez de URLs absolutas.
#
# Problema original: atrás de um proxy (Codespaces), o FastAPI
# "acha" que está em localhost:8000 e gera links assim:
#     <a href="http://localhost:8000/trial">
# Resultando em ERR_CONNECTION_REFUSED no navegador do usuário.
#
# Solução: gerar <a href="/trial"> e o navegador completa o
# domínio público automaticamente.
# ======================================================

_url_for_app_ref = {"app": None}


def relative_url_for(name, *args, **kwargs):
    """
    Gera caminho relativo (ex: "/trial") para uma rota.

    Compatível com a assinatura do url_for do Starlette:
        url_for(name, **path_params)  # ex: url_for("user", id=5)
    """
    app = _url_for_app_ref["app"]
    if app is None:
        # Fallback: retorna apenas o path com o nome
        return f"/{name}"

    try:
        return app.url_path_for(name, **kwargs)
    except Exception as e:
        logger.error(f"[url_for] Erro ao gerar path para '{name}': {e}")
        return f"/{name}"


def bind_app_to_templates(app):
    """Vincula o app FastAPI ao url_for global do Jinja2."""
    _url_for_app_ref["app"] = app
    templates.env.globals["url_for"] = relative_url_for


# ======================================================
class TemplatesConfig:
    """Configuração dos templates Jinja2 para FastAPI."""

    def __init__(self):
        # Este arquivo está em: <PROJECT_ROOT>/app/core/config.py
        # abspath(__file__) = <PROJECT_ROOT>/app/core/config.py
        # dirname 1 = <PROJECT_ROOT>/app/core
        # dirname 2 = <PROJECT_ROOT>/app
        # dirname 3 = <PROJECT_ROOT> ← raiz do projeto
        self.BASE_DIR = os.path.dirname(
            os.path.dirname(
                os.path.dirname(os.path.abspath(__file__))
            )
        )
        logger.info(f'BASE_DIR: {self.BASE_DIR}')

        # Diretório de templates → <PROJECT_ROOT>/app/templates
        self.template_dir = os.path.join(self.BASE_DIR, 'app', 'templates')
        self.templates = Jinja2Templates(directory=str(self.template_dir))
        logger.info(f'TEMPLATE DIR: {self.template_dir} (exists={os.path.exists(self.template_dir)})')

        # Registra url_for relativo como global do Jinja2
        # (garante que {{ url_for('nome_rota') }} gere apenas "/rota")
        self.templates.env.globals["url_for"] = relative_url_for

        # Diretório de arquivos estáticos → <PROJECT_ROOT>/app/static
        self.static_dir = os.path.join(self.BASE_DIR, 'app', 'static')

        # Verificar/criar o diretório static
        if not os.path.exists(self.static_dir):
            logger.info('Aviso: Diretório static não encontrado')
            os.makedirs(self.static_dir, exist_ok=True)
            logger.info('Diretório static criado')

        logger.info('STATICO ENCONTRADO')

    # --------------------------------------------------
    def bind_app(self, app):
        """
        Vincula o app FastAPI para que o url_for global possa
        resolver rotas por nome.

        Chame em main.py após criar o app:
            templates_config.bind_app(app)
        """
        bind_app_to_templates(app)


########################################################################
templates_config = TemplatesConfig()
templates = templates_config.templates

# ======================================================
# MIDDLEWARE DE AUTENTICAÇÃO
# ======================================================
class AuthMiddleware(BaseHTTPMiddleware):
    """Middleware para verificação de autenticação"""

    def __init__(self, app):
        super().__init__(app)

        # Verifica se está em produção
        self.is_production = (
            os.getenv('ENVIRONMENT', 'development') == 'production'
        )

        # Domínio para cookies (em produção)
        self.cookie_domain = os.getenv('COOKIE_DOMAIN', None)

        # Rotas públicas que NÃO precisam de autenticação
        self.public_routes = {
            '/',                        # Landpage
            '/login',                   # Página de login HTML
            '/trial',                   # Página de trial (nova rota)
            '/auth/agendame/trial',     # Página de trial (legado)
            '/404',                     # Página 404
            '/health',
            '/agendame/trial',          # Página de trial (legado)
            '/ping',
            '/keepalive',
            '/docs',
            '/redoc',
            '/openapi.json',
            '/favicon.ico',
            '/robots.txt',
            '/sitemap.xml',
        }

        # APIs públicas (não redirecionam, retornam JSON)
        self.public_api_routes = {
            '/auth/login',              # API de login (POST)
            '/auth/register',           # API de registro
            '/auth/signup/free-trial',  # API de trial
            '/auth/debug',              # API de debug
            '/auth/login/web',          # API de login web (legacy)
            '/auth/logout',             # API de logout
        }

        # Prefixos de rotas públicas
        self.public_prefixes = [
            '/agendame/trial',
            '/static/',
            '/docs/',
            '/redoc/',
            '/openapi',
            '/favicon',
            '/health',
        ]

        # Hosts/domínios permitidos
        self.allowed_hosts = self._get_allowed_hosts()

        # Padrões de hosts dinâmicos (Codespaces, Gitpod, etc.)
        self.allowed_host_suffixes = self._get_allowed_host_suffixes()

    # --------------------------------------------------
    def _get_allowed_hosts(self) -> List[str]:
        """Obtém lista de hosts permitidos do ambiente"""
        hosts_str = os.getenv('ALLOWED_HOSTS', '')
        if hosts_str:
            return [host.strip() for host in hosts_str.split(',') if host.strip()]

        default_hosts = ['localhost', '127.0.0.1', '0.0.0.0']

        if self.is_production:
            domain = os.getenv('DOMAIN')
            if domain:
                default_hosts.append(domain)
                default_hosts.append(f'www.{domain}')

        return default_hosts

    # --------------------------------------------------
    def _get_allowed_host_suffixes(self) -> List[str]:
        """Obtém sufixos de hosts permitidos (para ambientes dinâmicos)."""
        suffixes = [
            '.app.github.dev',
            '.githubpreview.dev',
            '.gitpod.io',
            '.onrender.com',
            '.up.railway.app',
            '.fly.dev',
            '.ngrok.io',
            '.ngrok-free.app',
            '.trycloudflare.com',
            '.loca.lt',
            '.vercel.app',
            '.netlify.app',
        ]

        extra = os.getenv('ALLOWED_HOST_SUFFIXES', '')
        if extra:
            suffixes.extend(
                s.strip() for s in extra.split(',') if s.strip()
            )

        return suffixes

    # --------------------------------------------------
    def _is_host_allowed(self, host: str) -> bool:
        """Verifica se o host é permitido."""
        if not host:
            return False

        host_no_port = host.split(':')[0].lower()

        if host_no_port in (h.lower() for h in self.allowed_hosts):
            return True

        for suffix in self.allowed_host_suffixes:
            if host_no_port.endswith(suffix.lower()):
                return True

        return False

    # --------------------------------------------------
    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        method = request.method

        # Verificação de host (em produção)
        if self.is_production:
            raw_host: Optional[str] = request.headers.get('host')
            if raw_host:
                host = raw_host.split(':')[0]
                if not self._is_host_allowed(host):
                    logger.critical(f'✗ Host não permitido: {host}')
                    return JSONResponse(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        content={'detail': 'Host não permitido'},
                    )

        # Log simplificado em produção
        if self.is_production:
            logger.info(f'{method} {path}')
        else:
            logger.info(f'\n=== MIDDLEWARE: {method} {path} ===')

        # Verifica se é uma rota pública
        if self._is_public_route(path, method):
            if not self.is_production:
                logger.info(f'✓ Rota pública: {path}')
            return await call_next(request)

        if not self.is_production:
            logger.info(f'✗ Rota protegida: {path}')

        # Verifica autenticação
        auth_result = await self._check_authentication(request)

        if method == 'GET' and path in ('/login', '/'):
            token = request.cookies.get('access_token')
            if token:
                try:
                    """
                    Verifica se o token é válido. Se for, redireciona para o dashboard.
                    Se não for válido, ignora e deixa o usuário na página de login.
                    """
                    from app.service.jwt.jwt_decode_token import DecodeToken
                    DecodeToken(token)
                    return RedirectResponse(
                        url='/agendame/dashboard',
                        status_code=status.HTTP_303_SEE_OTHER,
                    )
                except Exception as e:
                    logger.warning(f'Token inválido no cookie: {e}')

        if auth_result.get('authenticated'):
            if not self.is_production:
                logger.info('✓ Usuário autenticado: [200]')
            request.state.user = auth_result.get('user')
            return await call_next(request)
        else:
            error_msg: Optional[str] = auth_result.get('error')
            if not self.is_production:
                logger.info(f'✗ Não autenticado: {error_msg}')
            return await self._handle_unauthenticated(request, error_msg)

    # --------------------------------------------------
    def _is_public_route(self, path: str, method: str = 'GET') -> bool:
        """Verifica se a rota é pública"""

        # 0. Rotas protegidas SEMPRE têm prioridade sobre prefixos públicos
        protected_api_prefixes = (
            '/agendame/appointments',
            '/agendame/clients',
            '/agendame/company',
            '/agendame/services',
            '/agendame/dashboard',
            '/company',
            '/auth/me',
            '/auth/update',
            '/clients',
        )
        for prefix in protected_api_prefixes:
            if path.startswith(prefix):
                return False

        # 1. Match exato em rotas públicas
        if path in self.public_routes:
            return True

        # 2. APIs públicas (para métodos específicos)
        if path in self.public_api_routes:
            if path == '/auth/login':
                return method == 'POST'
            if path == '/auth/debug':
                return True
            return True

        # 3. Prefixos públicos
        for prefix in self.public_prefixes:
            if path.startswith(prefix):
                return True

        # 4. Páginas públicas da empresa (/agendame/{slug})
        if path.startswith('/agendame/') and not path.startswith('/agendame/dashboard'):
            parts = path.split('/')
            if len(parts) >= 3:
                private_sections = [
                    'dashboard',
                    'services',
                    'appointments',
                    'clients',
                    'company',
                    'settings',
                    'profile',
                ]
                if parts[2] not in private_sections:
                    return True

        # 5. Slug curto na raiz (/nome-empresa)
        if len(path.split('/')) == 2 and path != '/':
            slug = path.strip('/')
            if slug and '/' not in slug:
                return True

        return False

    # --------------------------------------------------
    async def _check_authentication(self, request: Request) -> dict:
        """Verifica se o usuário está autenticado"""

        access_token = request.cookies.get('access_token')

        if not access_token:
            auth_header = request.headers.get('Authorization')
            if auth_header and auth_header.startswith('Bearer '):
                access_token = auth_header.split(' ')[1]

        if not access_token:
            return {'authenticated': False, 'error': 'Acesso negado.'}

        if not self.is_production:
            print(f'Token encontrado: {access_token[:20]}...')

        try:
            from app.models.trial import TrialAccount
            from app.models.user import User
            from app.service.jwt.jwt_decode_token import DecodeToken

            decoded_data = DecodeToken(access_token)

            if not decoded_data:
                return {'authenticated': False, 'error': 'Token inválido.'}

            user_id = decoded_data.user_id

            user = await User.get_or_none(id=user_id)
            is_trial = False

            if not user:
                user = await TrialAccount.get_or_none(id=user_id)
                is_trial = True

            if not user:
                return {
                    'authenticated': False,
                    'error': 'Usuário não encontrado.',
                }

            user_data = {
                'id': user.id,
                'email': user.email,
                'username': user.username,
                'business_name': getattr(user, 'business_name', None),
                'business_slug': getattr(user, 'business_slug', None),
                'phone': getattr(user, 'phone', ''),
                'is_trial': is_trial,
                '_user_obj': user,
            }

            return {
                'authenticated': True,
                'user': user_data,
                'decoded_token': decoded_data,
            }

        except Exception as e:
            if not self.is_production:
                print(f'Erro ao verificar token: {e}')
            return {'authenticated': False, 'error': 'Erro de autenticação'}

    # --------------------------------------------------
    def _is_api_route(self, path: str) -> bool:
        """Identifica rotas que devem responder JSON (APIs)."""
        return (
            path.startswith('/auth/')
            or path.startswith('/api/')
            or path.startswith('/agendame/appointments')
            or path.startswith('/agendame/services')
            or path.startswith('/agendame/clients')
            or path.startswith('/agendame/company')
            or path.startswith('/agendame/dashboard')
            or path.startswith('/company/')
            or path.startswith('/clients')
            or path.startswith('/dashboard/')
        )

    # --------------------------------------------------
    async def _handle_unauthenticated(
        self, request: Request, error: Optional[str] = None
    ):
        """Lida com requisições não autenticadas"""

        path = request.url.path

        if not self.is_production:
            print(f'Tratando requisição não autenticada para: {path}')

        # Para APIs, o usuário pediu para MANTER o redirect para login.
        # Montamos os headers de segurança e redirecionamos.
        if self._is_api_route(path):
            if not self.is_production:
                print(f'Redirecionando API para login: {path}')

            response = RedirectResponse(
                url='/login',
                status_code=status.HTTP_303_SEE_OTHER,
            )

            response.headers.update({
                'WWW-Authenticate': 'Bearer',
                'Cache-Control': 'no-store, no-cache, must-revalidate, max-age=0',
                'Pragma': 'no-cache',
            })

            if self.is_production:
                response.headers.update({
                    'X-Frame-Options': 'DENY',
                    'X-Content-Type-Options': 'nosniff',
                    'Referrer-Policy': 'strict-origin-when-cross-origin',
                })

            return response

        # Se já estiver na página de login, mostra a página
        if path == '/login' or path.startswith('/agendame/trial'):
            if not self.is_production:
                print('Já está em rota pública de login/trial')

            return await self.app(
                request.scope, request.receive, request._send
            )

        # Para rotas web, redireciona para login (preservando a query string)
        next_url_path = path
        if request.url.query:
            next_url_path += f'?{request.url.query}'

        next_url = quote(next_url_path, safe='')
        redirect_url = f'/login?next={next_url}'

        if error:
            redirect_url += f'&error={quote(error)}'

        if not self.is_production:
            print(f'Redirecionando para: {redirect_url}')

        response = RedirectResponse(
            url=redirect_url, status_code=status.HTTP_303_SEE_OTHER
        )

        if self.is_production:
            response.headers.update({
                'Cache-Control': 'no-store, no-cache, must-revalidate, max-age=0',
                'Pragma': 'no-cache',
                'X-Frame-Options': 'DENY',
                'X-Content-Type-Options': 'nosniff',
                'Referrer-Policy': 'strict-origin-when-cross-origin',
            })

        return response