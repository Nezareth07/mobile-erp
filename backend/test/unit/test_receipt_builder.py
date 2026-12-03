"""Tests unitarios del comprobante ESC/POS (funcion pura, sin base de
datos ni impresora)."""
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from app.modules.business.schemas.business_info_response import (
    BusinessInfoResponse,
)
from app.modules.printing.services.receipt_builder import (
    LINE_WIDTH,
    build_sale_receipt,
    format_cop,
    format_datetime,
    receipt_number,
)
from app.modules.sale.schemas.sale_response import SaleResponse

_SALE_ID = UUID("3f9a12bc-0000-4000-8000-000000000001")


def _sale(**overrides) -> SaleResponse:
    data = {
        "id": _SALE_ID,
        "customer": {"id": UUID(int=1), "name": "Juan Pérez"},
        "location": {
            "id": UUID(int=2),
            "name": "Tienda Principal",
            "type": "store",
        },
        "status": "confirmed",
        "sale_date": datetime(2026, 12, 1, 15, 30, tzinfo=timezone.utc),
        "total_amount": Decimal("2400000.00"),
        "total_cost": Decimal("1800000.00"),
        "profit": Decimal("600000.00"),
        "notes": "Pago en efectivo",
        "lines": [
            {
                "id": UUID(int=3),
                "product": {
                    "id": UUID(int=4),
                    "name": "iPhone 16 Pro Max 256GB Azul",
                    "sku": "IPH16PM-256-AZL",
                },
                "quantity": 1,
                "unit_price": Decimal("2300000.00"),
                "unit_cost": Decimal("1750000.00"),
                "subtotal": Decimal("2300000.00"),
                "imei": "356789012345678",
            },
            {
                "id": UUID(int=5),
                "product": {
                    "id": UUID(int=6),
                    "name": "Cargador USB-C 20W",
                    "sku": "CARG-USBC-20W",
                },
                "quantity": 2,
                "unit_price": Decimal("50000.00"),
                "unit_cost": Decimal("25000.00"),
                "subtotal": Decimal("100000.00"),
                "imei": None,
            },
        ],
        "created_at": datetime(2026, 12, 1, tzinfo=timezone.utc),
        "updated_at": datetime(2026, 12, 1, tzinfo=timezone.utc),
    }
    data.update(overrides)
    return SaleResponse.model_validate(data)


def _business(**overrides) -> BusinessInfoResponse:
    data = {
        "name": "Celulares Neza",
        "tax_id": "900123456-7",
        "address": "Calle 10 # 5-20",
        "phone": "3001234567",
        "email": None,
        "receipt_footer": "Gracias por su compra",
        "direct_printing": True,
    }
    data.update(overrides)
    return BusinessInfoResponse(**data)


def _text(data: bytes) -> str:
    return data.decode("cp850")


def _lines(data: bytes) -> list[str]:
    return _text(data).split("\n")


def test_format_cop_uses_colombian_grouping_without_decimals():
    assert format_cop(Decimal("2300000.00")) == "$ 2.300.000"
    assert format_cop(Decimal("999.50")) == "$ 1.000"
    assert format_cop(Decimal("0")) == "$ 0"


def test_format_datetime_converts_utc_to_colombia_time():
    value = datetime(2026, 12, 1, 3, 15, tzinfo=timezone.utc)
    assert format_datetime(value) == "30/11/2026 22:15"


def test_receipt_number_matches_frontend_format():
    assert receipt_number(_SALE_ID) == "V-3F9A12BC"


def test_receipt_starts_with_init_and_pc850_and_ends_with_cut():
    data = build_sale_receipt(_sale(), _business())

    assert data.startswith(b"\x1b@\x1bt\x02")
    assert data.endswith(b"\x1dVA\x03")


def test_receipt_contains_store_sale_lines_imei_and_total():
    text = _text(build_sale_receipt(_sale(), _business()))

    for expected in (
        "Celulares Neza",
        "NIT: 900123456-7",
        "Calle 10 # 5-20",
        "Tel: 3001234567",
        "COMPROBANTE DE VENTA",
        "No. V-3F9A12BC",
        "Fecha: 01/12/2026 10:30",
        "Sucursal: Tienda Principal",
        "Cliente: Juan Pérez",
        "iPhone 16 Pro Max 256GB Azul",
        "IMEI: 356789012345678",
        "Cargador USB-C 20W",
        "Notas: Pago en efectivo",
        "Gracias por su compra",
        "electrónica de venta.",
    ):
        assert expected in text, expected


def test_amount_rows_are_right_aligned_to_the_full_paper_width():
    # TOTAL va en negrita: el comando ESC E precede al texto en la linea.
    lines = [
        _strip_commands(line)
        for line in _lines(build_sale_receipt(_sale(), _business()))
    ]

    total_line = next(line for line in lines if line.startswith("TOTAL"))
    charger_row = next(line for line in lines if line.startswith("2 x "))
    articles_row = next(line for line in lines if line.startswith("Artículos"))

    assert total_line.endswith("$ 2.400.000")
    assert len(total_line) == LINE_WIDTH
    assert charger_row == "2 x $ 50.000".ljust(LINE_WIDTH - 9) + "$ 100.000"
    assert articles_row.endswith("3")
    assert len(articles_row) == LINE_WIDTH


def test_no_printed_line_exceeds_the_paper_width():
    long_name = "Producto con un nombre larguisimo " * 4
    sale = _sale(
        lines=[
            {
                "id": UUID(int=7),
                "product": {"id": UUID(int=8), "name": long_name, "sku": "X"},
                "quantity": 1,
                "unit_price": Decimal("10.00"),
                "unit_cost": Decimal("5.00"),
                "subtotal": Decimal("10.00"),
                "imei": None,
            }
        ],
        notes="Nota muy larga " * 10,
    )

    for line in _lines(build_sale_receipt(sale, _business())):
        assert len(_strip_commands(line)) <= LINE_WIDTH, line


def _strip_commands(line: str) -> str:
    result = []
    i = 0
    while i < len(line):
        if line[i] in ("\x1b", "\x1d"):
            command = line[i + 1 : i + 2]
            # ESC @ no lleva parametro; el resto lleva uno (VA lleva dos).
            i += 2 if command == "@" else 4 if command == "V" else 3
            continue
        result.append(line[i])
        i += 1
    return "".join(result)


def test_never_prints_cost_or_profit():
    text = _text(build_sale_receipt(_sale(), _business()))

    assert "1.800.000" not in text
    assert "600.000" not in text
    assert "1.750.000" not in text


def test_empty_store_fields_and_notes_are_skipped():
    business = _business(tax_id=None, address=None, phone=None, receipt_footer=None)
    text = _text(build_sale_receipt(_sale(notes=None), business))

    assert "NIT:" not in text
    assert "Tel:" not in text
    assert "Notas:" not in text


def test_cancelled_sale_is_marked():
    text = _text(build_sale_receipt(_sale(status="cancelled"), _business()))

    assert "*** ANULADA ***" in text
