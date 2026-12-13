import asyncio
import logging
import os
import time
from typing import Dict, List, Optional, Tuple

from .base import LLMResponse
from .openai_provider import OpenAIProvider

logger = logging.getLogger(__name__)


class CopilotProvider(OpenAIProvider):
    """GitHub Copilot & GitHub Models provider.

    Supports two routing modes:
    1. **GitHub Copilot API (default)**:
       Exchanges a GitHub OAuth / Copilot token via
       ``https://api.github.com/copilot_internal/v2/token`` for a short-lived
       Copilot bearer token and sends OpenAI-compatible ``/chat/completions``
       requests to ``https://api.githubcopilot.com`` (or the ``endpoints.api``
       host returned by the token exchange). Both the token exchange and chat
       calls honor ``proxy_url`` and ``tls_verify`` / custom CA bundles.
    2. **GitHub Models API**:
       Activated when ``base_url`` explicitly targets ``models.github.ai``
       (e.g. ``https://models.github.ai/inference``). Uses ``api_key`` directly
       as a Bearer PAT without token exchange and preserves ``vendor/model``
       slugs such as ``openai/gpt-5.5-mini``.
    """

    DEFAULT_BASE_URL = "https://api.githubcopilot.com"
    GITHUB_MODELS_BASE_URL = "https://models.github.ai/inference"
    DEFAULT_TOKEN_URL = "https://api.github.com/copilot_internal/v2/token"

    EDITOR_HEADERS = {
        "Editor-Version": "vscode/1.96.0",
        "Editor-Plugin-Version": "copilot-chat/0.24.0",
        "User-Agent": "GitHubCopilotChat/0.24.0",
    }

    def __init__(
        self,
        api_key: str,
        model: str = None,
        base_url: str = None,
        reasoning_effort: Optional[str] = None,
        proxy_url: Optional[str] = None,
        tls_verify: bool = True,
        token_url: Optional[str] = None,
    ):
        self._explicit_base_url = (base_url or "").strip().rstrip("/") or None
        resolved_base = self._explicit_base_url or self.DEFAULT_BASE_URL
        self._use_token_exchange = "models.github.ai" not in resolved_base.lower()

        self.token_url = (
            token_url
            or os.getenv("COPILOT_TOKEN_URL")
            or self.DEFAULT_TOKEN_URL
        ).strip()
        # Upgrade plain http://api.github.com/... to https:// so corporate
        # Squid proxies that disallow port-80 forwarding use CONNECT :443.
        if self.token_url.startswith("http://api.github.com/"):
            self.token_url = "https://" + self.token_url[len("http://") :]

        self.API_URL = f"{resolved_base}/chat/completions"
        super().__init__(
            api_key=api_key,
            model=model,
            base_url=resolved_base,
            reasoning_effort=reasoning_effort,
            proxy_url=proxy_url,
            tls_verify=tls_verify,
        )

        self._copilot_token: Optional[str] = None
        self._copilot_token_expires_at: float = 0.0
        self._dynamic_api_base: Optional[str] = None
        self._token_lock = asyncio.Lock()

    @property
    def provider_name(self) -> str:
        return "copilot"

    @property
    def default_model(self) -> str:
        return "gpt-4.1" if getattr(self, "_use_token_exchange", True) else "openai/gpt-5.5-mini"

    def _effective_copilot_model(self) -> str:
        """Strip vendor prefix (e.g. ``openai/gpt-4.1`` -> ``gpt-4.1``) for Copilot API."""
        if "/" in self.model:
            return self.model.split("/", 1)[1]
        return self.model

    async def _exchange_copilot_token(self, force_refresh: bool = False) -> Tuple[str, str]:
        """Return ``(copilot_bearer_token, chat_completions_url)``, refreshing if needed."""
        now = time.time()
        if (
            not force_refresh
            and self._copilot_token
            and now < (self._copilot_token_expires_at - 60)
        ):
            base = self._resolve_chat_base()
            return self._copilot_token, f"{base}/chat/completions"

        async with self._token_lock:
            now = time.time()
            if (
                not force_refresh
                and self._copilot_token
                and now < (self._copilot_token_expires_at - 60)
            ):
                base = self._resolve_chat_base()
                return self._copilot_token, f"{base}/chat/completions"

            headers = {
                "Authorization": f"token {self.api_key}",
                "Accept": "application/json",
                **self.EDITOR_HEADERS,
            }
            session = await self._get_session()
            async with session.get(
                self.token_url, headers=headers, **self._proxy_kwargs()
            ) as resp:
                if resp.status != 200:
                    err_text = await resp.text()
                    logger.error(
                        f"Copilot token exchange error {resp.status} from {self.token_url}: {err_text}"
                    )
                    raise Exception(
                        f"Copilot token exchange failed ({resp.status}): {err_text[:200]}"
                    )
                data = await resp.json()

            token = data.get("token")
            if not token:
                raise Exception("Copilot token exchange response did not include 'token'")

            self._copilot_token = token
            self._copilot_token_expires_at = float(
                data.get("expires_at") or (time.time() + 1500)
            )
            endpoints = data.get("endpoints") or {}
            api_ep = (endpoints.get("api") or "").strip().rstrip("/")
            if api_ep:
                self._dynamic_api_base = api_ep

            base = self._resolve_chat_base()
            return self._copilot_token, f"{base}/chat/completions"

    def _resolve_chat_base(self) -> str:
        """Choose explicit custom base_url if set (other than default), else dynamic endpoint."""
        if (
            self._explicit_base_url
            and self._explicit_base_url.lower() != self.DEFAULT_BASE_URL.lower()
        ):
            return self._explicit_base_url
        if self._dynamic_api_base:
            return self._dynamic_api_base
        return self.base_url.rstrip("/")

    async def _post_copilot_chat(self, payload: Dict) -> Dict:
        """POST chat completion to Copilot API with token exchange & 401 refresh."""
        session = await self._get_session()
        for attempt in range(2):
            token, chat_url = await self._exchange_copilot_token(
                force_refresh=(attempt > 0)
            )
            headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Copilot-Integration-Id": "vscode-chat",
                "Openai-Intent": "conversation-panel",
                **self.EDITOR_HEADERS,
            }
            async with session.post(
                chat_url, headers=headers, json=payload, **self._proxy_kwargs()
            ) as response:
                if response.status == 401 and attempt == 0:
                    logger.info("Copilot token returned 401; refreshing token and retrying")
                    continue
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(
                        f"Copilot API error {response.status} from {chat_url}: {error_text}"
                    )
                    raise Exception(f"Copilot API error: {response.status}")
                return await response.json()
        raise Exception("Copilot API authentication failed after token refresh")

    async def generate_solution(
        self,
        failure_reason: str,
        failure_message: Optional[str] = None,
        events: List[Dict] = None,
        container_statuses: List[Dict] = None,
        pod_context: Dict = None,
        custom_instructions: Optional[str] = None,
    ) -> LLMResponse:
        if not self._use_token_exchange:
            return await super().generate_solution(
                failure_reason=failure_reason,
                failure_message=failure_message,
                events=events,
                container_statuses=container_statuses,
                pod_context=pod_context,
                custom_instructions=custom_instructions,
            )

        prompt = self._build_prompt(
            failure_reason,
            failure_message,
            events,
            container_statuses,
            pod_context,
            custom_instructions=custom_instructions,
        )
        payload = {
            "model": self._effective_copilot_model(),
            "messages": [
                {
                    "role": "system",
                    "content": "You are a Kubernetes expert providing concise, actionable solutions for pod failures.",
                },
                {"role": "user", "content": prompt},
            ],
            "max_tokens": 1000,
            "temperature": 0.1,
        }
        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort

        try:
            data = await self._post_copilot_chat(payload)
            content = data["choices"][0]["message"]["content"]
            tokens_used = data.get("usage", {}).get("total_tokens")
            return LLMResponse(
                content=content,
                provider=self.provider_name,
                model=self.model,
                tokens_used=tokens_used,
            )
        except Exception as e:
            logger.error(f"Error calling Copilot API: {e}")
            raise

    async def generate_raw(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        if not self._use_token_exchange:
            return await super().generate_raw(
                system_prompt=system_prompt, user_prompt=user_prompt
            )

        payload = {
            "model": self._effective_copilot_model(),
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "max_tokens": 2000,
            "temperature": 0.1,
        }
        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort

        try:
            data = await self._post_copilot_chat(payload)
            content = data["choices"][0]["message"]["content"]
            tokens_used = data.get("usage", {}).get("total_tokens")
            return LLMResponse(
                content=content,
                provider=self.provider_name,
                model=self.model,
                tokens_used=tokens_used,
            )
        except Exception as e:
            logger.error(f"Error calling Copilot API (generate_raw): {e}")
            raise
