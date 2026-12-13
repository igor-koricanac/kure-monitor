import logging
from typing import Optional
from llm_providers import (
    LLMProvider,
    OpenAIProvider,
    AnthropicProvider,
    GroqProvider,
    GeminiProvider,
    OllamaProvider,
    CopilotProvider,
)

logger = logging.getLogger(__name__)


class LLMFactory:
    """Factory for creating LLM providers based on configuration"""

    SUPPORTED_PROVIDERS = {
        "openai": OpenAIProvider,
        "anthropic": AnthropicProvider,
        "claude": AnthropicProvider,  # Alias for anthropic
        "groq": GroqProvider,
        "groq_cloud": GroqProvider,  # Alias for groq
        "gemini": GeminiProvider,
        "google": GeminiProvider,  # Alias for gemini
        "ollama": OllamaProvider,
        "copilot": CopilotProvider,
        "github": CopilotProvider,  # Alias for copilot
        "github_models": CopilotProvider,  # Alias for copilot
        "custom_local": OpenAIProvider,
    }

    @classmethod
    def create_provider(
        self,
        provider_name: str,
        api_key: str,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
        reasoning_effort: Optional[str] = None,
        proxy_url: Optional[str] = None,
        tls_verify: bool = True,
    ) -> LLMProvider:
        """Create an LLM provider instance"""
        provider_name = provider_name.lower()

        if provider_name not in self.SUPPORTED_PROVIDERS:
            raise ValueError(
                f"Unsupported provider: {provider_name}. "
                f"Supported providers: {list(self.SUPPORTED_PROVIDERS.keys())}"
            )

        provider_class = self.SUPPORTED_PROVIDERS[provider_name]
        effective_base_url = base_url
        if provider_name == "github_models" and not effective_base_url:
            effective_base_url = CopilotProvider.GITHUB_MODELS_BASE_URL

        kwargs = {"api_key": api_key, "model": model}
        if effective_base_url:
            kwargs["base_url"] = effective_base_url
        if reasoning_effort and issubclass(provider_class, OpenAIProvider):
            kwargs["reasoning_effort"] = reasoning_effort
        provider = provider_class(**kwargs)
        if reasoning_effort:
            provider.reasoning_effort = reasoning_effort.strip().lower() or None
        if proxy_url:
            raw_proxy = proxy_url.strip() or None
            if raw_proxy and "://" not in raw_proxy:
                raw_proxy = f"http://{raw_proxy}"
            provider.proxy_url = raw_proxy
        provider.tls_verify = True if tls_verify is None else bool(tls_verify)
        return provider

    @classmethod
    def get_supported_providers(self) -> list:
        """Get list of supported provider names"""
        return list(self.SUPPORTED_PROVIDERS.keys())