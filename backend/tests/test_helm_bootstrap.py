"""Unit tests for Helm startup bootstrap (backend/services/helm_bootstrap.py)."""

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from services.helm_bootstrap import apply_helm_bootstrap


@pytest.mark.asyncio
async def test_helm_bootstrap_seeds_all_settings(monkeypatch):
    db = MagicMock()
    db.get_all_llm_configs = AsyncMock(return_value=[])
    db.save_llm_config_item = AsyncMock()
    db.update_llm_config_item = AsyncMock()
    db.set_app_setting = AsyncMock()
    db.save_notification_setting = AsyncMock()
    db.add_excluded_namespace = AsyncMock()
    db.add_excluded_pod = AsyncMock()
    db.add_excluded_rule = AsyncMock()
    db.add_trusted_registry = AsyncMock()
    db.list_teams = AsyncMock(return_value=[])
    db.create_team = AsyncMock()

    detector_settings = MagicMock()
    detector_settings.set_enabled = AsyncMock()

    monkeypatch.setenv(
        "KURE_BOOTSTRAP_LLM_PROVIDERS",
        json.dumps([
            {
                "name": "Corp Copilot",
                "provider": "copilot",
                "model": "gpt-4.1",
                "baseUrl": "https://api.githubcopilot.com",
                "tlsVerify": False,
                "isDefault": True,
            }
        ]),
    )
    monkeypatch.setenv("KURE_LLM_PROVIDER_0_API_KEY", "ghu_from_secret")
    monkeypatch.setenv("KURE_LLM_PROVIDER_0_PROXY_URL", "http://user:pass@proxyg002:8080")
    monkeypatch.setenv("KURE_CUSTOM_INSTRUCTIONS", "Always suggest Helm patches.")
    monkeypatch.setenv("KURE_NOTIFY_SLACK_ENABLED", "true")
    monkeypatch.setenv("KURE_NOTIFY_SLACK_WEBHOOK_URL", "https://hooks.slack.com/sec")
    monkeypatch.setenv("KURE_NOTIFY_SLACK_BOT_TOKEN", "xoxb-secret")
    monkeypatch.setenv("KURE_NOTIFY_SLACK_SIGNING_SECRET", "sign-secret")
    monkeypatch.setenv("KURE_NOTIFY_TEAMS_ENABLED", "true")
    monkeypatch.setenv("KURE_NOTIFY_TEAMS_WEBHOOK_URL", "https://outlook.office.com/webhook/sec")
    monkeypatch.setenv("KURE_NOTIFY_TEAMS_APP_PASSWORD", "teams-pass")
    monkeypatch.setenv(
        "KURE_BOOTSTRAP_SUPPRESSIONS",
        json.dumps({
            "excludedNamespaces": ["kube-system"],
            "excludedPods": ["debug-*"],
            "excludedRules": ["Container runs as root"],
            "trustedRegistries": ["registry.corp.local"],
        }),
    )
    monkeypatch.setenv(
        "KURE_BOOTSTRAP_TEAMS",
        json.dumps([
            {
                "name": "Platform SRE",
                "accessLevel": "write",
                "namespaces": ["production"],
                "tabs": ["pod_monitoring", "diagram"],
            }
        ]),
    )
    monkeypatch.setenv("KURE_BOOTSTRAP_ADVICE_DETECTORS", json.dumps({"missing_pdb": False}))
    monkeypatch.setenv("MIRROR_POD_TTL_SECONDS", "300")

    await apply_helm_bootstrap(db, detector_settings=detector_settings)

    db.save_llm_config_item.assert_awaited_once_with(
        name="Corp Copilot",
        provider="copilot",
        api_key="ghu_from_secret",
        model="gpt-4.1",
        base_url="https://api.githubcopilot.com",
        is_default=True,
        reasoning_effort=None,
        proxy_url="http://user:pass@proxyg002:8080",
        tls_verify=False,
    )
    db.set_app_setting.assert_any_await("llm_custom_instructions", "Always suggest Helm patches.")
    db.set_app_setting.assert_any_await("mirror_pod_ttl_seconds", "300")
    assert db.save_notification_setting.await_count == 2
    db.add_excluded_namespace.assert_awaited_once_with("kube-system")
    db.add_excluded_pod.assert_awaited_once_with("debug-*")
    db.add_excluded_rule.assert_awaited_once_with("Container runs as root")
    db.add_trusted_registry.assert_awaited_once_with("registry.corp.local")
    db.create_team.assert_awaited_once()
    detector_settings.set_enabled.assert_awaited_once_with("missing_pdb", False)
