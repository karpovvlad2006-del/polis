"""Клиент GigaChat для публичного деплоя: ключ из secrets/env, российские CA, ретраи.
Ключ никогда не логируется и не попадает в репозиторий."""
from __future__ import annotations

import os
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

import requests
import urllib3
from dotenv import load_dotenv

OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
API_URL = "https://gigachat.devices.sberbank.ru/api/v1"
SECRET_KEYS = ("GIGACHAT_AUTH_KEY", "GIGACHAT_SCOPE", "GIGACHAT_MODEL", "GIGACHAT_EMBED_MODEL",
               "GIGACHAT_VERIFY_SSL", "GIGACHAT_CA_BUNDLE", "PUBLIC_URL")


def _bootstrap() -> None:
    """Streamlit secrets (облако) → переменные окружения. Локально работает .env."""
    load_dotenv()
    try:
        import streamlit as st
        for k in SECRET_KEYS:
            if os.getenv(k):
                continue
            try:
                v = st.secrets.get(k)
            except Exception:
                v = None
            if v:
                os.environ[k] = str(v)
    except Exception:
        pass


_bootstrap()


class GigaChatError(RuntimeError):
    """Человекочитаемая ошибка для UI."""


def _env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _ca_bundle() -> Any:
    """Системный бандл + корень НУЦ Минцифры, если пакет установлен."""
    path = os.getenv("GIGACHAT_CA_BUNDLE")
    if path and os.path.exists(path):
        return path
    try:
        import russian_trusted_root_ca
        return russian_trusted_root_ca.certs.where()
    except Exception:
        return None


@dataclass
class GigaChatClient:
    auth_key: str = field(default_factory=lambda: os.getenv("GIGACHAT_AUTH_KEY", "").strip())
    scope: str = field(default_factory=lambda: os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS"))
    model: str = field(default_factory=lambda: os.getenv("GIGACHAT_MODEL", "GigaChat"))
    embed_model: str = field(default_factory=lambda: os.getenv("GIGACHAT_EMBED_MODEL", "Embeddings"))
    verify_ssl: bool = field(default_factory=lambda: _env_bool("GIGACHAT_VERIFY_SSL", False))
    timeout: int = 60

    _token: str | None = field(default=None, repr=False)
    _expires_at: float = field(default=0.0, repr=False)
    last_usage: dict[str, int] = field(default_factory=dict, repr=False)
    total_tokens: int = 0

    def __post_init__(self) -> None:
        bundle = _ca_bundle()
        if bundle:
            self._verify: Any = bundle
        else:
            self._verify = self.verify_ssl
        if self._verify is False:
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    @property
    def mock(self) -> bool:
        return not self.auth_key

    # ---------- токен ----------
    def _ensure_token(self) -> str:
        if self.mock:
            raise GigaChatError("Ключ не задан: добавь GIGACHAT_AUTH_KEY в secrets или .env")
        if self._token and time.time() < self._expires_at - 60:
            return self._token
        headers = {"Authorization": f"Basic {self.auth_key}", "RqUID": str(uuid.uuid4()),
                   "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}
        last = ""
        for attempt in range(3):
            try:
                r = requests.post(OAUTH_URL, headers=headers, data={"scope": self.scope},
                                  verify=self._verify, timeout=30)
            except requests.RequestException as e:
                last = f"Сеть/OAuth недоступны: {e}"
                time.sleep(1.5 * (attempt + 1))
                continue
            if r.status_code == 401:
                raise GigaChatError("401: неверный Authorization key или scope (PERS/B2B/CORP).")
            if r.status_code == 200:
                data = r.json()
                self._token = data["access_token"]
                self._expires_at = float(data.get("expires_at", 0)) / 1000 or time.time() + 1800
                return self._token
            last = f"OAuth {r.status_code}: {r.text[:180]}"
            time.sleep(1.5 * (attempt + 1))
        raise GigaChatError(last or "OAuth недоступен")

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._ensure_token()}",
                "Accept": "application/json", "Content-Type": "application/json"}

    def _post(self, path: str, payload: dict) -> dict:
        url = f"{API_URL}{path}"
        refreshed = False
        last = ""
        for attempt in range(4):
            try:
                r = requests.post(url, headers=self._headers(), json=payload,
                                  verify=self._verify, timeout=self.timeout)
            except requests.RequestException as e:
                last = f"Сбой сети: {e}"
                time.sleep(1.2 * (attempt + 1))
                continue
            if r.status_code == 401 and not refreshed:
                self._token, refreshed = None, True
                continue
            if r.status_code == 200:
                return r.json()
            last = f"API {r.status_code}: {r.text[:180]}"
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(1.5 * (attempt + 1))
                continue
            raise GigaChatError(last)
        raise GigaChatError(last or "API недоступен")

    # ---------- публичные методы ----------
    def chat(self, messages: list[dict], temperature: float = 0.4, max_tokens: int = 900) -> str:
        if self.mock:
            return ("[MOCK] Ключ не подключён. Здесь будет сократический вопрос Дельты: "
                    "«Что в этом условии мешает применить правило сразу?»")
        data = self._post("/chat", {"model": self.model, "messages": messages,
                                    "temperature": temperature, "max_tokens": max_tokens, "stream": False})
        self.last_usage = data.get("usage", {}) or {}
        self.total_tokens += int(self.last_usage.get("total_tokens", 0))
        return data["choices"][0]["message"]["content"]

    def embeddings(self, texts: list[str]) -> list[list[float]]:
        if self.mock:
            raise GigaChatError("Эмбеддинги недоступны в MOCK-режиме.")
        data = self._post("/embeddings", {"model": self.embed_model, "input": texts})
        return [item["embedding"] for item in data["data"]]

    def models(self) -> list[str]:
        if self.mock:
            return ["MOCK"]
        r = requests.get(f"{API_URL}/models", headers=self._headers(), verify=self._verify, timeout=30)
        if r.status_code != 200:
            raise GigaChatError(f"/models {r.status_code}: {r.text[:180]}")
        return [m["id"] for m in r.json().get("data", [])]

    def healthcheck(self) -> dict:
        t0 = time.perf_counter()
        try:
            ids = self.models()
            return {"ok": True, "mode": "MOCK" if self.mock else "LIVE",
                    "latency_ms": round((time.perf_counter() - t0) * 1000),
                    "models": ids, "model_in_use": self.model,
                    "tls": "НУЦ Минцифры" if isinstance(self._verify, str) else "dev"}
        except GigaChatError as e:
            return {"ok": False, "mode": "MOCK" if self.mock else "LIVE", "error": str(e),
                    "latency_ms": round((time.perf_counter() - t0) * 1000)}