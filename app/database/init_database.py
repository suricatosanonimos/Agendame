# init_database.py
import os
from typing import Any, Dict

from dotenv import load_dotenv
from tortoise import Tortoise
from tortoise.exceptions import ConfigurationError, DBConnectionError

load_dotenv()

DEFAULT_SQLITE_PATH = 'agendame.db'


# migration.py
from tortoise import BaseDBAsyncClient, fields, models


async def upgrade(db: BaseDBAsyncClient) -> str:
    await db.execute_script(
        """
        ALTER TABLE clients
        ADD COLUMN trial_account_id INT NULL,
        ADD FOREIGN KEY (trial_account_id) REFERENCES trial(id);
    """
    )
    return 'Added trial_account_id to clients table'


async def downgrade(db: BaseDBAsyncClient) -> str:
    await db.execute_script(
        """
        ALTER TABLE clients
        DROP COLUMN trial_account_id;
    """
    )
    return 'Removed trial_account_id from clients table'


def normalize_database_url(url: str) -> str:
    """
    Normaliza a URL do banco para compatibilidade com Tortoise ORM.
    Tortoise NÃO aceita 'postgresql://', apenas 'postgres://'
    """
    if url.startswith('postgresql://'):
        return url.replace('postgresql://', 'postgres://', 1)
    return url


def get_database_config() -> Dict[str, Any]:
    environment = os.getenv('ENVIRONMENT', 'DEVELOPMENT')

    # =========================
    # PRODUÇÃO (Supabase/Postgres)
    # =========================
    if environment == 'PRODUCTION':
        print(' [OK] Usando configuração de PRODUÇÃO (PostgreSQL - Supabase)')

        raw_database_url = os.getenv('DATABASE_URL')

        if not raw_database_url:
            raise ValueError('[ERRO] DATABASE_URL não definido no .env')

        database_url = normalize_database_url(raw_database_url)

        return {
            'connections': {'default': database_url},
            'apps': {
                'models': {
                    'models': [
                        'app.models.user',
                        'app.models.trial',
                        'aerich.models',  # necessário para o aerich rastrear migrações
                        # futuros:
                        # 'app.models.client',
                        # 'app.models.service',
                        # 'app.models.appointment',
                    ],
                    'default_connection': 'default',
                },
            },
            'use_tz': False,
            'timezone': 'UTC',
        }

    # =========================
    # DESENVOLVIMENTO (SQLite)
    # =========================
    print(' [OK] Usando configuração de DESENVOLVIMENTO (SQLite)')

    db_name = os.getenv('DB_NAME_DEV_LOCAL', DEFAULT_SQLITE_PATH)

    return {
        'connections': {'default': f'sqlite://{db_name}'},
        'apps': {
            'models': {
                'models': [
                    'app.models.user',
                    'app.models.trial',
                ],
                'default_connection': 'default',
            }
        },
        'use_tz': False,
        'timezone': 'UTC',
    }


TORTOISE_ORM = get_database_config()


async def init_database() -> bool:
    print('🔧 Inicializando banco de dados...')

    try:
        await Tortoise.init(config=TORTOISE_ORM)
        print('[OK] Tortoise ORM inicializado')

        # Teste real de conexão
        conn = Tortoise.get_connection('default')
        await conn.execute_query('SELECT 1')
        print('[OK] Conexão verificada')

        # Criação automática de tabelas
        await Tortoise.generate_schemas()
        print('[OK] Tabelas criadas/verificadas')

        print_database_info()
        return True

    except DBConnectionError as e:
        print(f'[ERRO] Falha de conexão com banco: {e}')
        return False

    except ConfigurationError as e:
        print(f'[ERRO] Erro de configuração ORM: {e}')
        return False

    except Exception as e:
        print(f'[ERRO] Erro inesperado: {e}')
        return False


async def close_database():
    try:
        await Tortoise.close_connections()
        print('[OK] Conexões fechadas')
    except Exception as e:
        print(f'[AVISO] Erro ao fechar conexões: {e}')


def print_database_info():
    conn = TORTOISE_ORM['connections']['default']

    print('-----------------------------------------')
    if isinstance(conn, str) and conn.startswith('postgres'):
        print('📦 Conectado a PostgreSQL (Supabase)')
        print(f"   - Host: {conn.split('@')[1].split('/')[0]}")
    else:
        print('📦 Conectado a SQLite')
        print(f'   - Arquivo: {conn}')

    print(f"   - Timezone: {TORTOISE_ORM.get('timezone')}")
    print('-----------------------------------------')
