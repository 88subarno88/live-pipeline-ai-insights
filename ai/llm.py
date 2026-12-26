"""Minimal client for any OpenAI-compatible chat endpoint.

Default: a local Ollama server (free, nothing leaves the machine).
Override with LLM_BASE_URL / LLM_MODEL / LLM_API_KEY to use another
OpenAI-compatible provider.
"""
import os
import re

import requests

BASE_URL = os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1").rstrip("/")
MODEL = os.environ.get("LLM_MODEL", "qwen2.5-coder:7b")
API_KEY = os.environ.get("LLM_API_KEY", "ollama")


def chat(messages: list[dict], temperature: float = 0.0, timeout: int = 180) -> str:
    resp = requests.post(
        f"{BASE_URL}/chat/completions",
        headers={"Authorization": f"Bearer {API_KEY}"},
        json={"model": MODEL, "messages": messages, "temperature": temperature,
              "seed": 7},
        timeout=timeout,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def extract_sql(text: str) -> str:
    """Pull the SQL out of a reply that may wrap it in ``` fences or prose."""
    fenced = re.findall(r"```(?:sql|duckdb)?\s*(.*?)```", text, flags=re.S | re.I)
    if fenced:
        return fenced[0].strip()
    m = re.search(r"\b(with|select)\b.*", text, flags=re.S | re.I)
    return m.group(0).strip() if m else text.strip()


def is_available() -> bool:
    try:
        requests.get(f"{BASE_URL}/models", headers={"Authorization": f"Bearer {API_KEY}"},
                     timeout=3).raise_for_status()
        return True
    except Exception:
        return False
