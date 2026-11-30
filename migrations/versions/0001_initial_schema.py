"""Initial schema for FlaskShopper (Customer, Product, Cart, Order)

Revision ID: 0001_initial_schema
Revises: 
Create Date: 2026-11-30 22:28:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0001_initial_schema'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'customer',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('email', sa.String(length=100), nullable=True),
        sa.Column('username', sa.String(length=100), nullable=True),
        sa.Column('password_hash', sa.String(length=256), nullable=True),
        sa.Column('date_joined', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('email'),
    )

    op.create_table(
        'product',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('product_name', sa.String(length=255), nullable=False),
        sa.Column('current_price', sa.Float(), nullable=False),
        sa.Column('previous_price', sa.Float(), nullable=False),
        sa.Column('in_stock', sa.Integer(), nullable=False),
        sa.Column('product_picture', sa.String(length=1000), nullable=False),
        sa.Column('flash_sale', sa.Boolean(), nullable=True),
        sa.Column('date_added', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )

    op.create_table(
        'cart',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('customer_link', sa.Integer(), nullable=False),
        sa.Column('product_link', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['customer_link'], ['customer.id']),
        sa.ForeignKeyConstraint(['product_link'], ['product.id']),
        sa.PrimaryKeyConstraint('id'),
    )

    op.create_table(
        'order',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('price', sa.Float(), nullable=False),
        sa.Column('status', sa.String(length=100), nullable=False),
        sa.Column('payment_id', sa.String(length=1000), nullable=False),
        sa.Column('customer_link', sa.Integer(), nullable=False),
        sa.Column('product_link', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['customer_link'], ['customer.id']),
        sa.ForeignKeyConstraint(['product_link'], ['product.id']),
        sa.PrimaryKeyConstraint('id'),
    )


def downgrade():
    op.drop_table('order')
    op.drop_table('cart')
    op.drop_table('product')
    op.drop_table('customer')
