# info_company.py

from fastapi import APIRouter, Depends, HTTPException

from app.controllers.company.company_data import MyCompany
from app.service.jwt.depends import SystemUser, get_current_user

router = APIRouter(tags=["Agendame-info"])
# info_company.py


@router.get("/agendame/{company_slug}/info")
async def get_company_info(
    company_slug: str,
    current_user: SystemUser = Depends(get_current_user),
):
    company_id = current_user.id
    try:
        company = await MyCompany.create(company_id=company_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail="Empresa não encontrada") from e

    return {
        "company": {
            "id": company.company_id(),
            "name": company.company_name(),
            "slug": company.company_slug(),
            "phone": company.company_phone(),
            "whatsapp": company.company_whatsapp(),
            "type": company.company_business_type(),  # O frontend vai ler isso como 'type'
            "url_default": company.company_url_unic(),
            "active": company.is_active(),
        }
    }
