from pydantic import BaseModel


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    refresh_token: str | None = None  # estava faltando
    user_id: int
    username: str
    email: str
    business_name: str | None = None
    slug: str | None = None  # estava 'slog' (typo)
    is_trial: bool = False  # estava faltando
    days_remaining: int | None = None  # estava faltando

    class Config:
        # `response` e `arbitrary_types_allowed` foram removidos:
        # o schema não deve conter RedirectResponse nem campos arbitrários.
        str_strip_whitespace = True
