import logging
from .database_base import DatabaseInterface

logger = logging.getLogger(__name__)


def get_database() -> DatabaseInterface:
    """
    Factory function to get PostgreSQL database implementation.

    Returns:
        - PostgreSQLDatabase (only supported database)
    """

    logger.info("Using PostgreSQL database")
    try:
        from .database_postgresql import PostgreSQLDatabase

        return PostgreSQLDatabase()
    except ImportError as e:
        logger.error(f"PostgreSQL dependencies not available: {e}")
        raise ImportError("PostgreSQL is required but dependencies are not available")


# For backward compatibility, create a Database class that wraps the factory function
class Database:
    def __init__(self):
        self._db = get_database()

    async def init_database(self):
        return await self._db.init_database()

    async def save_pod_failure(self, failure):
        return await self._db.save_pod_failure(failure)

    async def get_pod_failures(
        self, status_filter=None, include_dismissed=False, dismissed_only=False
    ):
        return await self._db.get_pod_failures(
            status_filter, include_dismissed, dismissed_only
        )

    async def get_pod_failure_by_id(self, failure_id):
        return await self._db.get_pod_failure_by_id(failure_id)

    async def update_pod_solution(self, failure_id, solution):
        return await self._db.update_pod_solution(failure_id, solution)

    async def update_pod_auto_solution_mode(self, failure_id, mode):
        return await self._db.update_pod_auto_solution_mode(failure_id, mode)

    async def update_pod_status(self, failure_id, status, resolution_note=None):
        return await self._db.update_pod_status(failure_id, status, resolution_note)

    async def dismiss_pod_failure(self, failure_id):
        return await self._db.dismiss_pod_failure(failure_id)

    async def restore_pod_failure(self, failure_id):
        return await self._db.restore_pod_failure(failure_id)

    async def dismiss_deleted_pod(self, namespace, pod_name):
        """Returns list of auto-resolved PodFailureResponse objects"""
        return await self._db.dismiss_deleted_pod(namespace, pod_name)

    async def prune_resolved_pod_failures(self, max_age_hours: int = 24):
        """Delete resolved pod failure rows older than max_age_hours"""
        return await self._db.prune_resolved_pod_failures(max_age_hours)

    async def save_security_finding(self, finding):
        return await self._db.save_security_finding(finding)

    async def get_security_findings(
        self,
        include_dismissed: bool = False,
        dismissed_only: bool = False,
        namespace=None,
        limit=None,
        offset: int = 0,
        include_manifest: bool = False,
    ):
        return await self._db.get_security_findings(
            include_dismissed=include_dismissed,
            dismissed_only=dismissed_only,
            namespace=namespace,
            limit=limit,
            offset=offset,
            include_manifest=include_manifest,
        )

    async def get_security_finding_by_id(self, finding_id):
        return await self._db.get_security_finding_by_id(finding_id)

    async def dismiss_security_finding(self, finding_id):
        return await self._db.dismiss_security_finding(finding_id)

    async def restore_security_finding(self, finding_id):
        return await self._db.restore_security_finding(finding_id)

    async def clear_security_findings(self):
        return await self._db.clear_security_findings()

    # AI Advice findings
    async def save_advice_finding(self, finding_dict):
        return await self._db.save_advice_finding(finding_dict)

    async def get_advice_findings(
        self,
        include_dismissed=False,
        dismissed_only=False,
        namespace=None,
        resource_kind=None,
        resource_name=None,
    ):
        return await self._db.get_advice_findings(
            include_dismissed=include_dismissed,
            dismissed_only=dismissed_only,
            namespace=namespace,
            resource_kind=resource_kind,
            resource_name=resource_name,
        )

    async def get_advice_finding_by_id(self, finding_id):
        return await self._db.get_advice_finding_by_id(finding_id)

    async def update_advice_finding_explanation(self, finding_id, explanation):
        return await self._db.update_advice_finding_explanation(finding_id, explanation)

    async def dismiss_advice_finding(self, finding_id):
        return await self._db.dismiss_advice_finding(finding_id)

    async def restore_advice_finding(self, finding_id):
        return await self._db.restore_advice_finding(finding_id)

    async def clear_advice_findings_for_scope(
        self, namespace=None, resource_kind=None, resource_name=None
    ):
        return await self._db.clear_advice_findings_for_scope(
            namespace=namespace,
            resource_kind=resource_kind,
            resource_name=resource_name,
        )

    async def delete_findings_by_resource(
        self, resource_type, namespace, resource_name
    ):
        return await self._db.delete_findings_by_resource(
            resource_type, namespace, resource_name
        )

    async def close(self):
        return await self._db.close()

    # Excluded namespaces methods
    async def add_excluded_namespace(self, namespace):
        return await self._db.add_excluded_namespace(namespace)

    async def remove_excluded_namespace(self, namespace):
        return await self._db.remove_excluded_namespace(namespace)

    async def get_excluded_namespaces(self):
        return await self._db.get_excluded_namespaces()

    async def is_namespace_excluded(self, namespace):
        return await self._db.is_namespace_excluded(namespace)

    async def get_all_namespaces(self):
        return await self._db.get_all_namespaces()

    async def delete_findings_by_namespace(self, namespace):
        return await self._db.delete_findings_by_namespace(namespace)

    async def delete_pod_failures_by_namespace(self, namespace):
        return await self._db.delete_pod_failures_by_namespace(namespace)

    # Excluded pods methods (pod monitoring exclusions - by pod name only)
    async def add_excluded_pod(self, pod_name):
        return await self._db.add_excluded_pod(pod_name)

    async def remove_excluded_pod(self, pod_name):
        return await self._db.remove_excluded_pod(pod_name)

    async def get_excluded_pods(self):
        return await self._db.get_excluded_pods()

    async def is_pod_excluded(self, pod_name):
        return await self._db.is_pod_excluded(pod_name)

    async def get_all_monitored_pods(self):
        return await self._db.get_all_monitored_pods()

    async def delete_pod_failure_by_pod(self, pod_name):
        return await self._db.delete_pod_failure_by_pod(pod_name)

    # Excluded rules methods (security rule exclusions)
    async def add_excluded_rule(self, rule_title, namespace=""):
        return await self._db.add_excluded_rule(rule_title, namespace)

    async def remove_excluded_rule(self, rule_title, namespace=""):
        return await self._db.remove_excluded_rule(rule_title, namespace)

    async def get_excluded_rules(self):
        return await self._db.get_excluded_rules()

    async def is_rule_excluded(self, rule_title, namespace=""):
        return await self._db.is_rule_excluded(rule_title, namespace)

    async def get_all_rule_titles(self, namespace=None):
        return await self._db.get_all_rule_titles(namespace)

    async def delete_findings_by_rule_title(self, rule_title, namespace=None):
        return await self._db.delete_findings_by_rule_title(rule_title, namespace)

    async def delete_findings_by_registry(self, registry):
        return await self._db.delete_findings_by_registry(registry)

    # Trusted registries methods (admin-managed trusted container registries)
    async def add_trusted_registry(self, registry):
        return await self._db.add_trusted_registry(registry)

    async def remove_trusted_registry(self, registry):
        return await self._db.remove_trusted_registry(registry)

    async def get_trusted_registries(self):
        return await self._db.get_trusted_registries()

    # Notification settings methods
    async def save_notification_setting(self, setting):
        return await self._db.save_notification_setting(setting)

    async def get_notification_settings(self):
        return await self._db.get_notification_settings()

    async def get_notification_setting(self, provider):
        return await self._db.get_notification_setting(provider)

    async def get_enabled_notification_settings(self):
        return await self._db.get_enabled_notification_settings()

    async def update_notification_setting(self, provider, setting):
        return await self._db.update_notification_setting(provider, setting)

    async def delete_notification_setting(self, provider):
        return await self._db.delete_notification_setting(provider)

    # LLM Configuration methods
    async def save_llm_config(self, provider, api_key, model=None, base_url=None):
        return await self._db.save_llm_config(provider, api_key, model, base_url)

    async def get_llm_config(self):
        return await self._db.get_llm_config()

    async def delete_llm_config(self):
        return await self._db.delete_llm_config()

    async def get_all_llm_configs(self, active_only: bool = False):
        return await self._db.get_all_llm_configs(active_only=active_only)

    async def get_llm_config_by_id(self, config_id: int):
        return await self._db.get_llm_config_by_id(config_id)

    async def get_default_llm_config(self):
        return await self._db.get_default_llm_config()

    async def save_llm_config_item(self, name: str, provider: str, api_key: str, model: str = None, base_url: str = None, is_default: bool = False, reasoning_effort: str = None, proxy_url: str = None, tls_verify: bool = True):
        return await self._db.save_llm_config_item(name, provider, api_key, model, base_url, is_default, reasoning_effort=reasoning_effort, proxy_url=proxy_url, tls_verify=tls_verify)

    async def update_llm_config_item(self, config_id: int, **kwargs):
        return await self._db.update_llm_config_item(config_id, **kwargs)

    async def set_default_llm_config(self, config_id: int):
        return await self._db.set_default_llm_config(config_id)

    async def delete_llm_config_item(self, config_id: int):
        return await self._db.delete_llm_config_item(config_id)

    # App settings methods
    async def get_app_setting(self, key):
        return await self._db.get_app_setting(key)

    async def set_app_setting(self, key, value):
        return await self._db.set_app_setting(key, value)

    # Audit log methods
    async def insert_audit_log(self, **kwargs):
        return await self._db.insert_audit_log(**kwargs)

    async def get_audit_logs(self, action=None, actor=None, search=None, limit=100, offset=0):
        return await self._db.get_audit_logs(
            action=action, actor=actor, search=search, limit=limit, offset=offset
        )

    async def prune_audit_logs(self, retention_days: int = 90):
        return await self._db.prune_audit_logs(retention_days=retention_days)

    async def delete_app_setting(self, key):
        return await self._db.delete_app_setting(key)

    # Pod record deletion methods
    async def delete_pod_failure(self, failure_id):
        return await self._db.delete_pod_failure(failure_id)

    # Pod failure logs (captured previous-container logs)
    async def save_pod_failure_logs(self, pod_failure_id, payload):
        return await self._db.save_pod_failure_logs(pod_failure_id, payload)

    async def get_pod_failure_logs(self, pod_failure_id):
        return await self._db.get_pod_failure_logs(pod_failure_id)

    async def has_captured_logs(self, pod_failure_id):
        return await self._db.has_captured_logs(pod_failure_id)

    async def update_pod_troubleshoot_solution(self, pod_failure_id, solution):
        return await self._db.update_pod_troubleshoot_solution(pod_failure_id, solution)

    # API key management methods
    async def create_api_key(self, name, key_hash, role, key_prefix=None, expires_at=None):
        return await self._db.create_api_key(
            name, key_hash, role, key_prefix=key_prefix, expires_at=expires_at
        )

    async def list_api_keys(self):
        return await self._db.list_api_keys()

    async def revoke_api_key(self, key_id):
        return await self._db.revoke_api_key(key_id)

    async def validate_api_key(self, key_hash):
        return await self._db.validate_api_key(key_hash)

    # User accounts
    async def count_users(self):
        return await self._db.count_users()

    async def count_admins(self):
        return await self._db.count_admins()

    async def create_user(
        self,
        username,
        password_hash,
        role,
        email=None,
        sso_provider=None,
        sso_sub=None,
        must_change_password=False,
    ):
        return await self._db.create_user(
            username,
            password_hash,
            role,
            email,
            sso_provider,
            sso_sub,
            must_change_password=must_change_password,
        )

    async def update_user_password(self, user_id, password_hash, must_change_password=False):
        return await self._db.update_user_password(user_id, password_hash, must_change_password)

    async def get_user_by_id(self, user_id):
        return await self._db.get_user_by_id(user_id)

    async def get_user_by_username(self, username):
        return await self._db.get_user_by_username(username)

    async def get_user_by_email(self, email):
        return await self._db.get_user_by_email(email)

    async def get_user_by_sso(self, provider, sub):
        return await self._db.get_user_by_sso(provider, sub)

    async def upsert_sso_user(self, username, email, provider, sub, role=None):
        return await self._db.upsert_sso_user(username, email, provider, sub, role)

    async def list_users(self):
        return await self._db.list_users()

    async def update_user_role(self, user_id, role):
        return await self._db.update_user_role(user_id, role)

    async def delete_user(self, user_id):
        return await self._db.delete_user(user_id)

    # Invitations
    async def create_invitation(self, token, role, created_by, expires_in_hours=72):
        return await self._db.create_invitation(
            token, role, created_by, expires_in_hours
        )

    async def get_invitation_by_token(self, token):
        return await self._db.get_invitation_by_token(token)

    async def get_invitation_by_id(self, invitation_id):
        return await self._db.get_invitation_by_id(invitation_id)

    async def list_active_invitations(self):
        return await self._db.list_active_invitations()

    async def mark_invitation_used(self, invitation_id, used_by):
        return await self._db.mark_invitation_used(invitation_id, used_by)

    async def delete_invitation(self, invitation_id):
        return await self._db.delete_invitation(invitation_id)

    # Login rate limiting (DB-backed so all replicas share state)
    async def record_failed_login(self, ip, window_seconds):
        return await self._db.record_failed_login(ip, window_seconds)

    async def get_login_attempt_count(self, ip, window_seconds):
        return await self._db.get_login_attempt_count(ip, window_seconds)

    async def clear_login_attempts(self, ip):
        return await self._db.clear_login_attempts(ip)

    async def cleanup_old_login_attempts(self, older_than_seconds):
        return await self._db.cleanup_old_login_attempts(older_than_seconds)

    # Chat history
    async def save_chat_message(self, pod_name: str, namespace: str, user_id: str, role: str, text: str):
        return await self._db.save_chat_message(pod_name, namespace, user_id, role, text)

    async def get_chat_history(self, pod_name: str, namespace: str, user_id: str):
        return await self._db.get_chat_history(pod_name, namespace, user_id)
        
    async def get_chat_sessions(self, user_id: str):
        return await self._db.get_chat_sessions(user_id)
        
    async def delete_chat_history(self, pod_name: str, namespace: str, user_id: str):
        return await self._db.delete_chat_history(pod_name, namespace, user_id)

    # ChatOps messages
    async def save_chatops_message(
        self, pod_failure_id: int, provider: str, channel_id: str, message_id: str
    ):
        return await self._db.save_chatops_message(
            pod_failure_id, provider, channel_id, message_id
        )

    async def get_chatops_message(self, pod_failure_id: int, provider: str):
        return await self._db.get_chatops_message(pod_failure_id, provider)

    async def get_chatops_message_by_message_id(self, provider: str, message_id: str):
        return await self._db.get_chatops_message_by_message_id(provider, message_id)

    # Teams
    async def list_teams(self):
        return await self._db.list_teams()

    async def get_team_by_id(self, team_id: int):
        return await self._db.get_team_by_id(team_id)

    async def get_team_by_name(self, name: str):
        return await self._db.get_team_by_name(name)

    async def create_team(self, name: str, description=None, access_level="read", all_namespaces=False, tabs=None, namespaces=None, member_ids=None):
        return await self._db.create_team(name, description, access_level, all_namespaces, tabs, namespaces, member_ids)

    async def update_team(self, team_id: int, name=None, description=None, access_level=None, all_namespaces=None, tabs=None, namespaces=None):
        return await self._db.update_team(team_id, name, description, access_level, all_namespaces, tabs, namespaces)

    async def delete_team(self, team_id: int):
        return await self._db.delete_team(team_id)

    async def add_team_member(self, team_id: int, user_id: int):
        return await self._db.add_team_member(team_id, user_id)

    async def remove_team_member(self, team_id: int, user_id: int):
        return await self._db.remove_team_member(team_id, user_id)

    async def get_user_teams(self, user_id: int):
        return await self._db.get_user_teams(user_id)

    async def get_user_effective_permissions(self, user: dict):
        return await self._db.get_user_effective_permissions(user)

