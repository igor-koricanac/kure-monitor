"""Unit tests for CopilotProvider (GitHub Copilot token exchange & GitHub Models),
proxy forwarding, TLS verification / custom CA bundles, and LLM test endpoints.
"""

import ssl
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.auth import require_write
from api.deps import RouterDeps
from api.routes_llm import create_llm_router
from llm_providers import (
    AnthropicProvider,
    CopilotProvider,
    GeminiProvider,
    GroqProvider,
    OllamaProvider,
    OpenAIProvider,
)
from llm_providers.base import LLMResponse


def _mock_aiohttp_ctx(status: int = 200, json_data: dict = None, text_data: str = "") -> MagicMock:
    resp = MagicMock()
    resp.status = status
    resp.json = AsyncMock(return_value=json_data or {})
    resp.text = AsyncMock(return_value=text_data)

    ctx = MagicMock()
    ctx.__aenter__ = AsyncMock(return_value=resp)
    ctx.__aexit__ = AsyncMock(return_value=False)
    return ctx


def _mock_chat_completion_response(
    content: str = "## What's Wrong\nbad image\n",
    total_tokens: int = 42,
) -> MagicMock:
    return _mock_aiohttp_ctx(
        status=200,
        json_data={
            "choices": [{"message": {"content": content}}],
            "usage": {"total_tokens": total_tokens},
        },
    )


def _mock_token_exchange_response(
    token: str = "tid=copilot_short_lived_123",
    expires_at: float = None,
    api_endpoint: str = "https://api.individual.githubcopilot.com",
) -> MagicMock:
    return _mock_aiohttp_ctx(
        status=200,
        json_data={
            "token": token,
            "expires_at": expires_at or (time.time() + 1800),
            "endpoints": {"api": api_endpoint},
        },
    )


class TestCopilotProviderBasics:
    def test_is_openai_subclass(self):
        assert issubclass(CopilotProvider, OpenAIProvider)

    def test_provider_name(self):
        provider = CopilotProvider(api_key="ghu_test")
        assert provider.provider_name == "copilot"

    def test_default_mode_uses_copilot_token_exchange(self):
        provider = CopilotProvider(api_key="ghu_test")
        assert provider._use_token_exchange is True
        assert provider.base_url == "https://api.githubcopilot.com"
        assert provider.model == "gpt-4.1"

    def test_models_github_ai_url_disables_token_exchange(self):
        provider = CopilotProvider(
            api_key="ghp_test",
            base_url="https://models.github.ai/inference/",
        )
        assert provider._use_token_exchange is False
        assert provider.base_url == "https://models.github.ai/inference"
        assert provider.API_URL == "https://models.github.ai/inference/chat/completions"
        assert provider.model == "openai/gpt-5.5-mini"

    def test_http_token_url_upgraded_to_https_for_squid_proxy(self):
        provider = CopilotProvider(
            api_key="ghu_test",
            token_url="http://api.github.com/copilot_internal/v2/token",
        )
        assert provider.token_url == "https://api.github.com/copilot_internal/v2/token"

    def test_effective_copilot_model_strips_vendor_prefix(self):
        provider = CopilotProvider(
            api_key="ghu_test",
            model="openai/gpt-5-mini",
        )
        assert provider._effective_copilot_model() == "gpt-5-mini"


