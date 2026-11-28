"""User management routes (Admin only)."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import hash_password, require_admin
from ..database import get_db
from ..models import User, UserRole
from ..schemas import UserCreate, UserOut, UserUpdate
from ..serializers import user_to_out

router = APIRouter(prefix="/api/users", tags=["users"])

# There is no cap on the number of admins. There used to be one (5), which also
# blocked demoting or deleting an admin while the cap was reached — so at exactly
# 5 admins the roster was frozen: you could neither add nor remove one. The only
# admin invariant that remains is that the LAST active admin cannot be removed,
# because losing it locks everyone out of the app permanently.


def _count_active_admins(db: Session) -> int:
    return db.scalar(
        select(func.count())
        .select_from(User)
        .where(User.role == UserRole.admin, User.is_active.is_(True))
    )


@router.get("", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    users = db.scalars(select(User).order_by(User.created_at.desc())).all()
    return [user_to_out(u) for u in users]


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    current: User = Depends(require_admin),
):
    email = payload.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="A user with this email already exists")

    user = User(
        name=payload.name,
        email=email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        created_by=current.id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user_to_out(user)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: uuid.UUID,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    current: User = Depends(require_admin),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    is_demotion = payload.role is not None and payload.role != UserRole.admin
    is_deactivation = payload.is_active is False

    # The only remaining admin invariant: never remove the last ACTIVE admin,
    # which would lock everyone out. Promotion is unrestricted.
    #
    # `user.is_active` matters: an already-deactivated admin is not holding the
    # last slot, so demoting or reactivating them can't lock anyone out. Without
    # it, one active admin plus one deactivated admin makes the deactivated one
    # un-demotable for no reason.
    if user.role == UserRole.admin and user.is_active and (is_demotion or is_deactivation):
        if _count_active_admins(db) <= 1:
            raise HTTPException(
                status_code=400, detail="Cannot remove the last remaining admin"
            )

    if payload.name is not None and payload.name.strip():
        user.name = payload.name.strip()
    if payload.role is not None:
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.password:
        user.password_hash = hash_password(payload.password)

    db.commit()
    db.refresh(user)
    return user_to_out(user)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: uuid.UUID,
    db: Session = Depends(get_db),
    current: User = Depends(require_admin),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == current.id:
        raise HTTPException(status_code=400, detail="You cannot delete your own account")

    # Same reasoning as update_user: only an ACTIVE admin can be the last one.
    if user.role == UserRole.admin and user.is_active and _count_active_admins(db) <= 1:
        raise HTTPException(
            status_code=400, detail="Cannot delete the last remaining admin"
        )

    db.delete(user)
    db.commit()
