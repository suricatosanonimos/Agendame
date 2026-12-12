from typing import Optional

from pydantic import BaseModel, EmailStr


class CrateUser(BaseModel):
    username: str
    email: EmailStr
    password: str
    status: bool = True
    business_name: str
    business_type: str
    phone: str
    whatsapp: str
    business_slug: str




# app/schemas/trial.py

from datetime import datetime
from typing import Optional

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
)

import re


# ============================================================
# Constantes / Regex
# ============================================================

# Nome de exibição do salão — aceita letras, números, espaço, _ e -
# NÃO permite acento (evita problemas em URL, slug, e-mails, exports)
_BUSINESS_NAME_RE = re.compile(r'^[A-Za-z0-9 _\-]+$')

# Slug — só minúsculas, números, _ e -, começando/terminando com alfanumérico
_SLUG_RE = re.compile(r'^[a-z0-9](?:[a-z0-9_-]*[a-z0-9])?$')

# Telefone BR: (DD) 9XXXX-XXXX ou (DD) XXXX-XXXX, com ou sem máscara
_PHONE_BR_RE = re.compile(r'^\(?\d{2}\)?\s?\d{4,5}-?\d{4}$')


# ============================================================
# Helpers de formatação BR
# ============================================================

def _format_phone_br(value: str) -> str:
    """Normaliza telefone para (DD) 9XXXX-XXXX ou (DD) XXXX-XXXX."""
    digits = re.sub(r'\D', '', value)
    if len(digits) == 11:
        return f'({digits[:2]}) {digits[2:7]}-{digits[7:]}'
    if len(digits) == 10:
        return f'({digits[:2]}) {digits[2:6]}-{digits[6:]}'
    return value  # deixa passar para o validator reclamar


def _normalize_business_name(value: str) -> str:
    """
    Remove acentos e normaliza espaços para o nome de exibição do salão.
    'Salão São João' → 'Salao Sao Joao'
    """
    import unicodedata

    normalized = unicodedata.normalize('NFKD', value)
    normalized = ''.join(c for c in normalized if not unicodedata.combining(c))
    # Colapsa espaços múltiplos
    return re.sub(r'\s+', ' ', normalized).strip()


def _slugify(value: str) -> str:
    """
    Converte um texto em slug válido para URL.
    'Salão São João' → 'salao-sao-joao'
    """
    import unicodedata

    normalized = unicodedata.normalize('NFKD', value)
    normalized = ''.join(c for c in normalized if not unicodedata.combining(c))
    normalized = normalized.lower()
    normalized = re.sub(r'[^a-z0-9]+', '-', normalized)
    return normalized.strip('-')


# ============================================================
# Schema principal
# ============================================================