class TestCopilotTokenExchangeMode:
    @pytest.mark.asyncio
    async def test_exchanges_token_and_calls_copilot_endpoint_with_proxy_and_skip_tls(self):
        provider = CopilotProvider(
            api_key="ghu_oauth_token",
            model="openai/gpt-4.1",
            proxy_url="proxyg002.corp:3128",
            tls_verify=False,
        )

        token_ctx = _mock_token_exchange_response(
            token="tid=exchanged_token_abc",
            api_endpoint="https://api.individual.githubcopilot.com",
        )
        chat_ctx = _mock_chat_completion_response(content="copilot solution body")

        session = MagicMock()
        session.get = MagicMock(return_value=token_ctx)
        session.post = MagicMock(return_value=chat_ctx)

        with patch.object(
            provider, "_get_session", new=AsyncMock(return_value=session)
        ):
            res1 = await provider.generate_solution(
                failure_reason="CrashLoopBackOff",
                failure_message="container crashed",
                pod_context={"name": "pod", "namespace": "ns"},
            )
            # Second call should reuse cached short-lived token (no 2nd GET)
            res2 = await provider.generate_raw("sys", "usr")

        assert isinstance(res1, LLMResponse)
        assert res1.content == "copilot solution body"
        assert res2.content == "copilot solution body"

        # Token exchange called exactly once, through proxy with ssl=False
        assert session.get.call_count == 1
        get_call = session.get.call_args
        assert get_call.args[0] == "https://api.github.com/copilot_internal/v2/token"
        assert get_call.kwargs["headers"]["Authorization"] == "token ghu_oauth_token"
        assert get_call.kwargs["proxy"] == "http://proxyg002.corp:3128"
        assert get_call.kwargs["ssl"] is False

        # Chat completion hit dynamic endpoints.api with exchanged Bearer token, proxy, ssl=False, and unprefixed model
        assert session.post.call_count == 2
        post_call = session.post.call_args_list[0]
        assert post_call.args[0] == "https://api.individual.githubcopilot.com/chat/completions"
        assert post_call.kwargs["headers"]["Authorization"] == "Bearer tid=exchanged_token_abc"
        assert post_call.kwargs["headers"]["Copilot-Integration-Id"] == "vscode-chat"
        assert post_call.kwargs["json"]["model"] == "gpt-4.1"
        assert post_call.kwargs["proxy"] == "http://proxyg002.corp:3128"
        assert post_call.kwargs["ssl"] is False

    @pytest.mark.asyncio
    async def test_refreshes_token_on_401_from_copilot_chat(self):
        provider = CopilotProvider(api_key="ghu_oauth_token")
        provider._copilot_token = "stale_token"
        provider._copilot_token_expires_at = time.time() + 900

        token_ctx = _mock_token_exchange_response(token="fresh_token")
        unauth_ctx = _mock_aiohttp_ctx(status=401, text_data="token expired")
        ok_ctx = _mock_chat_completion_response(content="recovered after refresh")

        session = MagicMock()
        session.get = MagicMock(return_value=token_ctx)
        session.post = MagicMock(side_effect=[unauth_ctx, ok_ctx])

        with patch.object(
            provider, "_get_session", new=AsyncMock(return_value=session)
        ):
            res = await provider.generate_raw("sys", "usr")

        assert res.content == "recovered after refresh"
        assert session.get.call_count == 1
        assert session.post.call_count == 2
        assert (
            session.post.call_args_list[1].kwargs["headers"]["Authorization"]
            == "Bearer fresh_token"
        )


class TestCopilotGitHubModelsDirectMode:
    @pytest.mark.asyncio
    async def test_models_github_ai_skips_token_exchange(self):
        provider = CopilotProvider(
            api_key="ghp_test-token",
            base_url="https://models.github.ai/inference",
            model="anthropic/claude-sonnet-4",
        )

        post_ctx = _mock_chat_completion_response(content="models body")
        session = MagicMock()
        session.get = MagicMock()
        session.post = MagicMock(return_value=post_ctx)

        with patch.object(
            provider, "_get_session", new=AsyncMock(return_value=session)
        ):
            result = await provider.generate_solution(
                failure_reason="CrashLoopBackOff",
            )

        assert result.content == "models body"
        assert session.get.call_count == 0
        assert session.post.call_args.args[0] == (
            "https://models.github.ai/inference/chat/completions"
        )
        assert (
            session.post.call_args.kwargs["headers"]["Authorization"]
            == "Bearer ghp_test-token"
        )
        assert (
            session.post.call_args.kwargs["json"]["model"]
            == "anthropic/claude-sonnet-4"
        )


