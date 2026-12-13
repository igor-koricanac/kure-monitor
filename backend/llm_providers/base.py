from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from dataclasses import dataclass
import logging
import os
import ssl

import aiohttp

logger = logging.getLogger(__name__)

_CA_ENV_VARS = (
    "LLM_CA_BUNDLE",
    "SSL_CERT_FILE",
    "REQUESTS_CA_BUNDLE",
    "CURL_CA_BUNDLE",
)


@dataclass
class LLMResponse:
    """Response from LLM provider"""

    content: str
    provider: str
    model: str
    tokens_used: Optional[int] = None
    cost: Optional[float] = None


class LLMProvider(ABC):
    """Abstract base class for LLM providers"""

    # Default total HTTP timeout (seconds) for LLM provider requests.
    REQUEST_TIMEOUT_SECONDS: float = 120.0

    def __init__(
        self,
        api_key: str,
        model: str = None,
        base_url: str = None,
        reasoning_effort: Optional[str] = None,
        proxy_url: Optional[str] = None,
        tls_verify: bool = True,
    ):
        self.api_key = api_key
        self.model = model or self.default_model
        self.base_url = base_url
        self.reasoning_effort = (reasoning_effort or "").strip().lower() or None
        raw_proxy = (proxy_url or "").strip() or None
        if raw_proxy and "://" not in raw_proxy:
            raw_proxy = f"http://{raw_proxy}"
        self.proxy_url = raw_proxy
        self.tls_verify = True if tls_verify is None else bool(tls_verify)
        self._ssl_cache: Any = None
        self._ssl_cache_initialized: bool = False
        # Lazily created in an event loop on first use.
        self._session: Optional[aiohttp.ClientSession] = None

    def _resolve_ssl(self) -> Any:
        """Resolve aiohttp ``ssl`` argument for TLS verification / custom CA bundles.

        Returns:
            - ``False`` when TLS verification is disabled per-provider or via env
              (``LLM_INSECURE_SKIP_TLS_VERIFY=true`` / ``LLM_TLS_VERIFY=false``).
            - An :class:`ssl.SSLContext` trusting both system CAs and a custom CA
              file when ``LLM_CA_BUNDLE`` / ``SSL_CERT_FILE`` /
              ``REQUESTS_CA_BUNDLE`` / ``CURL_CA_BUNDLE`` points to a valid file.
            - ``None`` to use aiohttp's default SSL verification.
        """
        env_skip = os.getenv("LLM_INSECURE_SKIP_TLS_VERIFY", "").strip().lower() in (
            "1",
            "true",
            "yes",
        ) or os.getenv("LLM_TLS_VERIFY", "true").strip().lower() in (
            "0",
            "false",
            "no",
        )
        if not self.tls_verify or env_skip:
            return False

        if self._ssl_cache_initialized:
            return self._ssl_cache

        self._ssl_cache_initialized = True
        for env_name in _CA_ENV_VARS:
            ca_path = (os.getenv(env_name) or "").strip()
            if ca_path and os.path.isfile(ca_path):
                try:
                    ctx = ssl.create_default_context()
                    ctx.load_verify_locations(cafile=ca_path)
                    self._ssl_cache = ctx
                    logger.info(
                        f"Loaded custom CA bundle for LLM requests from {env_name}={ca_path}"
                    )
                    return self._ssl_cache
                except Exception as e:
                    logger.warning(
                        f"Failed to load custom CA bundle from {env_name}={ca_path}: {e}"
                    )
        self._ssl_cache = None
        return None

    def _proxy_kwargs(self) -> Dict[str, Any]:
        """Return aiohttp request kwargs for optional HTTP/HTTPS proxy and TLS settings."""
        kwargs: Dict[str, Any] = {}
        if self.proxy_url:
            kwargs["proxy"] = self.proxy_url
        ssl_param = self._resolve_ssl()
        if ssl_param is not None:
            kwargs["ssl"] = ssl_param
        return kwargs

    async def _get_session(self) -> aiohttp.ClientSession:
        """Return a process-wide ClientSession for this provider, creating it lazily."""
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=self.REQUEST_TIMEOUT_SECONDS)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    async def close(self) -> None:
        """Close the shared ClientSession if one was created. Safe to call multiple times."""
        if self._session is not None and not self._session.closed:
            try:
                await self._session.close()
            except Exception:
                pass
        self._session = None

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Name of the provider"""
        pass

    @property
    @abstractmethod
    def default_model(self) -> str:
        """Default model for this provider"""
        pass

    @abstractmethod
    async def generate_solution(
        self,
        failure_reason: str,
        failure_message: Optional[str] = None,
        events: List[Dict] = None,
        container_statuses: List[Dict] = None,
        pod_context: Dict = None,
        custom_instructions: Optional[str] = None,
    ) -> LLMResponse:
        """Generate a solution for the Kubernetes issue"""
        pass

    @abstractmethod
    async def generate_raw(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        """Generate a raw response with custom system and user prompts"""
        pass

    def _build_prompt(
        self,
        failure_reason: str,
        failure_message: Optional[str] = None,
        events: List[Dict] = None,
        container_statuses: List[Dict] = None,
        pod_context: Dict = None,
        custom_instructions: Optional[str] = None,
    ) -> str:
        """Build the prompt for the LLM"""
        prompt = "You are a Kubernetes expert helping to diagnose and fix pod failures."

        if custom_instructions and custom_instructions.strip():
            prompt += f"\n\n--- Custom Instructions (provided by cluster admin) ---\n{custom_instructions.strip()}\n--- End Custom Instructions ---"

        prompt += f"""

