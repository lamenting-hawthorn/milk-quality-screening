"""API-key auth, roles and tenant scoping.

Roles
  device          a DCS device key: ingest + secretary-level actions for ITS society
  dcs_secretary   same scope as device (society-bound); key may also carry a device_id
  union_qa        read/review across all societies of ONE union
  lab             post lab results, read samples across ONE union
Every query goes through scoped()/get_scoped(); cross-tenant ids look like 404.
"""
from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import ApiKey, AuditLog

ROLES = ("device", "dcs_secretary", "union_qa", "lab")
SOCIETY_ROLES = ("device", "dcs_secretary")


def hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def generate_key(role: str) -> str:
    return f"dcs_{role}_{secrets.token_urlsafe(32)}"


@dataclass(frozen=True)
class Principal:
    key_id: str
    role: str
    union_id: str
    society_id: str | None
    device_id: str | None


def get_db(request: Request):
    db: Session = request.app.state.session_factory()
    try:
        yield db
    finally:
        db.close()


def current_principal(
    x_api_key: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> Principal:
    if not x_api_key:
        raise HTTPException(401, "Missing X-API-Key")
    key = db.scalar(select(ApiKey).where(ApiKey.key_hash == hash_key(x_api_key), ApiKey.active.is_(True)))
    if key is None:
        raise HTTPException(401, "Invalid API key")
    return Principal(key.id, key.role, key.union_id, key.society_id, key.device_id)


def require(*roles: str):
    def dep(p: Principal = Depends(current_principal)) -> Principal:
        if p.role not in roles:
            raise HTTPException(403, f"Role '{p.role}' may not do this")
        return p

    return dep


def scoped(stmt, model, p: Principal, society_id: str | None = None):
    """Add tenant predicates. Society-bound keys are pinned to their society and
    cannot widen it; union-level keys may narrow to one society of their union."""
    stmt = stmt.where(model.union_id == p.union_id)
    if p.society_id is not None:
        stmt = stmt.where(model.society_id == p.society_id)
    elif society_id is not None:
        stmt = stmt.where(model.society_id == society_id)
    return stmt


def get_scoped(db: Session, model, pk: str, p: Principal):
    obj = db.scalar(scoped(select(model).where(model.id == pk), model, p))
    if obj is None:
        raise HTTPException(404, "Not found")
    return obj


def audit(db: Session, p: Principal, action: str, entity_type: str, entity_id: str | None,
          society_id: str | None, detail: dict | None = None) -> None:
    db.add(AuditLog(
        union_id=p.union_id, society_id=society_id or p.society_id, actor_key_id=p.key_id,
        actor_role=p.role, action=action, entity_type=entity_type, entity_id=entity_id,
        detail=detail or {},
    ))
