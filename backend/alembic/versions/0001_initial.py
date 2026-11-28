"""initial schema (single-brand PRS): users, products, coas, coa_pages, api_keys,
coa_public_codes, app_settings

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-28
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# create_type=False + .create(checkfirst=True): a retried/partial migration must not
# fail on an existing enum type.
user_role = postgresql.ENUM("admin", "upload", "readonly", name="user_role", create_type=False)

UUID = postgresql.UUID(as_uuid=True)


def _ts(name: str):
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    bind = op.get_bind()
    user_role.create(bind, checkfirst=True)

    op.create_table(
        "users",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", user_role, nullable=False, server_default="readonly"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        _ts("created_at"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "products",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("product_name", sa.String(255), nullable=False),
        sa.Column("sku", sa.String(255), nullable=False),
        sa.Column("created_by", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        _ts("created_at"),
        _ts("updated_at"),
    )
    op.create_index("ix_products_product_name", "products", ["product_name"])
    op.create_index("ix_products_sku", "products", ["sku"], unique=True)
    # The public API matches SKUs case-insensitively.
    op.execute("CREATE INDEX ix_products_sku_lower ON products (lower(sku))")

    op.create_table(
        "coas",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("product_id", UUID, sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lot_batch", sa.String(255), nullable=True),
        sa.Column("analysis_date", sa.Date(), nullable=True),
        sa.Column("lab", sa.String(255), nullable=True),
        sa.Column("purity", sa.String(64), nullable=True),
        sa.Column("hidden_from_public", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("raw_url", sa.String(1024), nullable=True),
        sa.Column("watermarked_url", sa.String(1024), nullable=True),
        sa.Column("uploaded_by", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        _ts("created_at"),
        _ts("updated_at"),
    )
    op.create_index("ix_coas_product_id", "coas", ["product_id"])
    op.create_index("ix_coas_lot_batch", "coas", ["lot_batch"])
    op.create_index("ix_coas_lab", "coas", ["lab"])
    op.create_index("ix_coas_created_at", "coas", ["created_at"])

    op.create_table(
        "coa_pages",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("coa_id", UUID, sa.ForeignKey("coas.id", ondelete="CASCADE"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("raw_url", sa.String(1024), nullable=True),
        sa.Column("watermarked_url", sa.String(1024), nullable=True),
        _ts("created_at"),
        _ts("updated_at"),
        sa.CheckConstraint("position >= 1", name="ck_coa_pages_position_positive"),
    )
    # DEFERRABLE INITIALLY DEFERRED so a reorder can renumber row by row.
    op.execute(
        "ALTER TABLE coa_pages ADD CONSTRAINT uq_coa_pages_coa_position "
        "UNIQUE (coa_id, position) DEFERRABLE INITIALLY DEFERRED"
    )
    op.create_index("ix_coa_pages_raw_url", "coa_pages", ["raw_url"])

    op.create_table(
        "api_keys",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("label", sa.String(255), nullable=False),
        sa.Column("key_prefix", sa.String(32), nullable=False),
        sa.Column("key_hash", sa.String(64), nullable=False),
        sa.Column("allowed_origins", postgresql.ARRAY(sa.Text()), nullable=False, server_default="{}"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        _ts("created_at"),
    )
    op.create_index("ix_api_keys_key_prefix", "api_keys", ["key_prefix"])
    op.create_index("ix_api_keys_key_hash", "api_keys", ["key_hash"], unique=True)

    op.create_table(
        "coa_public_codes",
        sa.Column("code", sa.String(16), primary_key=True),
        # SET NULL, never CASCADE: a deleted COA's printed codes must read
        # "not currently available", not "unknown".
        sa.Column("coa_id", UUID, sa.ForeignKey("coas.id", ondelete="SET NULL"), nullable=True),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
        _ts("created_at"),
    )
    op.create_index("ix_coa_public_codes_coa_id", "coa_public_codes", ["coa_id"])
    op.create_index(
        "uq_coa_public_codes_primary", "coa_public_codes", ["coa_id"],
        unique=True, postgresql_where=sa.text("is_primary"),
    )

    op.create_table(
        "app_settings",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("value", sa.Text(), nullable=True),
        _ts("updated_at"),
    )


def downgrade() -> None:
    op.drop_table("app_settings")
    op.drop_table("coa_public_codes")
    op.drop_table("api_keys")
    op.drop_table("coa_pages")
    op.drop_table("coas")
    op.drop_table("products")
    op.drop_table("users")
    user_role.drop(op.get_bind(), checkfirst=True)
