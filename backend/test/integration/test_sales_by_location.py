"""Tests de integracion: una venta solo consume stock de su propia sucursal.

Cada test crea una segunda `Location` dentro de la transaccion del test
(`db_session`), asi que la sucursal sembrada por las migraciones
("Tienda Principal", la activa mas antigua) sigue siendo la que se usa
cuando una venta no envia `location_id`.

Tambien cubre el redondeo del costo unitario: la respuesta expone el
costo por unidad redondeado a 2 decimales, mientras que el costo total de
la venta usa el costo exacto de lo consumido.

Sin mocks, sin sleep().
"""
from uuid import uuid4

from sqlalchemy import select

from app.modules.inventory.enums.location_type import LocationType
from app.modules.inventory.enums.movement_source_type import MovementSourceType
from app.modules.inventory.models.location import Location
from app.modules.inventory.models.stock_lot import StockLot
from app.modules.inventory.models.stock_movement import StockMovement
from app.modules.inventory.schemas.batch_intake_create import BatchIntakeCreate
from app.modules.inventory.schemas.serial_intake_create import SerialIntakeCreate
from app.modules.inventory.services.inventory_service import InventoryService
from app.modules.product.enums.tracking_type import TrackingType
from app.modules.auth.security.jwt_handler import JWTHandler
from factories import (
    create_customer,
    create_product,
    create_role_with_permission,
    create_user,
)

_SALES_URL = "/api/v1/sales"


async def _headers(db_session, *permission_codes) -> dict:
    roles = [
        await create_role_with_permission(db_session, code)
        for code in permission_codes
    ]
    user = await create_user(db_session, role_ids=[role.id for role in roles])
    return {"Authorization": f"Bearer {JWTHandler.create_access_token(user.id)}"}


async def _create_branch(db_session) -> Location:
    location = Location(
        name=f"Sucursal {uuid4().hex[:8]}",
        type=LocationType.STORE,
        is_active=True,
    )
    db_session.add(location)
    await db_session.flush()
    return location


async def _intake_batch(db_session, product, quantity, unit_cost, location_id=None):
    return await InventoryService(db_session).register_batch_intake(
        BatchIntakeCreate(
            product_id=product.id,
            quantity=quantity,
            unit_cost=unit_cost,
            location_id=location_id,
            source_type=MovementSourceType.MANUAL,
        )
    )


async def test_batch_sale_does_not_use_stock_from_another_location(
    client, db_session
):
    headers = await _headers(db_session, "sales.create")
    customer = await create_customer(db_session)
    branch = await _create_branch(db_session)
    product = await create_product(db_session, tracking_type=TrackingType.BATCH)
    await _intake_batch(db_session, product, 10, "5.00", location_id=branch.id)

    # La venta va a la sucursal por defecto, que no tiene stock.
    response = await client.post(
        _SALES_URL,
        headers=headers,
        json={
            "customer_id": str(customer.id),
            "lines": [{"product_id": str(product.id), "quantity": 1}],
        },
    )

    assert response.status_code == 400
    assert "Insufficient stock" in response.json()["detail"]

    lot = (
        await db_session.execute(
            select(StockLot).where(StockLot.product_id == product.id)
        )
    ).scalar_one()
    assert lot.quantity_available == 10


async def test_batch_sale_consumes_only_lots_at_the_sale_location(
    client, db_session
):
    headers = await _headers(db_session, "sales.create")
    customer = await create_customer(db_session)
    branch = await _create_branch(db_session)
    product = await create_product(db_session, tracking_type=TrackingType.BATCH)
    main_lot = await _intake_batch(db_session, product, 10, "5.00")
    branch_lot = await _intake_batch(
        db_session, product, 10, "7.00", location_id=branch.id
    )

    response = await client.post(
        _SALES_URL,
        headers=headers,
        json={
            "customer_id": str(customer.id),
            "location_id": str(branch.id),
            "lines": [{"product_id": str(product.id), "quantity": 3}],
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["total_cost"] == "21.00"

    await db_session.refresh(main_lot)
    await db_session.refresh(branch_lot)
    assert main_lot.quantity_available == 10
    assert branch_lot.quantity_available == 7

    movements = (
        await db_session.execute(
            select(StockMovement).where(
                StockMovement.source_reference == body["id"]
            )
        )
    ).scalars().all()
    assert len(movements) == 1
    assert movements[0].location_id == branch.id


async def test_serial_sale_rejects_unit_stocked_at_another_location(
    client, db_session
):
    headers = await _headers(db_session, "sales.create")
    customer = await create_customer(db_session)
    branch = await _create_branch(db_session)
    product = await create_product(db_session, tracking_type=TrackingType.SERIAL)
    imei = str(uuid4().int)[:15]
    await InventoryService(db_session).register_serial_intake(
        SerialIntakeCreate(
            product_id=product.id,
            imei=imei,
            unit_cost="80.00",
            location_id=branch.id,
            source_type=MovementSourceType.MANUAL,
        )
    )

    response = await client.post(
        _SALES_URL,
        headers=headers,
        json={
            "customer_id": str(customer.id),
            "lines": [
                {"product_id": str(product.id), "quantity": 1, "imei": imei}
            ],
        },
    )

    assert response.status_code == 400
    assert "not stocked at this location" in response.json()["detail"]

    unit = await InventoryService(db_session).get_unit_by_imei(imei)
    assert unit.status.value == "in_stock"


async def test_available_stock_endpoint_filters_by_location(client, db_session):
    headers = await _headers(db_session, "inventory.read")
    branch = await _create_branch(db_session)
    product = await create_product(db_session, tracking_type=TrackingType.BATCH)
    await _intake_batch(db_session, product, 4, "5.00")
    await _intake_batch(db_session, product, 6, "5.00", location_id=branch.id)

    url = f"/api/v1/inventory/products/{product.id}/stock"

    total = await client.get(url, headers=headers)
    at_branch = await client.get(
        url, headers=headers, params={"location_id": str(branch.id)}
    )
    unknown = await client.get(
        url, headers=headers, params={"location_id": str(uuid4())}
    )

    assert total.json()["available_quantity"] == 10
    assert at_branch.json()["available_quantity"] == 6
    assert unknown.status_code == 404


async def test_batch_sale_rounds_unit_cost_but_keeps_exact_total_cost(
    client, db_session
):
    """Se consumen todos los lotes, asi que el resultado no depende del
    orden FIFO (ambos lotes comparten `received_at` dentro de la misma
    transaccion)."""
    headers = await _headers(db_session, "sales.create")
    customer = await create_customer(db_session)
    product = await create_product(
        db_session, tracking_type=TrackingType.BATCH, sale_price="20.00"
    )
    await _intake_batch(db_session, product, 1, "10.00")
    await _intake_batch(db_session, product, 2, "10.01")

    response = await client.post(
        _SALES_URL,
        headers=headers,
        json={
            "customer_id": str(customer.id),
            "lines": [{"product_id": str(product.id), "quantity": 3}],
        },
    )

    assert response.status_code == 201
    body = response.json()
    # 10.00 + 2 * 10.01 = 30.02 -> 30.02 / 3 = 10.0066... -> 10.01
    assert body["lines"][0]["unit_cost"] == "10.01"
    assert body["total_cost"] == "30.02"
    assert body["profit"] == "29.98"
