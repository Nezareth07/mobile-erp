from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    BadRequestException,
    ConflictException,
    NotFoundException,
)
from app.modules.customer.models.customer import Customer
from app.modules.customer.repositories.customer_repository import (
    CustomerRepository,
)
from app.modules.customer.schemas.customer_summary import CustomerSummary
from app.modules.inventory.enums.product_unit_status import ProductUnitStatus
from app.modules.inventory.schemas.batch_sale_create import BatchSaleCreate
from app.modules.inventory.schemas.serial_sale_create import SerialSaleCreate
from app.modules.inventory.services.inventory_service import InventoryService
from app.modules.product.enums.tracking_type import TrackingType
from app.modules.product.models.product import Product
from app.modules.product.repositories.product_repository import ProductRepository
from app.modules.product.schemas.product_summary import ProductSummary
from app.modules.sale.enums.sale_status import SaleStatus
from app.modules.sale.models.sale import Sale
from app.modules.sale.models.sale_line import SaleLine
from app.modules.sale.repositories.sale_line_repository import (
    SaleLineRepository,
)
from app.modules.sale.repositories.sale_repository import SaleRepository
from app.modules.sale.schemas.daily_sales_point import DailySalesPoint
from app.modules.sale.schemas.sale_create import SaleCreate
from app.modules.sale.schemas.sales_summary import SalesSummary
from app.modules.sale.schemas.top_customer import TopCustomer
from app.modules.sale.schemas.top_selling_product import TopSellingProduct

_CENT = Decimal("0.01")