class TestProxyAndTLSHandlingAcrossProviders:
    def test_custom_ca_bundle_env_creates_ssl_context(self, tmp_path, monkeypatch):
        ca_file = tmp_path / "corp-proxy-ca.pem"
        ca_file.write_text("dummy")
        monkeypatch.setenv("LLM_CA_BUNDLE", str(ca_file))

        fake_ctx = MagicMock(spec=ssl.SSLContext)
        with patch("ssl.create_default_context", return_value=fake_ctx):
            p = OpenAIProvider(
                api_key="sk-test",
                proxy_url="http://proxy.corp:8080",
                tls_verify=True,
            )
            kwargs = p._proxy_kwargs()

        assert kwargs["proxy"] == "http://proxy.corp:8080"
        assert kwargs["ssl"] is fake_ctx
        fake_ctx.load_verify_locations.assert_called_once_with(cafile=str(ca_file))

    @pytest.mark.asyncio
    async def test_other_providers_forward_proxy_and_ssl_kwargs(self):
        for prov, resp_json in [
            (
                AnthropicProvider(api_key="k", proxy_url="http://p:8080", tls_verify=False),
                {"content": [{"text": "ok from anthropic"}], "usage": {}},
            ),
            (
                GeminiProvider(api_key="k", proxy_url="http://p:8080", tls_verify=False),
                {"candidates": [{"content": {"parts": [{"text": "ok from gemini"}]}}]},
            ),
            (
                GroqProvider(api_key="k", proxy_url="http://p:8080", tls_verify=False),
                {"choices": [{"message": {"content": "ok from groq"}}]},
            ),
            (
                OllamaProvider(api_key="k"),
                {"choices": [{"message": {"content": "ok from ollama"}}]},
            ),
        ]:
            prov.proxy_url = "http://p:8080"
            prov.tls_verify = False
            session = MagicMock()
            session.post = MagicMock(return_value=_mock_aiohttp_ctx(200, resp_json))
            with patch.object(prov, "_get_session", new=AsyncMock(return_value=session)):
                res = await prov.generate_raw("sys", "usr")
            assert "ok from" in res.content
            assert session.post.call_args.kwargs["proxy"] == "http://p:8080"
            assert session.post.call_args.kwargs["ssl"] is False


class TestLLMRoutesForwardProxyAndTLS:
    def _build_client(self, db_mock):
        app = FastAPI()
        app.dependency_overrides[require_write] = lambda: {"id": 1, "username": "admin", "role": "admin"}
        ws = MagicMock()
        ws.publish_config_reload = AsyncMock()
        se = MagicMock()
        se.reload_providers = AsyncMock()
        deps = MagicMock(spec=RouterDeps)
        deps.db = db_mock
        deps.solution_engine = se
        deps.websocket_manager = ws
        app.include_router(create_llm_router(deps), prefix="/api")
        return TestClient(app)

    def test_ad_hoc_test_endpoint_forwards_proxy_and_tls_verify(self):
        db_mock = MagicMock()
        client = self._build_client(db_mock)

        fake_provider = MagicMock()
        fake_provider.generate_solution = AsyncMock(
            return_value=LLMResponse(
                content="Connection works cleanly through corporate proxy!",
                provider="copilot",
                model="gpt-4.1",
            )
        )
        fake_provider.close = AsyncMock()

        with patch(
            "services.llm_factory.LLMFactory.create_provider",
            return_value=fake_provider,
        ) as create_mock:
            r = client.post(
                "/api/admin/llm/test",
                json={
                    "provider": "copilot",
                    "api_key": "ghu_secret",
                    "model": "gpt-4.1",
                    "base_url": "https://api.githubcopilot.com",
                    "proxy_url": "http://proxyg002.corp:8080",
                    "tls_verify": False,
                    "reasoning_effort": "medium",
                },
            )

        assert r.status_code == 200
        assert r.json()["success"] is True
        create_mock.assert_called_once_with(
            provider_name="copilot",
            api_key="ghu_secret",
            model="gpt-4.1",
            base_url="https://api.githubcopilot.com",
            reasoning_effort="medium",
            proxy_url="http://proxyg002.corp:8080",
            tls_verify=False,
        )

    def test_registered_test_endpoint_forwards_proxy_and_tls_verify(self):
        db_mock = MagicMock()
        db_mock.get_llm_config_by_id = AsyncMock(
            return_value={
                "id": 7,
                "provider": "copilot",
                "api_key": "ghu_stored",
                "model": "gpt-4.1",
                "base_url": "https://api.githubcopilot.com",
                "reasoning_effort": "high",
                "proxy_url": "http://proxyg002.corp:8080",
                "tls_verify": False,
            }
        )
        client = self._build_client(db_mock)

        fake_provider = MagicMock()
        fake_provider.generate_solution = AsyncMock(
            return_value=LLMResponse(
                content="Registered provider works through proxy!",
                provider="copilot",
                model="gpt-4.1",
            )
        )
        fake_provider.close = AsyncMock()

        with patch(
            "services.llm_factory.LLMFactory.create_provider",
            return_value=fake_provider,
        ) as create_mock:
            r = client.post("/api/admin/llm/configs/7/test")

        assert r.status_code == 200
        assert r.json()["success"] is True
        create_mock.assert_called_once_with(
            provider_name="copilot",
            api_key="ghu_stored",
            model="gpt-4.1",
            base_url="https://api.githubcopilot.com",
            reasoning_effort="high",
            proxy_url="http://proxyg002.corp:8080",
            tls_verify=False,
        )
