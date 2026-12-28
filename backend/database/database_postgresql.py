import asyncpg
import logging
import os
from datetime import datetime, timezone
from .database_base import DatabaseInterface
from .mixins import (
    PodFailureMixin,
    SecurityFindingMixin,
    AdviceFindingMixin,
    ExclusionMixin,
    NotificationMixin,
    LLMConfigMixin,
    ApiKeyMixin,
    FailureLogsMixin,
    UserMixin,
    LoginAttemptsMixin,
    ChatMixin,
    ChatOpsMixin,
    TeamMixin,
    AuditLogMixin,
)
from services.prometheus_metrics import DATABASE_QUERIES_TOTAL


logger = logging.getLogger(__name__)


class PostgreSQLDatabase(
    PodFailureMixin,
    SecurityFindingMixin,
    AdviceFindingMixin,
    ExclusionMixin,
    NotificationMixin,
    LLMConfigMixin,
    ApiKeyMixin,
    FailureLogsMixin,
    UserMixin,
    LoginAttemptsMixin,
    ChatMixin,
    ChatOpsMixin,
    TeamMixin,
    AuditLogMixin,
    DatabaseInterface,
):
    def __init__(self):
        self.pool = None
        self.connection_string = self._get_connection_string()

    def _normalize_timestamp(self, timestamp) -> datetime:
        """Convert timestamp to timezone-aware datetime object"""
        if isinstance(timestamp, datetime):
            if timestamp.tzinfo is None:
                return timestamp.replace(tzinfo=timezone.utc)
            return timestamp
        elif isinstance(timestamp, str):
            try:
                timestamp_str = timestamp.replace("Z", "+00:00")
                dt = datetime.fromisoformat(timestamp_str)
                return dt
            except ValueError:
                try:
                    dt = datetime.fromisoformat(timestamp)
                    return dt.replace(tzinfo=timezone.utc)
                except ValueError:
                    logger.warning(
                        f"Could not parse timestamp '{timestamp}', using current time"
                    )
                    return datetime.now(timezone.utc)
        else:
            logger.warning(
                f"Unknown timestamp type '{type(timestamp)}', using current time"
            )
            return datetime.now(timezone.utc)

    def _get_connection_string(self) -> str:
        """Get PostgreSQL connection string from DATABASE_URL environment variable"""
        database_url = os.getenv("DATABASE_URL")
        if not database_url:
            raise ValueError("DATABASE_URL environment variable is required")
        return database_url

    def _acquire(self):
        """Acquire a database connection and increment the query counter"""
        DATABASE_QUERIES_TOTAL.inc()
        return self.pool.acquire()

    async def init_database(self):
        """Initialize the PostgreSQL connection pool and create tables"""
        try:
            self.pool = await asyncpg.create_pool(
                self.connection_string, min_size=1, max_size=10, command_timeout=60
            )

            async with self._acquire() as conn:
                # Create pod_failures table
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS pod_failures (
                        id SERIAL PRIMARY KEY,
                        pod_name VARCHAR(255) NOT NULL,
                        namespace VARCHAR(255) NOT NULL,
                        node_name VARCHAR(255),
                        phase VARCHAR(50) NOT NULL,
                        creation_timestamp TIMESTAMPTZ NOT NULL,
                        failure_reason VARCHAR(255) NOT NULL,
                        failure_message TEXT,
                        container_statuses JSONB,
                        events JSONB,
                        logs TEXT,
                        manifest TEXT,
                        solution TEXT NOT NULL,
                        timestamp TIMESTAMPTZ NOT NULL,
                        dismissed BOOLEAN DEFAULT FALSE,
                        status VARCHAR(20) NOT NULL DEFAULT 'new',
                        resolved_at TIMESTAMPTZ,
                        resolution_note TEXT,
                        acknowledged_by VARCHAR(255),
                        created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
                    )
                """)

                # Migration: add status workflow columns if they don't exist
                status_col_exists = await conn.fetchval("""
                    SELECT EXISTS (
                        SELECT 1 FROM information_schema.columns
                        WHERE table_name = 'pod_failures' AND column_name = 'status'
                    )
                """)
                if not status_col_exists:
                    await conn.execute(
                        "ALTER TABLE pod_failures ADD COLUMN status VARCHAR(20) NOT NULL DEFAULT 'new'"
                    )
                    await conn.execute(
                        "ALTER TABLE pod_failures ADD COLUMN resolved_at TIMESTAMPTZ"
                    )
                    await conn.execute(
                        "ALTER TABLE pod_failures ADD COLUMN resolution_note TEXT"
                    )
                    await conn.execute(
                        "UPDATE pod_failures SET status = CASE WHEN dismissed = TRUE THEN 'ignored' ELSE 'new' END"
                    )
                    logger.info(
                        "Migrated pod_failures table: added status workflow columns"
                    )

                # Migration: add acknowledged_by column
                ack_by_exists = await conn.fetchval("""
                    SELECT EXISTS (
                        SELECT 1 FROM information_schema.columns
                        WHERE table_name = 'pod_failures' AND column_name = 'acknowledged_by'
                    )
                """)
                if not ack_by_exists:
                    await conn.execute(
                        "ALTER TABLE pod_failures ADD COLUMN acknowledged_by VARCHAR(255)"
                    )
                    logger.info("Migrated pod_failures table: added acknowledged_by column")

                # Migration: add log-aware troubleshoot columns if they don't exist
                troubleshoot_col_exists = await conn.fetchval("""
                    SELECT EXISTS (
                        SELECT 1 FROM information_schema.columns
                        WHERE table_name = 'pod_failures' AND column_name = 'troubleshoot_solution'
                    )
                """)
                if not troubleshoot_col_exists:
                    await conn.execute(
                        "ALTER TABLE pod_failures ADD COLUMN IF NOT EXISTS troubleshoot_solution TEXT"
                    )
                    await conn.execute(
                        "ALTER TABLE pod_failures ADD COLUMN IF NOT EXISTS troubleshoot_generated_at TIMESTAMPTZ"
                    )
                    logger.info(
                        "Migrated pod_failures table: added troubleshoot_solution columns"
                    )

                # Migration: add auto_solution_mode column tracking which solution
                # path (quick rule-based / quick LLM vs. log-aware LLM) was used
                # automatically at ingest time.
                await conn.execute(
                    "ALTER TABLE pod_failures ADD COLUMN IF NOT EXISTS "
                    "auto_solution_mode VARCHAR(16) NOT NULL DEFAULT 'quick'"
                )

                # Create pod_failure_logs table (captured previous-container logs
                # for CrashLoopBackOff / OOMKilled failures, gzipped bytes in BYTEA)
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS pod_failure_logs (
                        id SERIAL PRIMARY KEY,
                        pod_failure_id INTEGER NOT NULL REFERENCES pod_failures(id) ON DELETE CASCADE,
                        container_name VARCHAR(255) NOT NULL,
                        logs_gzip BYTEA NOT NULL,
                        raw_size_bytes INTEGER NOT NULL,
                        line_count INTEGER NOT NULL,
                        truncated BOOLEAN NOT NULL DEFAULT FALSE,
                        source VARCHAR(16) NOT NULL,
                        captured_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE (pod_failure_id, container_name, source)
                    )
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_pod_failure_logs_failure_id
                    ON pod_failure_logs(pod_failure_id)
                """)

                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_pod_failures_pod_namespace
                    ON pod_failures(pod_name, namespace)
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_pod_failures_status
                    ON pod_failures(status)
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_pod_failures_created_at
                    ON pod_failures(created_at)
                """)

                # Create chat_history table
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS chat_history (
                        id SERIAL PRIMARY KEY,
                        pod_name VARCHAR(255),
                        namespace VARCHAR(255),
                        user_id VARCHAR(255) DEFAULT 'admin',
                        role VARCHAR(50) NOT NULL,
                        text TEXT NOT NULL,
                        created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                # Migration for existing tables
                await conn.execute("""
                    ALTER TABLE chat_history ADD COLUMN IF NOT EXISTS user_id VARCHAR(255) DEFAULT 'admin';
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_chat_history_pod_ns
                    ON chat_history(pod_name, namespace)
                """)

                # Create security_findings table
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS security_findings (
                        id SERIAL PRIMARY KEY,
                        resource_type VARCHAR(255) NOT NULL,
                        resource_name VARCHAR(255) NOT NULL,
                        namespace VARCHAR(255) NOT NULL,
                        severity VARCHAR(50) NOT NULL,
                        category VARCHAR(255) NOT NULL,
                        title VARCHAR(500) NOT NULL,
                        description TEXT NOT NULL,
                        remediation TEXT NOT NULL,
                        timestamp TIMESTAMPTZ NOT NULL,
                        dismissed BOOLEAN DEFAULT FALSE,
                        manifest TEXT DEFAULT '',
                        created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
                    )
                """)

                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_security_findings_resource
                    ON security_findings(resource_name, namespace)
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_security_findings_severity
                    ON security_findings(severity)
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_security_findings_dismissed
                    ON security_findings(dismissed)
                """)

                # Migration: add manifest column if it doesn't exist
                manifest_col_exists = await conn.fetchval("""
                    SELECT EXISTS (
                        SELECT 1 FROM information_schema.columns
                        WHERE table_name = 'security_findings' AND column_name = 'manifest'
                    )
                """)
                if not manifest_col_exists:
                    await conn.execute(
                        "ALTER TABLE security_findings ADD COLUMN manifest TEXT DEFAULT ''"
                    )
                    logger.info(
                        "Migrated security_findings table: added manifest column"
                    )

                # Create advice_findings table (AI Advice subsystem).
                # Structured evidence is stored as JSONB so detectors can put
                # arbitrary nested data without per-detector migrations.
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS advice_findings (
                        id SERIAL PRIMARY KEY,
                        detector_id TEXT NOT NULL,
                        severity TEXT NOT NULL,
                        category TEXT NOT NULL,
                        title TEXT NOT NULL,
                        summary TEXT NOT NULL,
                        resource_kind TEXT NOT NULL,
                        resource_name TEXT NOT NULL,
                        namespace TEXT NOT NULL,
                        evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
                        recommended_change TEXT NOT NULL,
                        confidence REAL NOT NULL,
                        explanation TEXT,
                        dismissed BOOLEAN NOT NULL DEFAULT FALSE,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    )
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_advice_findings_resource
                    ON advice_findings(namespace, resource_name)
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_advice_findings_severity
                    ON advice_findings(severity)
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_advice_findings_dismissed
                    ON advice_findings(dismissed)
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_advice_findings_key
                    ON advice_findings(detector_id, namespace, resource_kind, resource_name)
                """)

                # Create excluded_namespaces table
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS excluded_namespaces (
                        id SERIAL PRIMARY KEY,
                        namespace VARCHAR(255) NOT NULL UNIQUE,
                        created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_excluded_namespaces_namespace
                    ON excluded_namespaces(namespace)
                """)

                # Create excluded_pods table
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS excluded_pods (
                        id SERIAL PRIMARY KEY,
                        pod_name VARCHAR(255) NOT NULL UNIQUE,
                        created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_excluded_pods_pod_name
                    ON excluded_pods(pod_name)
                """)

                # Create excluded_rules table
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS excluded_rules (
                        id SERIAL PRIMARY KEY,
                        rule_title VARCHAR(500) NOT NULL,
                        namespace VARCHAR(255) NOT NULL DEFAULT '',
                        created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(rule_title, namespace)
                    )
                """)

                # Migration: add namespace column if it doesn't exist
                col_exists = await conn.fetchval("""
                    SELECT EXISTS (
                        SELECT 1 FROM information_schema.columns
                        WHERE table_name = 'excluded_rules' AND column_name = 'namespace'
                    )
                """)
                if not col_exists:
                    await conn.execute(
                        "ALTER TABLE excluded_rules ADD COLUMN namespace VARCHAR(255) NOT NULL DEFAULT ''"
                    )
                    await conn.execute(
                        "ALTER TABLE excluded_rules DROP CONSTRAINT IF EXISTS excluded_rules_rule_title_key"
                    )
                    await conn.execute(
                        "ALTER TABLE excluded_rules ADD CONSTRAINT excluded_rules_rule_title_namespace_key UNIQUE (rule_title, namespace)"
                    )
                    logger.info("Migrated excluded_rules table: added namespace column")

                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_excluded_rules_rule_title_namespace
                    ON excluded_rules(rule_title, namespace)
                """)

                # Create trusted_registries table
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS trusted_registries (
                        id SERIAL PRIMARY KEY,
                        registry VARCHAR(255) NOT NULL UNIQUE,
                        created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_trusted_registries_registry
                    ON trusted_registries(registry)
                """)

                # Create notification_settings table
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS notification_settings (
                        id SERIAL PRIMARY KEY,
                        provider VARCHAR(50) NOT NULL UNIQUE,
                        enabled BOOLEAN DEFAULT FALSE,
                        config JSONB NOT NULL,
                        created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_notification_settings_provider
                    ON notification_settings(provider)
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_notification_settings_enabled
                    ON notification_settings(enabled)
                """)

                # Create llm_config table (legacy single-provider)
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS llm_config (
                        id SERIAL PRIMARY KEY,
                        provider VARCHAR(50) NOT NULL,
                        api_key_encrypted VARCHAR(1000) NOT NULL,
                        model VARCHAR(100),
                        base_url VARCHAR(500),
                        created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
                    )
                """)

                # Create llm_configs table (multi-provider support)
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS llm_configs (
                        id SERIAL PRIMARY KEY,
                        name VARCHAR(100) NOT NULL,
                        provider VARCHAR(50) NOT NULL,
                        api_key_encrypted VARCHAR(1000) NOT NULL,
                        model VARCHAR(100),
                        base_url VARCHAR(500),
                        reasoning_effort VARCHAR(32),
                        proxy_url VARCHAR(500),
                        tls_verify BOOLEAN NOT NULL DEFAULT TRUE,
                        is_default BOOLEAN NOT NULL DEFAULT FALSE,
                        is_active BOOLEAN NOT NULL DEFAULT TRUE,
                        priority INT NOT NULL DEFAULT 0,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_llm_configs_default
                    ON llm_configs(is_default)
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_llm_configs_active
                    ON llm_configs(is_active)
                """)

                await conn.execute("""
                    ALTER TABLE llm_configs
                    ADD COLUMN IF NOT EXISTS reasoning_effort VARCHAR(32)
                """)
                await conn.execute("""
                    ALTER TABLE llm_configs
                    ADD COLUMN IF NOT EXISTS proxy_url VARCHAR(500)
                """)
                await conn.execute("""
                    ALTER TABLE llm_configs
                    ADD COLUMN IF NOT EXISTS tls_verify BOOLEAN NOT NULL DEFAULT TRUE
                """)

                # Migration: if legacy llm_config has a row and llm_configs is empty, migrate it
                legacy_count = await conn.fetchval("SELECT COUNT(*) FROM llm_config")
                new_count = await conn.fetchval("SELECT COUNT(*) FROM llm_configs")
                if legacy_count > 0 and new_count == 0:
                    await conn.execute("""
                        INSERT INTO llm_configs (name, provider, api_key_encrypted, model, base_url, is_default, is_active, created_at, updated_at)
                        SELECT
                            INITCAP(provider) || ' (Default)',
                            provider,
                            api_key_encrypted,
                            model,
                            base_url,
                            TRUE,
                            TRUE,
                            created_at,
                            updated_at
                        FROM llm_config
                        LIMIT 1
                    """)
                    logger.info("Migrated legacy llm_config row to llm_configs table")

                # Migration: add base_url column to legacy table if it doesn't exist
                base_url_col_exists = await conn.fetchval("""
                    SELECT EXISTS (
                        SELECT 1 FROM information_schema.columns
                        WHERE table_name = 'llm_config' AND column_name = 'base_url'
                    )
                """)
                if not base_url_col_exists:
                    await conn.execute(
                        "ALTER TABLE llm_config ADD COLUMN base_url VARCHAR(500)"
                    )
                    logger.info("Migrated llm_config table: added base_url column")

                # Create app_settings table
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS app_settings (
                        key VARCHAR(255) PRIMARY KEY,
                        value TEXT NOT NULL,
                        updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
                    )
                """)

                # Create api_keys table
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS api_keys (
                        id SERIAL PRIMARY KEY,
                        name VARCHAR(255) NOT NULL,
                        key_hash VARCHAR(64) NOT NULL UNIQUE,
                        key_prefix VARCHAR(24),
                        role VARCHAR(20) NOT NULL DEFAULT 'read',
                        expires_at TIMESTAMPTZ,
                        last_used_at TIMESTAMPTZ,
                        created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
                        revoked_at TIMESTAMPTZ
                    )
                """)
                await conn.execute("""
                    ALTER TABLE api_keys ADD COLUMN IF NOT EXISTS key_prefix VARCHAR(24)
                """)
                await conn.execute("""
                    ALTER TABLE api_keys ADD COLUMN IF NOT EXISTS expires_at TIMESTAMPTZ
                """)
                await conn.execute("""
                    ALTER TABLE api_keys ADD COLUMN IF NOT EXISTS last_used_at TIMESTAMPTZ
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_api_keys_key_hash
                    ON api_keys(key_hash)
                """)

                # Create users table (user accounts with role-based access)
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS users (
                        id SERIAL PRIMARY KEY,
                        username VARCHAR(64) UNIQUE NOT NULL,
                        password_hash VARCHAR(255),
                        email VARCHAR(255),
                        role VARCHAR(16) NOT NULL CHECK (role IN ('admin', 'member')),
                        sso_provider VARCHAR(32),
                        sso_sub VARCHAR(255),
                        must_change_password BOOLEAN NOT NULL DEFAULT FALSE,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
                    )
                """)
                await conn.execute("""
                    ALTER TABLE users ADD COLUMN IF NOT EXISTS must_change_password BOOLEAN NOT NULL DEFAULT FALSE
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_users_username ON users(username)
                """)

                # Create invitations table.
                # expires_at NULL means a permanent (non-expiring) invitation.
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS invitations (
                        id SERIAL PRIMARY KEY,
                        token VARCHAR(64) UNIQUE NOT NULL,
                        role VARCHAR(16) NOT NULL CHECK (role IN ('admin', 'member')),
                        created_by INT REFERENCES users(id) ON DELETE SET NULL,
                        expires_at TIMESTAMPTZ,
                        used_at TIMESTAMPTZ,
                        used_by INT REFERENCES users(id) ON DELETE SET NULL,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
                    )
                """)
                # Migration for clusters created before permanent invitations existed:
                # drop the NOT NULL constraint on expires_at (idempotent, no-op if already dropped).
                await conn.execute("""
                    ALTER TABLE invitations ALTER COLUMN expires_at DROP NOT NULL
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_invitations_token ON invitations(token)
                """)

                # Migration for SSO / Keycloak:
                # 1. Allow password_hash to be NULL for SSO-only accounts
                # 2. Add sso_provider and sso_sub columns
                await conn.execute("""
                    ALTER TABLE users ALTER COLUMN password_hash DROP NOT NULL
                """)
                await conn.execute("""
                    ALTER TABLE users ADD COLUMN IF NOT EXISTS sso_provider VARCHAR(32)
                """)
                await conn.execute("""
                    ALTER TABLE users ADD COLUMN IF NOT EXISTS sso_sub VARCHAR(255)
                """)
                await conn.execute("""
                    CREATE UNIQUE INDEX IF NOT EXISTS idx_users_sso ON users(sso_provider, sso_sub)
                    WHERE sso_provider IS NOT NULL AND sso_sub IS NOT NULL
                """)

                # Migration: consolidate 3-role system ('admin','write','read')
                # into a 2-role system ('admin','member'). Existing 'read' and
                # 'write' users (and pending invitations) are promoted to
                # 'member'. Idempotent: dropping the (potentially old) CHECK
                # constraint, running the UPDATE, and re-adding the new CHECK
                # constraint all use DROP IF EXISTS / DROP-then-ADD so reruns
                # against an already-migrated DB are no-ops.
                await conn.execute("""
                    ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check
                """)
                await conn.execute("""
                    UPDATE users SET role = 'member' WHERE role IN ('read', 'write')
                """)
                await conn.execute("""
                    ALTER TABLE users ADD CONSTRAINT users_role_check
                    CHECK (role IN ('admin', 'member'))
                """)
                await conn.execute("""
                    ALTER TABLE invitations DROP CONSTRAINT IF EXISTS invitations_role_check
                """)
                await conn.execute("""
                    UPDATE invitations SET role = 'member' WHERE role IN ('read', 'write')
                """)
                await conn.execute("""
                    ALTER TABLE invitations ADD CONSTRAINT invitations_role_check
                    CHECK (role IN ('admin', 'member'))
                """)

                # Login rate-limit state shared across backend replicas.
                # One row per client IP; cleaned up after the cooldown window
                # by `cleanup_old_login_attempts` (helper, not auto-wired).
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS login_attempts (
                        ip TEXT PRIMARY KEY,
                        count INTEGER NOT NULL DEFAULT 0,
                        first_attempt_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        last_attempt_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    )
                """)

                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS chatops_messages (
                        id SERIAL PRIMARY KEY,
                        pod_failure_id INTEGER NOT NULL REFERENCES pod_failures(id) ON DELETE CASCADE,
                        provider TEXT NOT NULL,
                        channel_id TEXT NOT NULL,
                        message_id TEXT NOT NULL,
                        created_at TIMESTAMPTZ DEFAULT NOW()
                    )
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_chatops_pod_failure 
                    ON chatops_messages(pod_failure_id)
                """)

                # Create teams table
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS teams (
                        id SERIAL PRIMARY KEY,
                        name VARCHAR(64) UNIQUE NOT NULL,
                        description TEXT,
                        access_level VARCHAR(16) NOT NULL DEFAULT 'read' CHECK (access_level IN ('read', 'write')),
                        all_namespaces BOOLEAN NOT NULL DEFAULT FALSE,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
                    )
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_teams_name ON teams(name)
                """)

                # Create team_members junction table
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS team_members (
                        team_id INT NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
                        user_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                        PRIMARY KEY (team_id, user_id)
                    )
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_team_members_user ON team_members(user_id)
                """)

                # Create team_namespaces junction table
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS team_namespaces (
                        team_id INT NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
                        namespace VARCHAR(255) NOT NULL,
                        PRIMARY KEY (team_id, namespace)
                    )
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_team_namespaces_ns ON team_namespaces(namespace)
                """)

                # Create team_tabs junction table
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS team_tabs (
                        team_id INT NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
                        tab VARCHAR(64) NOT NULL,
                        PRIMARY KEY (team_id, tab)
                    )
                """)

                # Composite index for fast DISTINCT ON (pod_name, namespace) ORDER BY created_at DESC
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_pod_failures_pod_ns_created
                    ON pod_failures(pod_name, namespace, created_at DESC)
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_pod_failures_active_status
                    ON pod_failures(status, created_at DESC)
                    WHERE status IN ('new', 'investigating')
                """)

                # Create audit_logs table
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS audit_logs (
                        id SERIAL PRIMARY KEY,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        actor_id INT,
                        actor_username VARCHAR(255) NOT NULL,
                        actor_role VARCHAR(32),
                        action VARCHAR(100) NOT NULL,
                        resource_type VARCHAR(64),
                        resource_name VARCHAR(255),
                        ip_address VARCHAR(64),
                        status VARCHAR(32) NOT NULL DEFAULT 'success',
                        details JSONB NOT NULL DEFAULT '{}'::jsonb
                    )
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_audit_logs_created_at
                    ON audit_logs(created_at DESC)
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_audit_logs_action
                    ON audit_logs(action)
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_audit_logs_actor
                    ON audit_logs(actor_username)
                """)

            logger.info("PostgreSQL database initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize PostgreSQL database: {e}")
            raise

    async def close(self):
        """Close database connection pool"""
        if self.pool:
            await self.pool.close()
