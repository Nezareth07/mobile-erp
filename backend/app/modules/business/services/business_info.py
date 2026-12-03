from app.core.config.settings import settings
from app.modules.business.schemas.business_info_response import (
    BusinessInfoResponse,
)


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip() or None


def get_business_info() -> BusinessInfoResponse:
    """Datos del negocio para el comprobante, leidos de BUSINESS__* en el
    .env (no de la base de datos). Un valor vacio se devuelve como None
    para que no se imprima."""
    business = settings.business

    return BusinessInfoResponse(
        name=business.name.strip() or "MobileERP",
        tax_id=_clean(business.tax_id),
        address=_clean(business.address),
        phone=_clean(business.phone),
        email=_clean(business.email),
        receipt_footer=_clean(business.receipt_footer),
        direct_printing=_clean(business.printer_name) is not None,
    )


def get_printer_name() -> str | None:
    return _clean(settings.business.printer_name)
