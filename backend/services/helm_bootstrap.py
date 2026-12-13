"""Idempotent startup bootstrap from Helm-injected environment variables.

Allows GitOps / Helm users to declaratively configure settings that are also
editable in the Admin UI (LLM providers, custom AI instructions, Slack/Teams
notifications, suppressions, RBAC teams, advice detectors, and mirror pod TTL)
using either plain values or Kubernetes Secret/ConfigMap references.
"""

import json
import logging
import os
from typing import Any, Optional

from models.models import NotificationSettingCreate

logger = logging.getLogger(__name__)


def _parse_json_env(var_name: str) -> Optional[Any]:
    raw = (os.getenv(var_name) or "").strip()
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception as e:
        logger.warning(f"Ignoring invalid JSON in {var_name}: {e}")
        return None


async def apply_helm_bootstrap(db, detector_settings=None) -> None:
    """Apply optional Helm-configured settings into PostgreSQL idempotently."""
    await _bootstrap_llm_providers(db)
    await _bootstrap_custom_instructions(db)
    await _bootstrap_notifications(db)
    await _bootstrap_suppressions(db)
    await _bootstrap_teams(db)
    await _bootstrap_advice_detectors(db, detector_settings)
    await _bootstrap_mirror_ttl(db)


async def _bootstrap_llm_providers(db) -> None:
    providers = _parse_json_env("KURE_BOOTSTRAP_LLM_PROVIDERS")
    if not isinstance(providers, list) or not providers:
        return

    existing_list = await db.get_all_llm_configs()
    by_name = {c["name"]: c for c in existing_list}

    for idx, item in enumerate(providers):
        if not isinstance(item, dict):
            continue
        provider_type = (item.get("provider") or "").strip().lower()
        if not provider_type:
            continue
        name = (item.get("name") or f"{provider_type.capitalize()} #{idx + 1}").strip()
        model = item.get("model") or None
        base_url = item.get("baseUrl") or item.get("base_url") or None
        reasoning_effort = item.get("reasoningEffort") or item.get("reasoning_effort") or None
        tls_verify = item.get("tlsVerify", item.get("tls_verify", True))
        is_default = bool(item.get("isDefault", item.get("is_default", False)))

        # Sensitive fields are injected via per-index env vars (supporting secretKeyRef)
        api_key = (
            os.getenv(f"KURE_LLM_PROVIDER_{idx}_API_KEY")
            or item.get("apiKey")
            or item.get("api_key")
            or "unused"
        )
        proxy_url = (
            os.getenv(f"KURE_LLM_PROVIDER_{idx}_PROXY_URL")
            or item.get("proxyUrl")
            or item.get("proxy_url")
            or None
        )

        try:
            if name in by_name:
                await db.update_llm_config_item(
                    config_id=by_name[name]["id"],
                    provider=provider_type,
                    api_key=api_key,
                    model=model,
                    base_url=base_url,
                    reasoning_effort=reasoning_effort,
                    proxy_url=proxy_url,
                    tls_verify=bool(tls_verify),
                    is_default=is_default,
                )
            else:
                await db.save_llm_config_item(
                    name=name,
                    provider=provider_type,
                    api_key=api_key,
                    model=model,
                    base_url=base_url,
                    is_default=is_default,
                    reasoning_effort=reasoning_effort,
                    proxy_url=proxy_url,
                    tls_verify=bool(tls_verify),
                )
            logger.info(f"Helm bootstrap: synced LLM provider '{name}' ({provider_type})")
        except Exception as e:
            logger.warning(f"Helm bootstrap: failed to sync LLM provider '{name}': {e}")


async def _bootstrap_custom_instructions(db) -> None:
    instructions = os.getenv("KURE_CUSTOM_INSTRUCTIONS")
    if instructions is None or not instructions.strip():
        return
    try:
        await db.set_app_setting("llm_custom_instructions", instructions.strip())
        logger.info("Helm bootstrap: applied custom AI instructions")
    except Exception as e:
        logger.warning(f"Helm bootstrap: failed to apply custom AI instructions: {e}")


