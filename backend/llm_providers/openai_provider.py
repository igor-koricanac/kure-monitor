import aiohttp
import logging
from typing import Dict, List, Optional
from .base import LLMProvider, LLMResponse

logger = logging.getLogger(__name__)


class OpenAIProvider(LLMProvider):
    """OpenAI GPT provider"""

    # Subclasses targeting OpenAI-compatible APIs can override this.
    API_URL = "https://api.openai.com/v1/chat/completions"

    def __init__(
        self,
        api_key: str,
        model: str = None,
        base_url: str = None,
        reasoning_effort: Optional[str] = None,
        proxy_url: Optional[str] = None,
        tls_verify: bool = True,
    ):
        super().__init__(
            api_key=api_key,
            model=model,
            base_url=base_url,
            reasoning_effort=reasoning_effort,
            proxy_url=proxy_url,
            tls_verify=tls_verify,
        )
        if self.base_url:
            self.API_URL = f"{self.base_url.rstrip('/')}/chat/completions"

    @property
    def provider_name(self) -> str:
        return "openai"

    @property
    def default_model(self) -> str:
        return "gpt-5.5-mini"

    async def generate_solution(
        self,
        failure_reason: str,
        failure_message: Optional[str] = None,
        events: List[Dict] = None,
        container_statuses: List[Dict] = None,
        pod_context: Dict = None,
        custom_instructions: Optional[str] = None,
    ) -> LLMResponse:
        """Generate solution using OpenAI API"""
        prompt = self._build_prompt(
            failure_reason,
            failure_message,
            events,
            container_statuses,
            pod_context,
            custom_instructions=custom_instructions,
        )

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        payload = {
            "model": self.model,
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
            session = await self._get_session()
            async with session.post(
                self.API_URL, headers=headers, json=payload, **self._proxy_kwargs()
            ) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"OpenAI API error {response.status}: {error_text}")
                    raise Exception(f"OpenAI API error: {response.status}")

                data = await response.json()
                content = data["choices"][0]["message"]["content"]
                tokens_used = data.get("usage", {}).get("total_tokens")

                return LLMResponse(
                    content=content,
                    provider=self.provider_name,
                    model=self.model,
                    tokens_used=tokens_used,
                )

        except Exception as e:
            logger.error(f"Error calling OpenAI API: {e}")
            # Re-raise to let solution engine use its better fallback
            raise

    async def generate_raw(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        """Generate a raw response with custom prompts using OpenAI API"""
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        payload = {
            "model": self.model,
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
            session = await self._get_session()
            async with session.post(
                self.API_URL, headers=headers, json=payload, **self._proxy_kwargs()
            ) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"OpenAI API error {response.status}: {error_text}")
                    raise Exception(f"OpenAI API error: {response.status}")

                data = await response.json()
                content = data["choices"][0]["message"]["content"]
                tokens_used = data.get("usage", {}).get("total_tokens")

                return LLMResponse(
                    content=content,
                    provider=self.provider_name,
                    model=self.model,
                    tokens_used=tokens_used,
                )

        except Exception as e:
            logger.error(f"Error calling OpenAI API (generate_raw): {e}")
            raise
