"""Admin management of storefront API keys."""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from ..api_keys import generate_key
from ..auth import require_admin
from ..database import get_db
from ..models import ApiKey, User
from ..schemas import ApiKeyCreate, ApiKeyCreated, ApiKeyOut, ApiKeyUpdate
from ..serializers import api_key_to_out

router = APIRouter(prefix="/api/integrations/keys", tags=["integrations"])


def _normalize_origins(origins: list[str]) -> list[str]:
    return sorted({o.strip().rstrip("/") for o in origins if o and o.strip()})


@router.get("", response_model=list[ApiKeyOut])
def list_keys(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    keys = db.scalars(
        select(ApiKey)
        .options(joinedload(ApiKey.creator))
        .order_by(ApiKey.created_at.desc())
    ).all()
    return [api_key_to_out(k) for k in keys]


@router.post("", response_model=ApiKeyCreated, status_code=status.HTTP_201_CREATED)
def create_key(
    payload: ApiKeyCreate,
    db: Session = Depends(get_db),
    current: User = Depends(require_admin),
):
    """Mint a storefront key. The plaintext is returned HERE AND NOWHERE ELSE."""

    plaintext, prefix, digest = generate_key()
    key = ApiKey(
        label=payload.label.strip(),
        key_prefix=prefix,
        key_hash=digest,
        allowed_origins=_normalize_origins(payload.allowed_origins),
        is_active=True,
        created_by=current.id,
    )
    db.add(key)
    db.commit()
    db.refresh(key)
    return ApiKeyCreated(**api_key_to_out(key).model_dump(), key=plaintext)


@router.patch("/{key_id}", response_model=ApiKeyOut)
def update_key(
    key_id: uuid.UUID,
    payload: ApiKeyUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    key = db.get(ApiKey, key_id)
    if not key:
        raise HTTPException(status_code=404, detail="API key not found")

    if payload.label is not None and payload.label.strip():
        key.label = payload.label.strip()
    if payload.allowed_origins is not None:
        # ARRAY columns are not mutation-tracked — assign a new list, never append.
        key.allowed_origins = _normalize_origins(payload.allowed_origins)
    if payload.is_active is not None:
        key.is_active = payload.is_active
        # Keep the row after revocation so there is an audit trail of which key
        # was minted by whom, and when it was killed.
        key.revoked_at = None if payload.is_active else datetime.now(timezone.utc)

    db.commit()
    db.refresh(key)
    return api_key_to_out(key)


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_key(
    key_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    key = db.get(ApiKey, key_id)
    if not key:
        raise HTTPException(status_code=404, detail="API key not found")
    db.delete(key)
    db.commit()