class TrialSignupSchema(BaseModel):
    """Schema de entrada para cadastro de conta trial (7 dias grátis)."""

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra='forbid',  # rejeita campos desconhecidos
        json_schema_extra={
            'example': {
                'username': 'joao_silva',
                'email': 'joao@exemplo.com',
                'password': 'SenhaForte123!',
                'business_name': 'Salao Show',
                'business_type': 'barbearia',
                'phone': '(11) 91234-5678',
                'whatsapp': '(11) 91234-5678',
                'business_slug': 'salao-show',
            }
        },
    )

    # --------------------------
    # Dados de acesso
    # --------------------------
    username: str = Field(
        ...,
        min_length=3,
        max_length=120,
        pattern=r'^[A-Za-z0-9_.-]+$',
        description='Nome de usuário (letras, números, _, . e -)',
    )

    email: EmailStr = Field(
        ...,
        max_length=120,
        description='E-mail válido, único no sistema',
    )

    password: str = Field(
        ...,
        min_length=8,
        max_length=100,
        description='Senha (mín. 8 caracteres)',
    )

    # --------------------------
    # Dados do salão
    # --------------------------
    business_name: str = Field(
        ...,
        min_length=2,
        max_length=200,
        description='Nome de exibição do salão (sem acentos)',
    )

    business_type: str = Field(
        ...,
        min_length=2,
        max_length=100,
        description='Tipo do negócio (ex.: barbearia, salao, studio)',
    )

    business_slug: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=100,
        description='Slug para URL (se vazio, gerado a partir do business_name)',
    )

    phone: str = Field(
        ...,
        min_length=10,
        max_length=20,
        description='Telefone BR: (DD) 9XXXX-XXXX ou (DD) XXXX-XXXX',
    )

    whatsapp: Optional[str] = Field(
        default=None,
        min_length=10,
        max_length=20,
        description='WhatsApp BR (opcional)',
    )

    # --------------------------
    # Validators
    # --------------------------

    @field_validator('username')
    @classmethod
    def _validate_username(cls, v: str) -> str:
        if v.lower() in {'admin', 'root', 'system', 'null', 'undefined'}:
            raise ValueError('Esse nome de usuário é reservado.')
        return v

    @field_validator('email')
    @classmethod
    def _normalize_email(cls, v: str) -> str:
        # EmailStr já valida o formato; aqui só normalizamos o case
        return v.lower()

    @field_validator('password')
    @classmethod
    def _validate_password(cls, v: str) -> str:
        if not any(c.isdigit() for c in v):
            raise ValueError('A senha deve conter ao menos um número.')
        if not any(c.isalpha() for c in v):
            raise ValueError('A senha deve conter ao menos uma letra.')
        return v

    @field_validator('business_name')
    @classmethod
    def _normalize_business_name(cls, v: str) -> str:
        # Remove acentos ANTES de validar
        v = _normalize_business_name(v)
        if not _BUSINESS_NAME_RE.match(v):
            raise ValueError(
                'Nome do salão aceita apenas letras sem acento, números, espaço, _ e -.'
            )
        return v

    @field_validator('business_type')
    @classmethod
    def _normalize_business_type(cls, v: str) -> str:
        return _normalize_business_name(v).lower()

    @field_validator('business_slug')
    @classmethod
    def _validate_slug(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.lower().strip()
        if not _SLUG_RE.match(v):
            raise ValueError(
                'Slug inválido: use apenas minúsculas, números, _ e -, '
                'começando e terminando com letra ou número.'
            )
        return v

    @field_validator('phone', 'whatsapp')
    @classmethod
    def _validate_phone_br(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if not _PHONE_BR_RE.match(v.strip()):
            raise ValueError(
                'Telefone inválido. Use o formato (DD) 9XXXX-XXXX ou (DD) XXXX-XXXX.'
            )
        return _format_phone_br(v)

    # --------------------------
    # Pós-validação (model_validator)
    # --------------------------

    def model_post_init(self, __context) -> None:
        """
        Se business_slug não foi informado, gera automaticamente
        a partir do business_name.
        """
        if not self.business_slug:
            object.__setattr__(self, 'business_slug', _slugify(self.business_name))


# ============================================================
# Schema de saída
# ============================================================

class TrialSignupResponse(BaseModel):
    """Resposta do cadastro trial."""

    username: str
    email: EmailStr
    days_remaining: int = Field(..., ge=0, description='Dias restantes de trial')
    status: bool = True
    is_trial: bool = True


class TrialStatusResponse(BaseModel):
    """Status do trial — para o endpoint de consulta constante."""

    email: EmailStr
    business_name: str
    business_slug: Optional[str]
    subscription_start: Optional[datetime]
    subscription_end: Optional[datetime]
    days_remaining: int = Field(..., ge=0)
    is_active: bool
    is_expired: bool
    is_archived: bool






class CrateUserResponse(BaseModel):
    """Resposta do endpoint de cadastro de conta trial."""

    model_config = ConfigDict(
        str_strip_whitespace=True,
        json_schema_extra={
            'example': {
                'username': 'joao_silva',
                'email': 'joao@exemplo.com',
                'days_remaining': 7,
                'status': True,
                'is_trial': True,
            }
        },
    )

    username: str = Field(
        ...,
        min_length=3,
        max_length=120,
        description='Nome de usuário cadastrado',
    )

    email: EmailStr = Field(
        ...,
        description='E-mail cadastrado (normalizado em lowercase)',
    )

    days_remaining: int = Field(
        ...,
        ge=0,
        description='Dias restantes de trial (0 se já expirou)',
    )

    status: bool = Field(
        default=True,
        description='Indica que o cadastro foi concluído com sucesso',
    )

    is_trial: bool = Field(
        default=True,
        description='Sempre True — este endpoint só cria contas trial',
    )