"""seed default walk-in customer

Revision ID: a3c1d9e5f7b2
Revises: 889315747bcb
Create Date: 2026-11-30 12:00:00.000000

Una instalacion nueva no tenia ningun cliente por defecto, asi que una
venta sin `customer_id` siempre fallaba con 400 hasta que alguien creara
y marcara uno a mano. Esta migracion deja listo el cliente generico
"Consumidor Final" marcado como default.

Solo actua si NO existe ya un cliente activo por defecto: una instalacion
que ya configuro el suyo no se toca. Si existe un cliente activo llamado
exactamente "Consumidor Final" se reutiliza (se marca como default) en vez
de crear un duplicado.
"""
from typing import Sequence, Union
import uuid

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a3c1d9e5f7b2'
down_revision: Union[str, Sequence[str], None] = '889315747bcb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


CUSTOMER_NAME = 'Consumidor Final'
# Marca la fila creada por esta migracion, para que el downgrade borre solo
# esa y nunca un cliente con el mismo nombre creado por un usuario.
SEED_NOTE = 'Cliente generico creado automaticamente por el sistema.'


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()

    existing_default = bind.execute(
        sa.text(
            "SELECT id FROM customer "
            "WHERE is_default_customer IS TRUE AND is_active IS TRUE"
        )
    ).scalar_one_or_none()

    if existing_default is not None:
        return

    existing_walk_in = bind.execute(
        sa.text(
            "SELECT id FROM customer "
            "WHERE name = :name AND is_active IS TRUE "
            "ORDER BY created_at LIMIT 1"
        ).bindparams(name=CUSTOMER_NAME)
    ).scalar_one_or_none()

    if existing_walk_in is not None:
        bind.execute(
            sa.text(
                "UPDATE customer SET is_default_customer = TRUE "
                "WHERE id = :id"
            ).bindparams(id=existing_walk_in)
        )
        return

    bind.execute(
        sa.text(
            "INSERT INTO customer "
            "(id, name, notes, is_active, is_default_customer) "
            "VALUES (:id, :name, :notes, TRUE, TRUE)"
        ).bindparams(
            id=uuid.uuid4(),
            name=CUSTOMER_NAME,
            notes=SEED_NOTE,
        )
    )


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()

    seeded_id = bind.execute(
        sa.text(
            "SELECT id FROM customer WHERE name = :name AND notes = :notes"
        ).bindparams(name=CUSTOMER_NAME, notes=SEED_NOTE)
    ).scalar_one_or_none()

    if seeded_id is None:
        return

    sales = bind.execute(
        sa.text(
            "SELECT count(*) FROM sale WHERE customer_id = :id"
        ).bindparams(id=seeded_id)
    ).scalar_one()

    if sales > 0:
        raise RuntimeError(
            f"Cannot downgrade: {sales} sale(s) reference the seeded "
            f"'{CUSTOMER_NAME}' customer. Reassign or remove those sales "
            "before downgrading this migration."
        )

    bind.execute(
        sa.text("DELETE FROM customer WHERE id = :id").bindparams(
            id=seeded_id
        )
    )