class SaleService:
    def __init__(
        self,
        session: AsyncSession,
    ):
        self.session = session

        self.sale_repository = SaleRepository(session)
        self.sale_line_repository = SaleLineRepository(session)
        self.customer_repository = CustomerRepository(session)
        self.product_repository = ProductRepository(session)
        self.inventory_service = InventoryService(session)

    async def get_sale(
        self,
        sale_id: UUID,
    ) -> Sale:
        sale = await self.sale_repository.get_by_id(sale_id)

        if sale is None:
            raise NotFoundException("Sale not found.")

        return sale

    async def get_sales(
        self,
        customer_id: UUID | None,
        limit: int,
        offset: int,
    ) -> list[Sale]:
        return await self.sale_repository.list_paginated(
            customer_id,
            limit,
            offset,
        )

    async def create_sale(
        self,
        data: SaleCreate,
    ) -> Sale:
        customer = await self._resolve_customer(data.customer_id)

        location = await self.inventory_service.resolve_location(
            data.location_id
        )

        products = await self._validate_lines(data, location.id)

        sale = Sale(
            customer_id=customer.id,
            location_id=location.id,
            status=SaleStatus.CONFIRMED,
            sale_date=data.sale_date or datetime.now(timezone.utc),
            total_amount=Decimal("0"),
            total_cost=Decimal("0"),
            profit=Decimal("0"),
            notes=data.notes,
        )

        await self.sale_repository.create(sale)
        await self.session.flush()

        total_amount = Decimal("0")
        total_cost = Decimal("0")

        for line_data in data.lines:
            product = products[line_data.product_id]

            unit_price = (
                line_data.unit_price
                if line_data.unit_price is not None
                else product.sale_price
            )

            subtotal = line_data.quantity * unit_price

            sale_line = SaleLine(
                sale_id=sale.id,
                product_id=product.id,
                quantity=line_data.quantity,
                unit_price=unit_price,
                unit_cost=Decimal("0"),
                subtotal=subtotal,
                imei=line_data.imei,
            )

            await self.sale_line_repository.create(sale_line)
            await self.session.flush()

            if product.tracking_type == TrackingType.SERIAL:
                unit = await self.inventory_service.register_serial_sale(
                    SerialSaleCreate(
                        product_id=product.id,
                        imei=line_data.imei,
                        location_id=location.id,
                        source_reference=str(sale.id),
                    ),
                    sale_line_id=sale_line.id,
                )
                line_total_cost = unit.unit_cost
            else:
                line_total_cost = (
                    await self.inventory_service.register_batch_sale(
                        BatchSaleCreate(
                            product_id=product.id,
                            quantity=line_data.quantity,
                            location_id=location.id,
                            source_reference=str(sale.id),
                        )
                    )
                )

            # The per-unit cost is rounded for display/storage only; the
            # sale total accumulates the exact cost of what was consumed,
            # so profit never drifts by rounding the average and
            # multiplying it back.
            sale_line.unit_cost = (
                line_total_cost / line_data.quantity
            ).quantize(_CENT, rounding=ROUND_HALF_UP)

            total_amount += subtotal
            total_cost += line_total_cost

        sale.total_amount = total_amount
        sale.total_cost = total_cost
        sale.profit = total_amount - total_cost

        await self.session.commit()

        return await self.get_sale(sale.id)

    async def _resolve_customer(
        self,
        customer_id: UUID | None,
    ) -> Customer:
        if customer_id is not None:
            customer = await self.customer_repository.get_by_id(customer_id)

            if customer is None:
                raise NotFoundException("Customer not found.")

            if not customer.is_active:
                raise BadRequestException("Customer is not active.")

            return customer

        customer = await self.customer_repository.get_default()

        if customer is None:
            raise BadRequestException(
                "No customer_id was provided and no default customer is "
                "configured."
            )

        return customer

    async def _validate_lines(
        self,
        data: SaleCreate,
        location_id: UUID,
    ) -> dict[UUID, Product]:
        products: dict[UUID, Product] = {}
        seen_identifiers: set[str] = set()
        requested_quantities: dict[UUID, int] = {}

        for line in data.lines:
            product = products.get(line.product_id)

            if product is None:
                product = await self.product_repository.get_by_id(
                    line.product_id
                )

                if product is None:
                    raise NotFoundException(
                        f"Product {line.product_id} not found."
                    )

                if not product.is_active:
                    raise BadRequestException(
                        f"Product {line.product_id} is not active."
                    )

                products[line.product_id] = product

            if product.tracking_type == TrackingType.SERIAL:
                if line.quantity != 1:
                    raise BadRequestException(
                        "Serial-tracked lines must have quantity=1."
                    )

                if not line.imei:
                    raise BadRequestException(
                        "imei is required for serial-tracked lines."
                    )

                if line.imei in seen_identifiers:
                    raise ConflictException(
                        f"IMEI {line.imei} is duplicated in this sale."
                    )

                seen_identifiers.add(line.imei)

                unit = await self.inventory_service.get_unit_by_imei(
                    line.imei
                )

                if unit.product_id != product.id:
                    raise NotFoundException(
                        f"IMEI {line.imei} does not belong to product "
                        f"{product.id}."
                    )

                if unit.status == ProductUnitStatus.SOLD:
                    raise ConflictException(
                        f"IMEI {line.imei} already sold."
                    )

                if unit.status != ProductUnitStatus.IN_STOCK:
                    raise BadRequestException(
                        f"IMEI {line.imei} is not available for sale."
                    )

                if unit.location_id != location_id:
                    raise BadRequestException(
                        f"IMEI {line.imei} is not stocked at this location."
                    )
            else:
                if line.imei:
                    raise BadRequestException(
                        "imei is only valid for serial-tracked lines."
                    )

                requested_quantities[line.product_id] = (
                    requested_quantities.get(line.product_id, 0)
                    + line.quantity
                )

        for product_id, total_quantity in requested_quantities.items():
            available = await self.inventory_service.get_available_stock(
                product_id,
                location_id,
            )

            if available.available_quantity < total_quantity:
                raise BadRequestException(
                    f"Insufficient stock for product {product_id} at this "
                    "location."
                )

        return products

    async def get_sales_summary(
        self,
        date_from: datetime,
        date_to: datetime,
        location_id: UUID | None,
    ) -> SalesSummary:
        self._validate_date_range(date_from, date_to)

        if location_id is not None:
            await self.inventory_service.resolve_location(location_id)

        count, total_amount, total_cost, total_profit = (
            await self.sale_repository.get_summary(
                date_from, date_to, location_id
            )
        )

        return SalesSummary(
            sales_count=count,
            total_amount=total_amount,
            total_cost=total_cost,
            total_profit=total_profit,
        )

    async def get_daily_sales_overview(
        self,
        date_from: datetime,
        date_to: datetime,
        location_id: UUID | None,
    ) -> list[DailySalesPoint]:
        self._validate_date_range(date_from, date_to)

        if location_id is not None:
            await self.inventory_service.resolve_location(location_id)

        rows = await self.sale_repository.get_daily_series(
            date_from, date_to, location_id
        )

        return [
            DailySalesPoint(
                date=day.date(),
                sales_count=count,
                revenue=revenue,
                cost=cost,
                profit=profit,
            )
            for day, count, revenue, cost, profit in rows
        ]

    async def get_top_products(
        self,
        date_from: datetime,
        date_to: datetime,
        location_id: UUID | None,
        limit: int,
        order_by: str = "revenue",
    ) -> list[TopSellingProduct]:
        self._validate_date_range(date_from, date_to)

        if order_by not in ("revenue", "quantity"):
            raise BadRequestException(
                "order_by must be 'revenue' or 'quantity'."
            )

        if location_id is not None:
            await self.inventory_service.resolve_location(location_id)

        rows = await self.sale_line_repository.get_top_products(
            date_from,
            date_to,
            location_id,
            limit,
            order_by == "quantity",
        )

        return [
            TopSellingProduct(
                product=ProductSummary.model_validate(product),
                quantity_sold=quantity_sold,
                revenue=revenue,
            )
            for product, quantity_sold, revenue in rows
        ]

    async def get_top_customers(
        self,
        date_from: datetime,
        date_to: datetime,
        location_id: UUID | None,
        limit: int,
    ) -> list[TopCustomer]:
        self._validate_date_range(date_from, date_to)

        if location_id is not None:
            await self.inventory_service.resolve_location(location_id)

        rows = await self.sale_repository.get_top_customers(
            date_from, date_to, location_id, limit
        )

        return [
            TopCustomer(
                customer=CustomerSummary.model_validate(customer),
                sales_count=count,
                revenue=revenue,
            )
            for customer, count, revenue in rows
        ]

    @staticmethod
    def _validate_date_range(
        date_from: datetime,
        date_to: datetime,
    ) -> None:
        if date_from >= date_to:
            raise BadRequestException(
                "date_from must be strictly before date_to."
            )
