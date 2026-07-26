"""
Unified Local LLM Client.
Provides a single interface for connecting to Ollama, LM Studio,
or any OpenAI-compatible local LLM endpoint.
"""

import json
import logging
from typing import Dict, Any, Optional, List

logger = logging.getLogger("smartbuilding.llm")


class LocalLLM:
    """
    Unified LLM client supporting multiple local inference backends:
    - Ollama (default, port 11434)
    - LM Studio (port 1234)
    - Any OpenAI-compatible endpoint
    """

    PROVIDERS = {
        "ollama": {
            "generate_url": "{base_url}/api/generate",
            "chat_url": "{base_url}/api/chat",
            "models_url": "{base_url}/api/tags"
        },
        "lmstudio": {
            "chat_url": "{base_url}/v1/chat/completions",
            "models_url": "{base_url}/v1/models"
        },
        "openai_compatible": {
            "chat_url": "{base_url}/v1/chat/completions",
            "models_url": "{base_url}/v1/models"
        }
    }

    def __init__(self, provider: str = "ollama",
                 base_url: str = "http://localhost:11434",
                 model: str = "llama3:latest",
                 timeout: float = 5.0,
                 temperature: float = 0.1):
        self.provider = provider
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.temperature = temperature
        self.available: Optional[bool] = None
        self._urls = self.PROVIDERS.get(provider, self.PROVIDERS["ollama"])

    def check_availability(self) -> bool:
        """Checks if the LLM server is running and responsive."""
        import requests
        try:
            models_url = self._urls["models_url"].format(base_url=self.base_url)
            response = requests.get(models_url, timeout=2.0)
            self.available = response.status_code == 200
            if self.available:
                logger.info("LLM server available at %s (model: %s)", self.base_url, self.model)
            return self.available
        except Exception as e:
            logger.warning("LLM server not available: %s", str(e))
            self.available = False
            return False

    def generate(self, prompt: str, system_prompt: str = "",
                 format_json: bool = True) -> Optional[Dict[str, Any]]:
        """
        Sends a prompt to the LLM and returns parsed JSON response.

        Args:
            prompt: User prompt with telemetry context.
            system_prompt: System instructions for the LLM.
            format_json: If True, requests JSON-formatted output.

        Returns:
            Parsed JSON dict from LLM response, or None on failure.
        """
        import requests

        if self.available is False:
            return None

        try:
            if self.provider == "ollama":
                return self._generate_ollama(prompt, system_prompt, format_json)
            else:
                return self._generate_openai_compatible(prompt, system_prompt, format_json)
        except requests.exceptions.Timeout:
            logger.warning("LLM request timed out after %.1fs", self.timeout)
            return None
        except requests.exceptions.ConnectionError:
            logger.warning("LLM server connection refused")
            self.available = False
            return None
        except Exception as e:
            logger.error("LLM generation error: %s", str(e))
            return None

    def _generate_ollama(self, prompt: str, system_prompt: str,
                         format_json: bool) -> Optional[Dict[str, Any]]:
        """Generates response using Ollama API."""
        import requests

        url = self._urls["generate_url"].format(base_url=self.base_url)
        payload = {
            "model": self.model,
            "prompt": prompt,
            "system": system_prompt,
            "stream": False,
            "options": {
                "temperature": self.temperature,
                "num_predict": 512
            }
        }
        if format_json:
            payload["format"] = "json"

        response = requests.post(url, json=payload, timeout=self.timeout)

        if response.status_code == 200:
            self.available = True
            data = response.json()
            response_text = data.get("response", "")

            if format_json:
                try:
                    return json.loads(response_text)
                except json.JSONDecodeError:
                    logger.warning("LLM returned non-JSON: %s", response_text[:100])
                    return None
            return {"response": response_text}

        logger.warning("Ollama returned status %d", response.status_code)
        return None

    def _generate_openai_compatible(self, prompt: str, system_prompt: str,
                                     format_json: bool) -> Optional[Dict[str, Any]]:
        """Generates response using OpenAI-compatible chat API."""
        import requests

        url = self._urls["chat_url"].format(base_url=self.base_url)
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": 512
        }
        if format_json:
            payload["response_format"] = {"type": "json_object"}

        response = requests.post(url, json=payload, timeout=self.timeout)

        if response.status_code == 200:
            self.available = True
            data = response.json()
            content = data.get("choices", [{}])[0].get("message", {}).get("content", "")

            if format_json:
                try:
                    return json.loads(content)
                except json.JSONDecodeError:
                    logger.warning("LLM returned non-JSON: %s", content[:100])
                    return None
            return {"response": content}

        logger.warning("LLM API returned status %d", response.status_code)
        return None

    def list_models(self) -> List[str]:
        """Lists available models on the LLM server."""
        import requests
        try:
            models_url = self._urls["models_url"].format(base_url=self.base_url)
            response = requests.get(models_url, timeout=2.0)
            if response.status_code == 200:
                data = response.json()
                if self.provider == "ollama":
                    return [m["name"] for m in data.get("models", [])]
                else:
                    return [m["id"] for m in data.get("data", [])]
        except Exception:
            pass
        return []
