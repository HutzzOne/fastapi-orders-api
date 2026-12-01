"""add user_id to order_items

Revision ID: 1ef9b84ae5b3
Revises: e0ff4ad74b7c
Create Date: 2026-12-01 09:25:36.360850

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1ef9b84ae5b3'
down_revision: Union[str, Sequence[str], None] = 'e0ff4ad74b7c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('order_items') as batch_op:
        batch_op.add_column(sa.Column('user_id', sa.Integer(), nullable=False))
        batch_op.create_foreign_key('fk_order_items_user_id_users', 'users', ['user_id'], ['id'])
        batch_op.create_foreign_key('fk_order_items_order_id_orders', 'orders', ['order_id'], ['id'])
    with op.batch_alter_table('orders') as batch_op:
        batch_op.create_foreign_key('fk_orders_user_id_users', 'users', ['user_id'], ['id'])


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('orders') as batch_op:
        batch_op.drop_constraint('fk_orders_user_id_users', type_='foreignkey')
    with op.batch_alter_table('order_items') as batch_op:
        batch_op.drop_constraint('fk_order_items_order_id_orders', type_='foreignkey')
        batch_op.drop_constraint('fk_order_items_user_id_users', type_='foreignkey')
        batch_op.drop_column('user_id')
