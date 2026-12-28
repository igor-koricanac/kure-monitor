import logging
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)


def _iso(val) -> Optional[str]:
    return val.isoformat() if isinstance(val, datetime) else val


class ApiKeyMixin:
    """API key / integration token management. Requires self._acquire()."""

    async def create_api_key(
        self,
        name: str,
        key_hash: str,
        role: str,
        key_prefix: Optional[str] = None,
        expires_at: Optional[datetime] = None,
    ) -> dict:
        """Insert a new API key (hashed) and return its metadata."""
        async with self._acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO api_keys (name, key_hash, key_prefix, role, expires_at)
                VALUES ($1, $2, $3, $4, $5)
                RETURNING id, name, key_prefix, role, expires_at, last_used_at, created_at
                """,
                name,
                key_hash,
                key_prefix,
                role,
                expires_at,
            )
            return {
                "id": row["id"],
                "name": row["name"],
                "key_prefix": row["key_prefix"],
                "role": row["role"],
                "expires_at": _iso(row["expires_at"]),
                "last_used_at": _iso(row["last_used_at"]),
                "created_at": _iso(row["created_at"]),
            }

    async def list_api_keys(self) -> list[dict]:
        """Return all non-revoked API keys (metadata only, no hash)."""
        now = datetime.now(timezone.utc)
        async with self._acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT id, name, key_prefix, role, expires_at, last_used_at, created_at
                FROM api_keys
                WHERE revoked_at IS NULL
                ORDER BY created_at DESC
                """
            )
            result = []
            for row in rows:
                exp = row["expires_at"]
                is_expired = bool(exp and exp <= now)
                result.append(
                    {
                        "id": row["id"],
                        "name": row["name"],
                        "key_prefix": row["key_prefix"],
                        "role": row["role"],
                        "expires_at": _iso(exp),
                        "last_used_at": _iso(row["last_used_at"]),
                        "created_at": _iso(row["created_at"]),
                        "is_expired": is_expired,
                    }
                )
            return result

    async def revoke_api_key(self, key_id: int) -> bool:
        """Revoke an API key by setting revoked_at. Returns True if a row was updated."""
        async with self._acquire() as conn:
            result = await conn.execute(
                """
                UPDATE api_keys
                SET revoked_at = CURRENT_TIMESTAMP
                WHERE id = $1 AND revoked_at IS NULL
                """,
                key_id,
            )
            count = int(result.split()[-1]) if result else 0
            return count > 0

    async def validate_api_key(self, key_hash: str) -> Optional[dict]:
        """Look up a key hash and return {id, name, role} if valid (non-revoked & non-expired), else None."""
        async with self._acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT id, name, role
                FROM api_keys
                WHERE key_hash = $1
                  AND revoked_at IS NULL
                  AND (expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP)
                """,
                key_hash,
            )
            if not row:
                return None
            await conn.execute(
                "UPDATE api_keys SET last_used_at = CURRENT_TIMESTAMP WHERE id = $1",
                row["id"],
            )
            return {"id": row["id"], "name": row["name"], "role": row["role"]}
