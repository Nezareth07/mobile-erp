from fastapi import APIRouter, Depends

from app.modules.auth.dependencies import require_permission
from app.modules.business.schemas.business_info_response import (
    BusinessInfoResponse,
)
from app.modules.business.services.business_info import get_business_info

router = APIRouter(
    prefix="/business",
    tags=["Business"],
)


@router.get(
    "/info",
    response_model=BusinessInfoResponse,
    # Se usa para imprimir el comprobante de una venta, asi que exige el
    # mismo permiso que leer ventas.
    dependencies=[Depends(require_permission("sales.read"))],
)
async def get_info():
    return get_business_info()
