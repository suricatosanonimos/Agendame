# health.py

from datetime import datetime, timezone

from fastapi import APIRouter

# Define o tempo de início da aplicação (aware UTC)
START_TIME = datetime.now(timezone.utc)

router = APIRouter(tags=['Health'])


@router.get('/health', name='health_check')
async def health_check():
    """Endpoint de verificação de saúde da aplicação."""
    now = datetime.now(timezone.utc)
    return {
        'status': 'ok',
        'message': 'Application is healthy',
        'timestamp': now.isoformat(),
        'uptime_seconds': int((now - START_TIME).total_seconds()),
        'keepalive': True,
    }


@router.get('/ping')
async def ping():
    """Endpoint simples para ping/keep-alive."""
    return {
        'status': 'pong',
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'service': 'agendame',
        'message': 'Server is alive',
    }


@router.get('/keepalive')
async def keep_alive():
    """Endpoint específico para keep-alive."""
    now = datetime.now(timezone.utc)
    uptime = now - START_TIME
    return {
        'alive': True,
        'timestamp': now.isoformat(),
        'uptime_seconds': int(uptime.total_seconds()),
        'uptime_human': str(uptime).split('.')[0],  # Ex: "0:15:32"
    }