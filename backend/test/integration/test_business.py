"""Tests de integracion HTTP para GET /business/info (datos del negocio
que se imprimen en el comprobante de venta, leidos de BUSINESS__* en el
.env)."""
from app.core.config.settings import settings
from app.modules.auth.security.jwt_handler import JWTHandler
from factories import create_role_with_permission, create_user

_URL = "/api/v1/business/info"


async def _headers(db_session, *permission_codes) -> dict:
    roles = [
        await create_role_with_permission(db_session, code)
        for code in permission_codes
    ]
    user = await create_user(db_session, role_ids=[role.id for role in roles])
    return {"Authorization": f"Bearer {JWTHandler.create_access_token(user.id)}"}


async def test_business_info_returns_configured_data_and_nulls_blanks(
    client, db_session, monkeypatch
):
    monkeypatch.setattr(settings.business, "name", "Celulares Neza")
    monkeypatch.setattr(settings.business, "tax_id", "900123456-7")
    monkeypatch.setattr(settings.business, "address", "Calle 10 # 5-20")
    monkeypatch.setattr(settings.business, "phone", "   ")
    monkeypatch.setattr(settings.business, "email", None)
    monkeypatch.setattr(settings.business, "receipt_footer", "Gracias")
    monkeypatch.setattr(settings.business, "printer_name", None)

    headers = await _headers(db_session, "sales.read")

    response = await client.get(_URL, headers=headers)

    assert response.status_code == 200
    assert response.json() == {
        "name": "Celulares Neza",
        "tax_id": "900123456-7",
        "address": "Calle 10 # 5-20",
        "phone": None,
        "email": None,
        "receipt_footer": "Gracias",
        "direct_printing": False,
    }


async def test_business_info_falls_back_to_default_name_when_blank(
    client, db_session, monkeypatch
):
    monkeypatch.setattr(settings.business, "name", "  ")
    headers = await _headers(db_session, "sales.read")

    response = await client.get(_URL, headers=headers)

    assert response.status_code == 200
    assert response.json()["name"] == "MobileERP"


async def test_business_info_requires_sales_read_permission(client, db_session):
    headers = await _headers(db_session, "customers.read")

    response = await client.get(_URL, headers=headers)

    assert response.status_code == 403


async def test_business_info_requires_authentication(client):
    response = await client.get(_URL)

    assert response.status_code == 401


async def test_business_info_reports_direct_printing_when_printer_configured(
    client, db_session, monkeypatch
):
    monkeypatch.setattr(settings.business, "printer_name", "XPOS T86LR")
    headers = await _headers(db_session, "sales.read")

    response = await client.get(_URL, headers=headers)

    assert response.status_code == 200
    assert response.json()["direct_printing"] is True
