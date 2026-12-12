

from fastapi import APIRouter, Form, HTTPException, Request, status


from app.schemas.auth.schemas_register import CrateUser
from app.service.auth.auth_register import SignupFreeTrial, create_account


router = APIRouter(tags=['Autenticação'], prefix='/auth')



@router.post('/register', status_code=status.HTTP_201_CREATED)
async def register(target: CrateUser):
    """Rota para registra uma empresa/salão"""
    data = {
        'username': target.username,
        'email': target.email,
        'password': target.password,
        'business_name': target.business_name,
        'business_type': target.business_type,
        'phone': target.phone,
        'whatsapp': target.whatsapp,
        'business_slug': target.business_slug,
    }

    create = await create_account(target=data)

    if create:
        return {'message': 'account created successfully'}

    else:
        return create
