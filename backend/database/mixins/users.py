"""User and invitation database operations."""
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

logger = logging.getLogger(__name__)


class UserMixin:
    """User account + invitation management. Requires self._acquire()."""

    # --- Users ---

    async def count_users(self) -> int:
        """Count total users."""
        async with self._acquire() as conn:
            return await conn.fetchval("SELECT COUNT(*) FROM users")

    async def count_admins(self) -> int:
        """Count admins."""
        async with self._acquire() as conn:
            return await conn.fetchval("SELECT COUNT(*) FROM users WHERE role = 'admin'")

    async def create_user(
        self,
        username: str,
        password_hash: Optional[str],
        role: str,
        email: Optional[str] = None,
        sso_provider: Optional[str] = None,
        sso_sub: Optional[str] = None,
        must_change_password: bool = False,
    ) -> dict:
        """Insert a new user. Returns {id, username, email, role, created_at}."""
        async with self._acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO users (username, password_hash, email, role, sso_provider, sso_sub, must_change_password)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                RETURNING id, username, email, role, sso_provider, sso_sub, must_change_password, created_at, updated_at
                """,
                username,
                password_hash,
                email,
                role,
                sso_provider,
                sso_sub,
                must_change_password,
            )
            return _user_row_to_dict(row)

    async def get_user_by_id(self, user_id: int) -> Optional[dict]:
        async with self._acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT id, username, email, role, password_hash, sso_provider, sso_sub, must_change_password, created_at, updated_at
                FROM users WHERE id = $1
                """,
                user_id,
            )
            return _user_row_to_dict(row, include_hash=True) if row else None

    async def get_user_by_username(self, username: str) -> Optional[dict]:
        async with self._acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT id, username, email, role, password_hash, sso_provider, sso_sub, must_change_password, created_at, updated_at
                FROM users WHERE username = $1
                """,
                username,
            )
            return _user_row_to_dict(row, include_hash=True) if row else None

    async def get_user_by_email(self, email: str) -> Optional[dict]:
        async with self._acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT id, username, email, role, password_hash, sso_provider, sso_sub, must_change_password, created_at, updated_at
                FROM users WHERE LOWER(email) = LOWER($1)
                """,
                email.strip(),
            )
            return _user_row_to_dict(row, include_hash=True) if row else None

    async def get_user_by_sso(self, provider: str, sub: str) -> Optional[dict]:
        async with self._acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT id, username, email, role, password_hash, sso_provider, sso_sub, must_change_password, created_at, updated_at
                FROM users WHERE sso_provider = $1 AND sso_sub = $2
                """,
                provider,
                sub,
            )
            return _user_row_to_dict(row, include_hash=True) if row else None

    async def update_user_password(
        self, user_id: int, password_hash: str, must_change_password: bool = False
    ) -> Optional[dict]:
        async with self._acquire() as conn:
            row = await conn.fetchrow(
                """
                UPDATE users
                SET password_hash = $2, must_change_password = $3, updated_at = now()
                WHERE id = $1
                RETURNING id, username, email, role, sso_provider, sso_sub, must_change_password, created_at, updated_at
                """,
                user_id,
                password_hash,
                must_change_password,
            )
            return _user_row_to_dict(row) if row else None

    async def upsert_sso_user(
        self,
        username: str,
        email: Optional[str],
        provider: str,
        sub: str,
        role: Optional[str] = None,
    ) -> dict:
        """Find existing user by sso_provider/sso_sub, or email, or username.
        
        If found:
          - link SSO info if not linked
          - update role if specified (e.g. keycloak admin role mapped)
          - update email/updated_at
        If not found:
          - create new user with given role (defaults to 'admin' if 0 users exist, else 'member')
        """
        async with self._acquire() as conn:
            # 1. Lookup by SSO identity
            row = await conn.fetchrow(
                """
                SELECT id, username, email, role, password_hash, sso_provider, sso_sub, created_at, updated_at
                FROM users WHERE sso_provider = $1 AND sso_sub = $2
                """,
                provider,
                sub,
            )
            if row:
                user_id = row["id"]
                updates = ["sso_provider = $1", "sso_sub = $2", "updated_at = now()"]
                args = [provider, sub]
                if email and email.strip() != (row["email"] or ""):
                    args.append(email.strip())
                    updates.append(f"email = ${len(args)}")
                if role and role != row["role"]:
                    args.append(role)
                    updates.append(f"role = ${len(args)}")
                args.append(user_id)
                updated_row = await conn.fetchrow(
                    f"""
                    UPDATE users SET {', '.join(updates)}
                    WHERE id = ${len(args)}
                    RETURNING id, username, email, role, sso_provider, sso_sub, created_at, updated_at
                    """,
                    *args,
                )
                return _user_row_to_dict(updated_row)

            # 2. Lookup by email if email provided
            if email and email.strip():
                row = await conn.fetchrow(
                    """
                    SELECT id, username, email, role, password_hash, sso_provider, sso_sub, created_at, updated_at
                    FROM users WHERE LOWER(email) = LOWER($1)
                    """,
                    email.strip(),
                )
                if row:
                    user_id = row["id"]
                    updates = ["sso_provider = $1", "sso_sub = $2", "updated_at = now()"]
                    args = [provider, sub]
                    if role and role != row["role"]:
                        args.append(role)
                        updates.append(f"role = ${len(args)}")
                    args.append(user_id)
                    updated_row = await conn.fetchrow(
                        f"""
                        UPDATE users SET {', '.join(updates)}
                        WHERE id = ${len(args)}
                        RETURNING id, username, email, role, sso_provider, sso_sub, created_at, updated_at
                        """,
                        *args,
                    )
                    return _user_row_to_dict(updated_row)

            # 3. Lookup by username
            row = await conn.fetchrow(
                """
                SELECT id, username, email, role, password_hash, sso_provider, sso_sub, created_at, updated_at
                FROM users WHERE username = $1
                """,
                username.strip(),
            )
            if row:
                user_id = row["id"]
                updates = ["sso_provider = $1", "sso_sub = $2", "updated_at = now()"]
                args = [provider, sub]
                if email and email.strip() != (row["email"] or ""):
                    args.append(email.strip())
                    updates.append(f"email = ${len(args)}")
                if role and role != row["role"]:
                    args.append(role)
                    updates.append(f"role = ${len(args)}")
                args.append(user_id)
                updated_row = await conn.fetchrow(
                    f"""
                    UPDATE users SET {', '.join(updates)}
                    WHERE id = ${len(args)}
                    RETURNING id, username, email, role, sso_provider, sso_sub, created_at, updated_at
                    """,
                    *args,
                )
                return _user_row_to_dict(updated_row)

            # 4. User does not exist, create new
            # If total users count is 0, make first user admin
            total_users = await conn.fetchval("SELECT COUNT(*) FROM users")
            assigned_role = role or ("admin" if total_users == 0 else "member")
            if assigned_role not in ("admin", "member"):
                assigned_role = "member"

            # Check if username collision with another name: if taken, suffix with sso provider
            existing_name = await conn.fetchval(
                "SELECT id FROM users WHERE username = $1", username.strip()
            )
            final_username = username.strip()
            if existing_name:
                final_username = f"{final_username}_{sub[:6]}"

            new_row = await conn.fetchrow(
                """
                INSERT INTO users (username, password_hash, email, role, sso_provider, sso_sub)
                VALUES ($1, NULL, $2, $3, $4, $5)
                RETURNING id, username, email, role, sso_provider, sso_sub, created_at, updated_at
                """,
                final_username,
                email.strip() if email else None,
                assigned_role,
                provider,
                sub,
            )
            return _user_row_to_dict(new_row)

    async def list_users(self) -> list[dict]:
        async with self._acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT id, username, email, role, sso_provider, sso_sub, created_at, updated_at
                FROM users ORDER BY created_at ASC
                """
            )
            return [_user_row_to_dict(r) for r in rows]

    async def update_user_role(self, user_id: int, role: str) -> Optional[dict]:
        async with self._acquire() as conn:
            row = await conn.fetchrow(
                """
                UPDATE users
                SET role = $1, updated_at = now()
                WHERE id = $2
                RETURNING id, username, email, role, sso_provider, sso_sub, created_at, updated_at
                """,
                role,
                user_id,
            )
            return _user_row_to_dict(row) if row else None

    async def delete_user(self, user_id: int) -> bool:
        async with self._acquire() as conn:
            result = await conn.execute("DELETE FROM users WHERE id = $1", user_id)
            count = int(result.split()[-1]) if result else 0
            return count > 0

    # --- Invitations ---

    async def create_invitation(
        self,
        token: str,
        role: str,
        created_by: Optional[int],
        expires_in_hours: Optional[int] = 72,
    ) -> dict:
        """Insert a new invitation. Returns {id, token, role, expires_at, created_at}.

        Pass `expires_in_hours=None` for a permanent invitation (no expiry).
        Permanent invitations remain revocable via delete_invitation.
        """
        expires_at = (
            None
            if expires_in_hours is None
            else datetime.now(timezone.utc) + timedelta(hours=expires_in_hours)
        )
        async with self._acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO invitations (token, role, created_by, expires_at)
                VALUES ($1, $2, $3, $4)
                RETURNING id, token, role, created_by, expires_at, used_at, used_by, created_at
                """,
                token,
                role,
                created_by,
                expires_at,
            )
            return _invitation_row_to_dict(row)

    async def get_invitation_by_token(self, token: str) -> Optional[dict]:
        async with self._acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT id, token, role, created_by, expires_at, used_at, used_by, created_at
                FROM invitations WHERE token = $1
                """,
                token,
            )
            return _invitation_row_to_dict(row) if row else None

    async def get_invitation_by_id(self, invitation_id: int) -> Optional[dict]:
        async with self._acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT id, token, role, created_by, expires_at, used_at, used_by, created_at
                FROM invitations WHERE id = $1
                """,
                invitation_id,
            )
            return _invitation_row_to_dict(row) if row else None

    async def list_active_invitations(self) -> list[dict]:
        """List invitations that are not used and not expired.

        Permanent invitations (expires_at IS NULL) are included as long as they
        have not been consumed.
        """
        async with self._acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT id, token, role, created_by, expires_at, used_at, used_by, created_at
                FROM invitations
                WHERE used_at IS NULL AND (expires_at IS NULL OR expires_at > now())
                ORDER BY created_at DESC
                """
            )
            return [_invitation_row_to_dict(r) for r in rows]

    async def mark_invitation_used(self, invitation_id: int, used_by: int) -> bool:
        async with self._acquire() as conn:
            result = await conn.execute(
                """
                UPDATE invitations
                SET used_at = now(), used_by = $1
                WHERE id = $2 AND used_at IS NULL
                """,
                used_by,
                invitation_id,
            )
            count = int(result.split()[-1]) if result else 0
            return count > 0

    async def delete_invitation(self, invitation_id: int) -> bool:
        async with self._acquire() as conn:
            result = await conn.execute(
                "DELETE FROM invitations WHERE id = $1",
                invitation_id,
            )
            count = int(result.split()[-1]) if result else 0
            return count > 0


def _iso(value) -> Optional[str]:
    return value.isoformat() if isinstance(value, datetime) else value


def _user_row_to_dict(row, include_hash: bool = False) -> Optional[dict]:
    if row is None:
        return None
    d = {
        "id": row["id"],
        "username": row["username"],
        "email": row["email"],
        "role": row["role"],
        "sso_provider": row.get("sso_provider"),
        "sso_sub": row.get("sso_sub"),
        "must_change_password": bool(row.get("must_change_password", False)),
        "created_at": _iso(row["created_at"]),
        "updated_at": _iso(row["updated_at"]),
    }
    if include_hash:
        d["password_hash"] = row["password_hash"]
    return d


def _invitation_row_to_dict(row) -> Optional[dict]:
    if row is None:
        return None
    return {
        "id": row["id"],
        "token": row["token"],
        "role": row["role"],
        "created_by": row["created_by"],
        "expires_at": _iso(row["expires_at"]),
        "used_at": _iso(row["used_at"]),
        "used_by": row["used_by"],
        "created_at": _iso(row["created_at"]),
    }
