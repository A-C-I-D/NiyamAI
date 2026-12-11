"""Provider-agnostic LLM adapter.

The LLM is used for language tasks only: parsing free-text building
descriptions and writing grounded explanations. It never decides numerical
compliance. Every explanation prompt is restricted to retrieved evidence, and
failures fall back silently to deterministic template text.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

import requests

from .. import config
from ..db import Database


@dataclass
class LLMConfig:
    provider: str = "ollama"
    model: str = "qwen3.5:9b"
    base_url: str = "http://localhost:11434"
    api_key: str = ""
    timeout: int = 120

    @property
    def available(self) -> bool:
        if self.provider == "ollama":
            return bool(self.base_url)
        if self.provider in ("openai", "openai-compatible", "lmstudio"):
            return bool(self.base_url)
        return False


def load_llm_config(db: Database) -> LLMConfig:
    env = config.llm_settings()
    provider = (env.get("provider") or db.get_setting("llm_provider", "ollama") or "ollama").lower()
    model = env.get("model") or db.get_setting("llm_model", "qwen3.5:9b")
    base_url = env.get("base_url") or db.get_setting("llm_base_url", "http://localhost:11434")
    api_key = env.get("api_key") or db.get_setting("llm_api_key", "")
    timeout_value = env.get("timeout") or db.get_setting("llm_timeout", "120") or "120"
    try:
        timeout = int(timeout_value)
    except (TypeError, ValueError):
        timeout = 120
    return LLMConfig(provider=provider, model=model or "qwen3.5:9b",
                     base_url=base_url or "http://localhost:11434",
                     api_key=api_key or "", timeout=timeout)


class LLMClient:
    def __init__(self, cfg: LLMConfig):
        self.cfg = cfg

    @classmethod
    def from_db(cls, db: Database) -> "LLMClient":
        return cls(load_llm_config(db))

    @property
    def available(self) -> bool:
        return self.cfg.available

    def _chat_ollama(self, messages: list[dict], json_mode: bool) -> str:
        base = self.cfg.base_url.rstrip("/")
        if not base.startswith("http"):
            base = "http://localhost:11434"
        if base.endswith("/api"):
            base = base[:-4]
        response = requests.post(
            f"{base}/api/chat",
            json={
                "model": self.cfg.model,
                "messages": messages,
                "stream": False,
                "format": "json" if json_mode else "",
                "options": {"temperature": 0.1},
            },
            timeout=self.cfg.timeout,
        )
        response.raise_for_status()
        data = response.json()
        return (data.get("message") or {}).get("content", "")

    def _chat_openai(self, messages: list[dict], json_mode: bool) -> str:
        base = self.cfg.base_url.rstrip("/")
        if not base.endswith("/v1") and "/chat/completions" not in base:
            base += "/v1"
        url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.cfg.api_key:
            headers["Authorization"] = f"Bearer {self.cfg.api_key}"
        payload: dict[str, Any] = {
            "model": self.cfg.model,
            "messages": messages,
            "temperature": 0.1,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        response = requests.post(url, headers=headers, json=payload, timeout=self.cfg.timeout)
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"]

    def chat(self, messages: list[dict], json_mode: bool = False) -> str:
        if not self.available:
            raise RuntimeError("No LLM provider is configured.")
        if self.cfg.provider == "ollama":
            return self._chat_ollama(messages, json_mode)
        return self._chat_openai(messages, json_mode)

    # ---------------------------------------------------------------- helpers
    def extract_json(self, system: str, user: str) -> dict[str, Any]:
        raw = self.chat(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            json_mode=True,
        )
        text = raw.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)
        try:
            data = json.loads(text)
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", text, re.S)
            if match:
                try:
                    return json.loads(match.group(0))
                except json.JSONDecodeError:
                    return {}
        return {}

    def explain_compliance(self, result: dict[str, Any], context: dict[str, Any]) -> str:
        """Grounded explanation. Only evidence supplied here may be cited."""
        if not self.available:
            return ""
        evidence = []
        for item in result.get("evidence", [])[:3]:
            evidence.append({
                "document": item.get("document_title"),
                "clause": item.get("clause"),
                "page": item.get("page"),
                "text": (item.get("text") or item.get("quote") or "")[:1200],
            })
        payload = {
            "building_context": context,
            "rule": {
                "id": result.get("rule_id"),
                "title": result.get("title"),
                "status": result.get("status"),
                "proposed": result.get("proposed_display"),
                "required": result.get("required_display"),
                "comparison": result.get("comparison"),
            },
            "evidence": evidence,
        }
        system = (
            "You are a regulatory compliance explainer for the Maharashtra UDCPR. "
            "Use ONLY the evidence supplied in the user message. Do not add any "
            "regulation, clause, number or requirement that is not present there. "
            "If the evidence is insufficient, say so explicitly. Do not change the "
            "compliance verdict; explain it. Write 2-4 sentences in plain professional "
            "English and mention the source document and clause when available."
        )
        try:
            text = self.chat([
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(payload, default=str)},
            ])
            return text.strip()
        except Exception:
            return ""
