"""Admin-only API token (integration token) management routes."""

import hashlib
import logging
import secrets
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .auth import require_admin
from .deps import RouterDeps

logger = logging.getLogger(__name__)


class CreateTokenRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    permission: str = Field("read", description="One of 'read', 'write'")
    expires_at: Optional[str] = Field(
        None,
        description="Optional ISO-8601 date/datetime (e.g. '2027-01-31' or '2027-01-31T23:59:59Z'). Null = no expiration.",
    )


def _parse_expires_at(raw: Optional[str]) -> Optional[datetime]:
    if not raw or not raw.strip():
        return None
    val = raw.strip()
    try:
        # Support plain YYYY-MM-DD (end of day UTC) or full ISO datetime
        if len(val) == 10 and val[4] == "-" and val[7] == "-":
            dt = datetime.fromisoformat(val + "T23:59:59+00:00")
        else:
            dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid expires_at date format (expected YYYY-MM-DD or ISO-8601)")


def create_tokens_router(deps: RouterDeps) -> APIRouter:
    """Admin-only API token CRUD routes."""
    router = APIRouter(dependencies=[Depends(require_admin)])
    db = deps.db

    @router.get("/admin/tokens")
    async def list_tokens():
        keys = await db.list_api_keys()
        return [
            {
                "id": k["id"],
                "name": k["name"],
                "key_prefix": k.get("key_prefix"),
                "permission": "write" if k["role"] == "write" else "read",
                "expires_at": k.get("expires_at"),
                "last_used_at": k.get("last_used_at"),
                "created_at": k.get("created_at"),
                "is_expired": k.get("is_expired", False),
            }
            for k in keys
        ]

    @router.post("/admin/tokens", status_code=201)
    async def create_token(body: CreateTokenRequest):
        permission = body.permission.strip().lower()
        if permission not in ("read", "write"):
            raise HTTPException(status_code=400, detail="Permission must be 'read' or 'write'")

        expires_at = _parse_expires_at(body.expires_at)
        if expires_at and expires_at <= datetime.now(timezone.utc):
            raise HTTPException(status_code=400, detail="Expiration date must be in the future")

        raw_token = f"kure_{secrets.token_urlsafe(32)}"
        key_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        key_prefix = raw_token[:13]

        created = await db.create_api_key(
            name=body.name.strip(),
            key_hash=key_hash,
            role=permission,
            key_prefix=key_prefix,
            expires_at=expires_at,
        )
        return {
            "id": created["id"],
            "name": created["name"],
            "key_prefix": created.get("key_prefix"),
            "permission": permission,
            "expires_at": created.get("expires_at"),
            "created_at": created.get("created_at"),
            "token": raw_token,
        }

    @router.delete("/admin/tokens/{token_id}")
    async def revoke_token(token_id: int):
        revoked = await db.revoke_api_key(token_id)
        if not revoked:
            raise HTTPException(status_code=404, detail="API token not found")
        return {"message": "API token revoked"}

    return router