Pod Failure Details:
- Failure Reason: {failure_reason}"""

        if failure_message:
            prompt += f"\n- Failure Message: {failure_message}"

        if pod_context:
            prompt += f"\n- Pod Name: {pod_context.get('name', 'Unknown')}"
            prompt += f"\n- Namespace: {pod_context.get('namespace', 'Unknown')}"
            prompt += f"\n- Image: {pod_context.get('image', 'Unknown')}"

        if events:
            prompt += "\n\nRecent Events:"
            for event in events[-5:]:  # Last 5 events
                prompt += f"\n- {event.get('type', 'Unknown')} {event.get('reason', '')}: {event.get('message', '')}"

        if container_statuses:
            prompt += "\n\nContainer Statuses:"
            for status in container_statuses:
                prompt += f"\n- {status.get('name', 'Unknown')}: restart_count={status.get('restart_count', 0)}"
                if status.get("last_state"):
                    prompt += f", last_state={status['last_state']}"

        if failure_reason in ["Evicted", "NodeLost"]:
            prompt += "\n\nNote: Pay special attention to node-level events or pressure (e.g., DiskPressure, MemoryPressure) if present to deduce why the pod was evicted or the node was lost."
        elif failure_reason in ["RunContainerError", "CreateContainerError", "CreateContainerConfigError"]:
            prompt += "\n\nNote: Focus on container configuration, such as bad entrypoint, missing volume mounts, or invalid environment variables."
        elif failure_reason in ["CrashLoopBackOff"]:
            prompt += "\n\nNote: This indicates the container starts and immediately exits. Look for application crash logs, missing dependencies, or bad configuration."
        elif failure_reason in ["ErrImagePull", "ImagePullBackOff"]:
            prompt += "\n\nNote: Check for invalid image tags, missing registry secrets, or network issues."

        prompt += """

Please provide a clear, well-formatted response. Use proper line breaks and formatting:

## What's Wrong
Explain the issue in simple terms.

## How to Fix It
1. First step - clear explanation
2. Second step - clear explanation  
3. Additional steps as needed

## Prevention Tips
- Key prevention measure 1
- Key prevention measure 2
- Additional tips as needed

## Useful Commands
- `kubectl describe pod <pod-name>` - Shows detailed pod status
- `kubectl logs <pod-name>` - Shows container logs
- Additional relevant commands

IMPORTANT: Use proper line breaks between sections and list items. Keep explanations clear and concise."""

        return prompt
