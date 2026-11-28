"""Pydantic request/response schemas (admin API)."""
import uuid
from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from .models import UserRole


# ---------- Auth ----------
class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


# ---------- Users ----------
class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: UserRole


class UserUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=255)
    role: Optional[UserRole] = None
    is_active: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=8, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    email: EmailStr
    role: UserRole
    is_active: bool
    created_by: Optional[uuid.UUID] = None
    created_by_name: Optional[str] = None
    created_at: datetime


# ---------- Products ----------
class ProductCreate(BaseModel):
    product_name: str = Field(min_length=1, max_length=255)
    sku: str = Field(min_length=1, max_length=255)


class ProductUpdate(BaseModel):
    product_name: Optional[str] = Field(default=None, max_length=255)
    sku: Optional[str] = Field(default=None, max_length=255)


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_name: str
    sku: str
    coa_count: int = 0
    latest_analysis_date: Optional[date] = None
    created_by: Optional[uuid.UUID] = None
    created_by_name: Optional[str] = None
    created_at: datetime
    updated_at: datetime


# ---------- COAs ----------
class COAExtractedFields(BaseModel):
    lot_batch: Optional[str] = None
    analysis_date: Optional[str] = None
    lab: Optional[str] = None
    product_name: Optional[str] = None
    purity: Optional[str] = None


class COAInspectResponse(BaseModel):
    is_pdf: bool
    page_count: int


class COAUploadResponse(BaseModel):
    """Returned after ONE page is processed, before the COA is saved."""
    raw_url: str
    watermarked_url: str
    page: int = 1
    page_count: int
    extracted: COAExtractedFields
    ocr_succeeded: bool


class COAPageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    position: int
    raw_url: Optional[str] = None
    watermarked_url: Optional[str] = None


class COAPageItem(BaseModel):
    """One page of a COA being written. List order IS page order."""
    raw_url: str = Field(min_length=1, max_length=1024)
    watermarked_url: str = Field(min_length=1, max_length=1024)


class COAPagesAppend(BaseModel):
    pages: list[COAPageItem] = Field(min_length=1, max_length=50)


class COAPagesReorder(BaseModel):
    """Must be a total permutation of the COA's current page ids."""
    page_ids: list[uuid.UUID] = Field(min_length=1)


class COAItem(BaseModel):
    product_id: uuid.UUID
    pages: list[COAPageItem] = Field(min_length=1, max_length=50)
    lot_batch: Optional[str] = Field(default=None, max_length=255)
    analysis_date: Optional[date] = None
    lab: Optional[str] = Field(default=None, max_length=255)
    purity: Optional[str] = Field(default=None, max_length=64)
    hidden_from_public: bool = False

    @model_validator(mode="after")
    def _strip(self):
        for f in ("lot_batch", "lab", "purity"):
            v = getattr(self, f)
            if isinstance(v, str):
                setattr(self, f, v.strip() or None)
        return self


class COABatchCreate(BaseModel):
    items: list[COAItem] = Field(min_length=1)
    overwrite: bool = False


class COAConflict(BaseModel):
    product_id: uuid.UUID
    product_name: Optional[str] = None
    lot_batch: Optional[str] = None


class COAUpdate(BaseModel):
    product_id: Optional[uuid.UUID] = None
    lot_batch: Optional[str] = None
    analysis_date: Optional[date] = None
    lab: Optional[str] = None
    purity: Optional[str] = None


class COAVisibilityUpdate(BaseModel):
    """Explicit value, not a toggle, so two people can't flip it back and forth."""
    hidden_from_public: bool


class COAOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    product_name: Optional[str] = None
    sku: Optional[str] = None
    lot_batch: Optional[str] = None
    analysis_date: Optional[date] = None
    lab: Optional[str] = None
    purity: Optional[str] = None
    hidden_from_public: bool = False
    public_code: Optional[str] = None
    # {PUBLIC_BASE_URL}/c/{code} — the same origin the QR encodes.
    public_url: Optional[str] = None
    retired_codes: list[str] = Field(default_factory=list)
    raw_url: Optional[str] = None
    watermarked_url: Optional[str] = None
    pages: list[COAPageOut] = Field(default_factory=list)
    page_count: int = 0
    uploaded_by: Optional[uuid.UUID] = None
    uploaded_by_name: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class PaginatedCOAs(BaseModel):
    items: list[COAOut]
    total: int
    page: int
    page_size: int


# ---------- API keys ----------
class ApiKeyCreate(BaseModel):
    label: str = Field(min_length=1, max_length=255)
    allowed_origins: list[str] = Field(default_factory=list, max_length=20)


class ApiKeyUpdate(BaseModel):
    label: Optional[str] = Field(default=None, max_length=255)
    is_active: Optional[bool] = None
    allowed_origins: Optional[list[str]] = Field(default=None, max_length=20)


class ApiKeyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    label: str
    key_prefix: str
    allowed_origins: list[str] = Field(default_factory=list)
    is_active: bool
    last_used_at: Optional[datetime] = None
    revoked_at: Optional[datetime] = None
    created_by_name: Optional[str] = None
    created_at: datetime


class ApiKeyCreated(ApiKeyOut):
    """Returned once, at creation. `key` is never persisted or shown again."""
    key: str


# ---------- Settings ----------
class WatermarkSettings(BaseModel):
    opacity: float = Field(ge=0.02, le=1.0)
    position: str = Field(pattern="^(center|top-left|top-right|bottom-left|bottom-right|tile)$")
    scale: float = Field(ge=0.05, le=1.0)


class WatermarkSettingsOut(WatermarkSettings):
    watermark_url: Optional[str] = None
    watermark_kind: Optional[str] = None  # "svg" | "png" | None (= bundled default)
    is_default: bool = True


# ---------- Stats ----------
class RecentCOA(BaseModel):
    id: uuid.UUID
    product_name: Optional[str] = None
    sku: Optional[str] = None
    lot_batch: Optional[str] = None
    watermarked_url: Optional[str] = None
    hidden_from_public: bool = False
    created_at: datetime


class ProductRef(BaseModel):
    id: uuid.UUID
    product_name: str
    sku: str


class StatsOut(BaseModel):
    total_coas: int
    published_coas: int
    hidden_coas: int
    total_products: int
    products_without_coa: int
    uploads_last_30_days: int
    labs: int
    recent: list[RecentCOA]
    missing: list[ProductRef]
    monthly: list[dict]


Token.model_rebuild()
