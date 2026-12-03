"""Tests de integracion HTTP para POST /printing/sales/{id}/receipt.

Sin mocks: los caminos de error se prueban de verdad (sin impresora
configurada, impresora que no existe en este equipo, venta inexistente,
permisos). El envio real a una impresora fisica no se automatiza -- se
verifica a mano con la XPOS T86LR (ver docs/impresora-comprobantes.md).
"""
from uuid import uuid4

from app.core.config.settings import settings
from app.modules.auth.security.jwt_handler import JWTHandler
from app.modules.inventory.enums.movement_source_type import MovementSourceType
from app.modules.inventory.schemas.batch_intake_create import BatchIntakeCreate
from app.modules.inventory.services.inventory_service import InventoryService
from app.modules.product.enums.tracking_type import TrackingType
from factories import (
    create_customer,
    create_product,
    create_role_with_permission,
    create_user,
)

_PRINT_URL = "/api/v1/printing/sales/{sale_id}/receipt"


async def _headers(db_session, *permission_codes) -> dict:
    roles = [
        await create_role_with_permission(db_session, code)
        for code in permission_codes
    ]
    user = await create_user(db_session, role_ids=[role.id for role in roles])
    return {"Authorization": f"Bearer {JWTHandler.create_access_token(user.id)}"}


async def _create_sale(client, db_session) -> str:
    headers = await _headers(db_session, "sales.create")
    customer = await create_customer(db_session)
    product = await create_product(db_session, tracking_type=TrackingType.BATCH)
    await InventoryService(db_session).register_batch_intake(
        BatchIntakeCreate(
            product_id=product.id,
            quantity=5,
            unit_cost="10.00",
            source_type=MovementSourceType.MANUAL,
        )
    )
    response = await client.post(
        "/api/v1/sales",
        headers=headers,
        json={
            "customer_id": str(customer.id),
            "lines": [{"product_id": str(product.id), "quantity": 1}],
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


async def test_print_without_configured_printer_returns_400(
    client, db_session, monkeypatch
):
    monkeypatch.setattr(settings.business, "printer_name", None)
    sale_id = await _create_sale(client, db_session)
    headers = await _headers(db_session, "sales.read")

    response = await client.post(
        _PRINT_URL.format(sale_id=sale_id), headers=headers
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "No receipt printer is configured (BUSINESS__PRINTER_NAME)."
    )


async def test_print_to_a_printer_not_installed_returns_503(
    client, db_session, monkeypatch
):
    missing_printer = f"Impresora inexistente {uuid4().hex[:8]}"
    monkeypatch.setattr(settings.business, "printer_name", missing_printer)
    sale_id = await _create_sale(client, db_session)
    headers = await _headers(db_session, "sales.read")

    response = await client.post(
        _PRINT_URL.format(sale_id=sale_id), headers=headers
    )

    assert response.status_code == 503
    detail = response.json()["detail"]
    # En Windows con pywin32 la impresora no aparece instalada; en otro
    # sistema no hay impresion directa. Ambos son 503, nunca 500.
    assert missing_printer in detail or "only available on Windows" in detail


async def test_print_unknown_sale_returns_404(client, db_session, monkeypatch):
    monkeypatch.setattr(settings.business, "printer_name", "XPOS T86LR")
    headers = await _headers(db_session, "sales.read")

    response = await client.post(
        _PRINT_URL.format(sale_id=uuid4()), headers=headers
    )

    assert response.status_code == 404


async def test_print_requires_sales_read_permission(client, db_session):
    headers = await _headers(db_session, "customers.read")

    response = await client.post(
        _PRINT_URL.format(sale_id=uuid4()), headers=headers
    )

    assert response.status_code == 403
