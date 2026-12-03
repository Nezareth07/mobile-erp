from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool

from app.core.exceptions import BadRequestException
from app.modules.auth.dependencies import require_permission
from app.modules.business.services.business_info import (
    get_business_info,
    get_printer_name,
)
from app.modules.printing.services.receipt_builder import (
    build_sale_receipt,
    receipt_number,
)
from app.modules.printing.services.windows_printer import send_raw
from app.modules.sale.dependencies import get_sale_service
from app.modules.sale.schemas.sale_response import SaleResponse
from app.modules.sale.services.sale_service import SaleService

router = APIRouter(
    prefix="/printing",
    tags=["Printing"],
)


@router.post(
    "/sales/{sale_id}/receipt",
    status_code=204,
    # Imprimir no modifica la venta: basta con poder leerla.
    dependencies=[Depends(require_permission("sales.read"))],
)
async def print_sale_receipt(
    sale_id: UUID,
    service: SaleService = Depends(get_sale_service),
):
    printer_name = get_printer_name()

    if printer_name is None:
        raise BadRequestException(
            "No receipt printer is configured (BUSINESS__PRINTER_NAME)."
        )

    sale = SaleResponse.model_validate(await service.get_sale(sale_id))
    data = build_sale_receipt(sale, get_business_info())

    # La API de impresion de Windows es bloqueante: se ejecuta fuera del
    # event loop para no frenar otras peticiones mientras imprime.
    await run_in_threadpool(
        send_raw,
        printer_name,
        data,
        f"Comprobante {receipt_number(sale.id)}",
    )