async def _bootstrap_notifications(db) -> None:
    # Slack
    slack_enabled_raw = os.getenv("KURE_NOTIFY_SLACK_ENABLED")
    if slack_enabled_raw is not None:
        enabled = slack_enabled_raw.strip().lower() in ("1", "true", "yes")
        cfg: dict[str, Any] = {}
        for env_k, cfg_k in (
            ("KURE_NOTIFY_SLACK_WEBHOOK_URL", "webhook_url"),
            ("KURE_NOTIFY_SLACK_BOT_TOKEN", "bot_token"),
            ("KURE_NOTIFY_SLACK_SIGNING_SECRET", "signing_secret"),
            ("KURE_NOTIFY_SLACK_CHANNEL", "channel"),
        ):
            val = (os.getenv(env_k) or "").strip()
            if val:
                cfg[cfg_k] = val
        if cfg or not enabled:
            try:
                await db.save_notification_setting(
                    NotificationSettingCreate(provider="slack", enabled=enabled, config=cfg)
                )
                logger.info("Helm bootstrap: synced Slack notification settings")
            except Exception as e:
                logger.warning(f"Helm bootstrap: failed to sync Slack notifications: {e}")

    # Microsoft Teams
    teams_enabled_raw = os.getenv("KURE_NOTIFY_TEAMS_ENABLED")
    if teams_enabled_raw is not None:
        enabled = teams_enabled_raw.strip().lower() in ("1", "true", "yes")
        cfg = {}
        for env_k, cfg_k in (
            ("KURE_NOTIFY_TEAMS_WEBHOOK_URL", "webhook_url"),
            ("KURE_NOTIFY_TEAMS_APP_ID", "app_id"),
            ("KURE_NOTIFY_TEAMS_APP_PASSWORD", "app_password"),
        ):
            val = (os.getenv(env_k) or "").strip()
            if val:
                cfg[cfg_k] = val
        if cfg or not enabled:
            try:
                await db.save_notification_setting(
                    NotificationSettingCreate(provider="teams", enabled=enabled, config=cfg)
                )
                logger.info("Helm bootstrap: synced Microsoft Teams notification settings")
            except Exception as e:
                logger.warning(f"Helm bootstrap: failed to sync Teams notifications: {e}")


async def _bootstrap_suppressions(db) -> None:
    data = _parse_json_env("KURE_BOOTSTRAP_SUPPRESSIONS")
    if not isinstance(data, dict):
        return

    for ns in data.get("excludedNamespaces") or []:
        if isinstance(ns, str) and ns.strip():
            try:
                await db.add_excluded_namespace(ns.strip())
            except Exception as e:
                logger.debug(f"Helm bootstrap: excluded namespace '{ns}' skipped: {e}")

    for pod in data.get("excludedPods") or []:
        if isinstance(pod, str) and pod.strip():
            try:
                await db.add_excluded_pod(pod.strip())
            except Exception as e:
                logger.debug(f"Helm bootstrap: excluded pod '{pod}' skipped: {e}")

    for rule in data.get("excludedRules") or []:
        if isinstance(rule, str) and rule.strip():
            try:
                await db.add_excluded_rule(rule.strip())
            except Exception as e:
                logger.debug(f"Helm bootstrap: excluded rule '{rule}' skipped: {e}")
        elif isinstance(rule, dict) and rule.get("title"):
            try:
                await db.add_excluded_rule(
                    str(rule["title"]).strip(), str(rule.get("namespace") or "").strip()
                )
            except Exception as e:
                logger.debug(f"Helm bootstrap: excluded rule '{rule}' skipped: {e}")

    for reg in data.get("trustedRegistries") or []:
        if isinstance(reg, str) and reg.strip():
            try:
                await db.add_trusted_registry(reg.strip())
            except Exception as e:
                logger.debug(f"Helm bootstrap: trusted registry '{reg}' skipped: {e}")


async def _bootstrap_teams(db) -> None:
    teams = _parse_json_env("KURE_BOOTSTRAP_TEAMS")
    if not isinstance(teams, list) or not teams:
        return

    try:
        existing_teams = await db.list_teams()
        existing_names = {t["name"] for t in existing_teams}
    except Exception as e:
        logger.warning(f"Helm bootstrap: could not list existing teams: {e}")
        return

    for t in teams:
        if not isinstance(t, dict) or not t.get("name"):
            continue
        name = str(t["name"]).strip()
        if name in existing_names:
            continue
        try:
            await db.create_team(
                name=name,
                description=t.get("description") or "",
                access_level=(t.get("accessLevel") or t.get("access_level") or "read").lower(),
                all_namespaces=bool(t.get("allNamespaces", t.get("all_namespaces", False))),
                tabs=t.get("tabs"),
                namespaces=t.get("namespaces") or [],
            )
            logger.info(f"Helm bootstrap: created team '{name}'")
        except Exception as e:
            logger.warning(f"Helm bootstrap: failed to create team '{name}': {e}")


async def _bootstrap_advice_detectors(db, detector_settings) -> None:
    detectors = _parse_json_env("KURE_BOOTSTRAP_ADVICE_DETECTORS")
    if not isinstance(detectors, dict) or not detectors:
        return
    for det_id, enabled in detectors.items():
        try:
            if detector_settings is not None and hasattr(detector_settings, "set_enabled"):
                await detector_settings.set_enabled(str(det_id), bool(enabled))
            else:
                await db.set_app_setting(f"advice_detector_{det_id}_enabled", "true" if enabled else "false")
        except Exception as e:
            logger.warning(f"Helm bootstrap: failed to configure advice detector '{det_id}': {e}")


async def _bootstrap_mirror_ttl(db) -> None:
    ttl_raw = (os.getenv("MIRROR_POD_TTL_SECONDS") or "").strip()
    if not ttl_raw:
        return
    try:
        ttl = int(ttl_raw)
        if 30 <= ttl <= 3600:
            await db.set_app_setting("mirror_pod_ttl_seconds", str(ttl))
            logger.info(f"Helm bootstrap: set mirror_pod_ttl_seconds={ttl}")
    except Exception as e:
        logger.warning(f"Helm bootstrap: invalid MIRROR_POD_TTL_SECONDS='{ttl_raw}': {e}")
