import aiohttp
import logging
from typing import Dict, List, Optional
from .base import LLMProvider, LLMResponse

logger = logging.getLogger(__name__)


class GroqProvider(LLMProvider):
    """Groq Cloud provider"""
    
    @property
    def provider_name(self) -> str:
        return "groq"
    
    @property
    def default_model(self) -> str:
        return "llama-3.3-70b-versatile"
    
    async def generate_solution(
        self,
        failure_reason: str,
        failure_message: Optional[str] = None,
        events: List[Dict] = None,
        container_statuses: List[Dict] = None,
        pod_context: Dict = None,
        custom_instructions: Optional[str] = None,
    ) -> LLMResponse:
        """Generate solution using Groq API"""
        prompt = self._build_prompt(
            failure_reason,
            failure_message,
            events,
            container_statuses,
            pod_context,
            custom_instructions=custom_instructions,
        )

        system_content = "You are a Kubernetes expert providing concise, actionable solutions for pod failures."
        if custom_instructions and custom_instructions.strip():
            system_content += f"\n\nCustom Instructions:\n{custom_instructions.strip()}"

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": system_content
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            "max_tokens": 1000,
            "temperature": 0.1
        }
        
        try:
            session = await self._get_session()
            async with session.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers=headers,
                json=payload,
                **self._proxy_kwargs(),
            ) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"Groq API error {response.status}: {error_text}")
                    raise Exception(f"Groq API error: {response.status}")
                    
                data = await response.json()
                content = data["choices"][0]["message"]["content"]
                tokens_used = data.get("usage", {}).get("total_tokens")
                    
                return LLMResponse(
                    content=content,
                    provider=self.provider_name,
                    model=self.model,
                    tokens_used=tokens_used
                )
        
        except Exception as e:
            logger.error(f"Error calling Groq API: {e}")
            # Re-raise to let solution engine use its better fallback
            raise

    async def generate_raw(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        """Generate a raw response with custom prompts using Groq API"""
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "max_tokens": 2000,
            "temperature": 0.1
        }

        try:
            session = await self._get_session()
            async with session.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers=headers,
                json=payload,
                **self._proxy_kwargs(),
            ) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"Groq API error {response.status}: {error_text}")
                    raise Exception(f"Groq API error: {response.status}")

                data = await response.json()
                content = data["choices"][0]["message"]["content"]
                tokens_used = data.get("usage", {}).get("total_tokens")

                return LLMResponse(
                    content=content,
                    provider=self.provider_name,
                    model=self.model,
                    tokens_used=tokens_used
                )

        except Exception as e:
            logger.error(f"Error calling Groq API (generate_raw): {e}")
            raise