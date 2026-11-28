"""SQLAlchemy ORM models: users, products, COAs, pages, API keys, public codes, settings."""
import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class UserRole(str, enum.Enum):
    admin = "admin"
    upload = "upload"
    readonly = "readonly"


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role"), nullable=False, default=UserRole.readonly
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    creator = relationship("User", remote_side=[id], foreign_keys=[created_by])


class Product(Base):
    __tablename__ = "products"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    # Globally unique (single brand). Matched case-insensitively by the public API.
    sku: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    creator = relationship("User", foreign_keys=[created_by])
    coas = relationship("COA", back_populates="product", cascade="all, delete-orphan")


class COA(Base):
    __tablename__ = "coas"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lot_batch: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    analysis_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    lab: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    # Optional extra metadata (AI-extracted, editable). Admin/public-page only —
    # NOT part of the frozen storefront API shape.
    purity: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Publication state, not deletion: only the public surfaces filter it out.
    # The duplicate-lot check and storage refcount must keep counting it.
    hidden_from_public: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Denormalized "cover" = page 1 of `pages`, kept in sync by the router.
    raw_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    watermarked_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    product = relationship("Product", back_populates="coas")
    uploader = relationship("User", foreign_keys=[uploaded_by])
    pages = relationship(
        "COAPage",
        back_populates="coa",
        cascade="all, delete-orphan",
        order_by="COAPage.position",
        lazy="selectin",
        passive_deletes=True,
    )
    # DO NOT add delete-orphan here. coa_public_codes.coa_id is ON DELETE SET NULL
    # so a deleted COA's printed codes read "not currently available" rather than
    # "unknown code". A cascade would make SQLAlchemy delete the rows itself.
    codes = relationship(
        "COAPublicCode",
        back_populates="coa",
        order_by="COAPublicCode.created_at",
        lazy="selectin",
        passive_deletes=True,
    )

    @property
    def public_code(self) -> str | None:
        for c in self.codes:
            if c.is_primary:
                return c.code
        return None


class COAPage(Base):
    """One ordered page of a COA."""

    __tablename__ = "coa_pages"
    __table_args__ = (
        # Deferrable so a reorder can renumber row by row inside one transaction.
        UniqueConstraint(
            "coa_id", "position", name="uq_coa_pages_coa_position",
            deferrable=True, initially="DEFERRED",
        ),
        CheckConstraint("position >= 1", name="ck_coa_pages_position_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    coa_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("coas.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    watermarked_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    coa = relationship("COA", back_populates="pages")


class ApiKey(Base):
    """A read-only inbound credential for the storefront (WooCommerce plugin).

    Only the sha256 is stored; the plaintext is shown once, at creation.
    """

    __tablename__ = "api_keys"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    allowed_origins: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, default=list, server_default="{}"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    creator = relationship("User", foreign_keys=[created_by])


class COAPublicCode(Base):
    """A short code resolving to a COA at /c/{CODE}, for QR codes on labels.

    A COA answers to MANY codes: on a duplicate-lot overwrite the replacement
    inherits every code of the old row, so already-printed labels keep resolving.

        coa_id   claimed_at   meaning                    page shows
        NULL     NULL         never claimed              "we don't recognise this"
        NULL     set          COA existed, was deleted   "not currently available"
        set      set          live                       the certificate

    Codes are never deleted and never re-assigned to an unrelated COA.
    """

    __tablename__ = "coa_public_codes"
    __table_args__ = (
        Index("uq_coa_public_codes_primary", "coa_id", unique=True, postgresql_where=text("is_primary")),
    )

    code: Mapped[str] = mapped_column(String(16), primary_key=True)
    coa_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("coas.id", ondelete="SET NULL"), nullable=True, index=True
    )
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    coa = relationship("COA", back_populates="codes")


class AppSetting(Base):
    """Key/value app settings (watermark file + look). Values are JSON-ish strings."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
