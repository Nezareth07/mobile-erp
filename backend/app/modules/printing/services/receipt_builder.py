"""Arma el comprobante de venta como bytes ESC/POS para una impresora
termica de 80 mm (XPOS T86LR y compatibles POS80).

Funcion pura: no toca base de datos ni impresora, solo transforma una
venta + los datos del negocio en bytes. Por eso se prueba con tests
unitarios sin infraestructura.

Mismo contenido que el comprobante HTML del frontend
(frontend/src/features/sales/components/SaleReceipt.tsx): datos del
negocio, numero, fecha, sucursal, cliente, lineas con IMEI, total, notas y
pie. Nunca imprime costo ni utilidad. No es factura electronica DIAN.
"""
import textwrap
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from app.modules.business.schemas.business_info_response import (
    BusinessInfoResponse,
)
from app.modules.sale.enums.sale_status import SaleStatus
from app.modules.sale.schemas.sale_response import SaleResponse

# 80 mm de papel con la fuente A (12 puntos de ancho sobre 576 puntos
# imprimibles) = 48 caracteres por linea.
LINE_WIDTH = 48

# Colombia no tiene horario de verano: UTC-5 fijo. Se evita zoneinfo
# porque en Windows requiere instalar el paquete tzdata.
_COLOMBIA_TZ = timezone(timedelta(hours=-5))

# PC850 (Multilingual Latin I): tiene a, e, i, o, u con tilde, n con
# virgulilla y signos de apertura. ESC t 2 la selecciona en la impresora.
_ENCODING = "cp850"

_ESC = b"\x1b"
_GS = b"\x1d"

_INIT = _ESC + b"@"
_CODE_PAGE_PC850 = _ESC + b"t\x02"
_ALIGN_LEFT = _ESC + b"a\x00"
_ALIGN_CENTER = _ESC + b"a\x01"
_BOLD_ON = _ESC + b"E\x01"
_BOLD_OFF = _ESC + b"E\x00"
_SIZE_NORMAL = _GS + b"!\x00"
_SIZE_DOUBLE = _GS + b"!\x11"
_FEED_AND_CUT = _ESC + b"d\x04" + _GS + b"VA\x03"


def receipt_number(sale_id) -> str:
    """Mismo formato que receiptNumber() del frontend: V- + 8 hex."""
    return f"V-{sale_id.hex[:8].upper()}"


def format_cop(value: Decimal) -> str:
    """$ 1.700.000 -- pesos sin decimales, punto como separador de miles."""
    pesos = int(Decimal(value).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    sign = "-" if pesos < 0 else ""
    return f"{sign}$ {abs(pesos):,}".replace(",", ".")


def format_datetime(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(_COLOMBIA_TZ).strftime("%d/%m/%Y %H:%M")


class _Receipt:
    def __init__(self) -> None:
        self._parts: list[bytes] = [_INIT, _CODE_PAGE_PC850]

    def raw(self, command: bytes) -> None:
        self._parts.append(command)

    def text(self, value: str) -> None:
        for line in _wrap(value):
            self._parts.append((line + "\n").encode(_ENCODING, "replace"))

    def row(self, left: str, right: str) -> None:
        """Texto a la izquierda y monto alineado a la derecha."""
        space = LINE_WIDTH - len(right) - 1
        lines = _wrap(left, max(space, 1))
        for line in lines[:-1]:
            self.text(line)
        last = lines[-1]
        padding = LINE_WIDTH - len(last) - len(right)
        # Se escribe directo (sin _wrap) para conservar el relleno de
        # espacios que alinea el monto a la derecha.
        self._parts.append(
            (last + " " * max(padding, 1) + right + "\n").encode(
                _ENCODING, "replace"
            )
        )

    def separator(self) -> None:
        self.text("-" * LINE_WIDTH)

    def bytes(self) -> bytes:
        return b"".join(self._parts + [_FEED_AND_CUT])


def _wrap(value: str, width: int = LINE_WIDTH) -> list[str]:
    return textwrap.wrap(value, width) or [""]


def build_sale_receipt(
    sale: SaleResponse,
    business: BusinessInfoResponse,
) -> bytes:
    receipt = _Receipt()

    receipt.raw(_ALIGN_CENTER + _BOLD_ON + _SIZE_DOUBLE)
    # En doble tamano caben la mitad de caracteres por linea.
    for line in textwrap.wrap(business.name, LINE_WIDTH // 2) or [""]:
        receipt.text(line)
    receipt.raw(_SIZE_NORMAL + _BOLD_OFF)

    if business.tax_id:
        receipt.text(f"NIT: {business.tax_id}")
    if business.address:
        receipt.text(business.address)
    if business.phone:
        receipt.text(f"Tel: {business.phone}")
    if business.email:
        receipt.text(business.email)

    receipt.separator()
    receipt.raw(_BOLD_ON)
    receipt.text("COMPROBANTE DE VENTA")
    receipt.raw(_BOLD_OFF)
    receipt.text(f"No. {receipt_number(sale.id)}")
    if sale.status == SaleStatus.CANCELLED:
        receipt.raw(_BOLD_ON)
        receipt.text("*** ANULADA ***")
        receipt.raw(_BOLD_OFF)

    receipt.raw(_ALIGN_LEFT)
    receipt.separator()
    receipt.text(f"Fecha: {format_datetime(sale.sale_date)}")
    receipt.text(f"Sucursal: {sale.location.name}")
    receipt.text(f"Cliente: {sale.customer.name}")
    receipt.separator()

    for line in sale.lines:
        receipt.raw(_BOLD_ON)
        receipt.text(line.product.name)
        receipt.raw(_BOLD_OFF)
        if line.imei:
            receipt.text(f"IMEI: {line.imei}")
        receipt.row(
            f"{line.quantity} x {format_cop(line.unit_price)}",
            format_cop(line.subtotal),
        )

    receipt.separator()
    item_count = sum(line.quantity for line in sale.lines)
    receipt.row("Artículos", str(item_count))
    receipt.raw(_BOLD_ON)
    receipt.row("TOTAL", format_cop(sale.total_amount))
    receipt.raw(_BOLD_OFF)

    if sale.notes:
        receipt.separator()
        receipt.text(f"Notas: {sale.notes}")

    receipt.separator()
    receipt.raw(_ALIGN_CENTER)
    if business.receipt_footer:
        receipt.text(business.receipt_footer)
    receipt.text("Este documento no es una factura")
    receipt.text("electrónica de venta.")
    receipt.raw(_ALIGN_LEFT)

    return receipt.bytes()
