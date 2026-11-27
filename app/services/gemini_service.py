import base64
import hashlib
import json
import os
from pathlib import Path
from typing import Optional

import google.generativeai as genai
import httpx
from cryptography.fernet import Fernet, InvalidToken
from dotenv import load_dotenv

from app.utils.prompt_builder import build_system_prompt

load_dotenv()

# Backend-only encrypted key store path (never exposed via /static or chat tables)
_KEYS_FILE = Path(__file__).resolve().parents[2] / ".vortex_user_keys.json"

PROVIDERS = {
    "gemini": {
        "label": "Google Gemini",
        "default_model": "gemini-3.1-flash-lite",
        "models": [
            {"id": "gemini-3.1-flash-lite", "label": "Gemini 3.1 Flash Lite"},
            {"id": "gemini-2.5-flash", "label": "Gemini 2.5 Flash"},
            {"id": "gemini-2.5-flash-lite", "label": "Gemini 2.5 Flash Lite"},
            {"id": "gemini-3.8-flash", "label": "Gemini 3.8 Flash"},
        ],
    },
    "groq": {
        "label": "Groq",
        "default_model": "llama-3.3-70b-versatile",
        "models": [
            {"id": "llama-3.3-70b-versatile", "label": "Llama 3.3 70B Versatile"},
            {"id": "llama-3.1-8b-instant", "label": "Llama 3.1 8B Instant"},
        ],
    },
}


def _get_fernet() -> Fernet:
    load_dotenv(override=True)
    secret = (
        os.getenv("VORTEX_KEY_SECRET")
        or os.getenv("SUPABASE_ANON_KEY")
        or "vortex-local-key-secret"
    )
    digest = hashlib.sha256(secret.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _load_keys_store() -> dict:
    if not _KEYS_FILE.is_file():
        return {}
    try:
        return json.loads(_KEYS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_keys_store(data: dict) -> None:
    _KEYS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _mask_key(api_key: str) -> str:
    k = api_key.strip()
    if len(k) <= 8:
        return "••••"
    return f"{k[:4]}...{k[-4:]}"


def save_user_api_key(user_id: str, provider: str, api_key: str) -> str:
    """Encrypt and store a user's API key on the backend; returns masked preview."""
    if provider not in PROVIDERS:
        raise ValueError(f"Unsupported provider: {provider}")
    cleaned = (api_key or "").strip()
    if len(cleaned) < 8:
        raise ValueError("API key looks too short.")

    token = _get_fernet().encrypt(cleaned.encode("utf-8")).decode("utf-8")
    store = _load_keys_store()
    user_entry = store.get(user_id, {})
    user_entry[provider] = token
    store[user_id] = user_entry
    _save_keys_store(store)
    return _mask_key(cleaned)


def delete_user_api_key(user_id: str, provider: str) -> bool:
    """Remove a user's stored API key for the given provider."""
    if provider not in PROVIDERS:
        raise ValueError(f"Unsupported provider: {provider}")
    store = _load_keys_store()
    user_entry = store.get(user_id, {})
    removed = provider in user_entry
    user_entry.pop(provider, None)
    if user_entry:
        store[user_id] = user_entry
    else:
        store.pop(user_id, None)
    _save_keys_store(store)
    return removed


def _get_user_api_key(user_id: Optional[str], provider: str) -> Optional[str]:
    if not user_id:
        return None
    store = _load_keys_store()
    encrypted = store.get(user_id, {}).get(provider)
    if not encrypted:
        return None
    try:
        return _get_fernet().decrypt(encrypted.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return None


def _get_server_api_key(provider: str) -> Optional[str]:
    load_dotenv(override=True)
    if provider == "gemini":
        key = os.getenv("GEMINI_API_KEY", "").strip()
        if key and key != "your_gemini_api_key_here":
            return key
    elif provider == "groq":
        key = os.getenv("GROQ_API_KEY", "").strip()
        if key and key != "your_groq_api_key_here":
            return key
    return None


def resolve_api_key(user_id: Optional[str], provider: str) -> Optional[str]:
    """Return user's personal key first, else server .env default key."""
    return _get_user_api_key(user_id, provider) or _get_server_api_key(provider)


def get_provider_statuses(user_id: Optional[str]) -> list[dict]:
    """Return providers, supported models, and masked key status (never raw keys)."""
    result = []
    for pid, meta in PROVIDERS.items():
        user_key = _get_user_api_key(user_id, pid)
        server_key = _get_server_api_key(pid)
        result.append({
            "id": pid,
            "label": meta["label"],
            "default_model": meta["default_model"],
            "models": meta["models"],
            "has_user_key": bool(user_key),
            "masked_user_key": _mask_key(user_key) if user_key else None,
            "has_server_key": bool(server_key),
            "configured": bool(user_key or server_key),
        })
    return result


def _call_gemini(user_message: str, topic: str, model_name: str, api_key: str) -> dict:
    try:
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel(
            model_name=model_name,
            system_instruction=build_system_prompt(topic),
        )
        response = model.generate_content(user_message)
        return {
            "status": "success",
            "response": response.text,
            "topic": topic,
        }
    except Exception as e:
        error_msg = str(e).lower()
        if "quota" in error_msg or "rate limit" in error_msg or "429" in error_msg:
            return {
                "status": "error",
                "error_type": "rate_limit",
                "response": "⚠️ Gemini rate limit or quota reached. Please wait a moment or try another Gemini model.",
            }
        if ("invalid" in error_msg and "key" in error_msg) or "api_key_invalid" in error_msg or "401" in error_msg or "403" in error_msg:
            return {
                "status": "error",
                "error_type": "invalid_api_key",
                "response": "❌ Invalid Gemini API key. Please check or update your Gemini key in API Settings.",
            }
        if "timeout" in error_msg or "deadline" in error_msg:
            return {
                "status": "error",
                "error_type": "timeout",
                "response": "⏱️ Gemini request timed out. Please try again.",
            }
        if "503" in error_msg or "unavailable" in error_msg:
            return {
                "status": "error",
                "error_type": "service_unavailable",
                "response": "🔧 Gemini service is temporarily unavailable. Please try again later.",
            }
        if "network" in error_msg or "connection" in error_msg:
            return {
                "status": "error",
                "error_type": "network_error",
                "response": "🌐 Network error connecting to Gemini. Please check your internet connection.",
            }
        return {
            "status": "error",
            "error_type": "unknown",
            "response": "❌ Something went wrong with Gemini. Please try again later.",
        }


def _call_groq(user_message: str, topic: str, model_name: str, api_key: str) -> dict:
    try:
        with httpx.Client(timeout=25.0) as client:
            resp = client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model_name,
                    "messages": [
                        {"role": "system", "content": build_system_prompt(topic)},
                        {"role": "user", "content": user_message},
                    ],
                },
            )
        if resp.status_code == 200:
            data = resp.json()
            text = data["choices"][0]["message"]["content"]
            return {
                "status": "success",
                "response": text,
                "topic": topic,
            }
        if resp.status_code in (401, 403):
            return {
                "status": "error",
                "error_type": "invalid_api_key",
                "response": "❌ Invalid Groq API key. Please check or update your Groq key in API Settings.",
            }
        if resp.status_code == 429:
            return {
                "status": "error",
                "error_type": "rate_limit",
                "response": "⚠️ Groq rate limit or quota reached. Please wait a moment and try again.",
            }
        if resp.status_code in (500, 502, 503, 504):
            return {
                "status": "error",
                "error_type": "service_unavailable",
                "response": "🔧 Groq service is temporarily unavailable. Please try again later.",
            }
        return {
            "status": "error",
            "error_type": "unknown",
            "response": f"❌ Groq returned an unexpected error ({resp.status_code}). Please try again.",
        }
    except httpx.TimeoutException:
        return {
            "status": "error",
            "error_type": "timeout",
            "response": "⏱️ Groq request timed out. Please try again.",
        }
    except httpx.RequestError:
        return {
            "status": "error",
            "error_type": "network_error",
            "response": "🌐 Network error connecting to Groq. Please check your internet connection.",
        }
    except Exception:
        return {
            "status": "error",
            "error_type": "unknown",
            "response": "❌ Something went wrong with Groq. Please try again later.",
        }


def get_ai_response(
    user_message: str,
    topic: str = "general",
    provider: str = "gemini",
    model: Optional[str] = None,
    user_id: Optional[str] = None,
) -> dict:
    """
    Core function to call the selected AI provider (Gemini or Groq) with a structured system prompt.
    Handles all error scenarios gracefully and never silently switches providers.
    """
    # --- Handle empty input (Q4: Empty input) ---
    if not user_message or user_message.strip() == "":
        return {
            "status": "error",
            "error_type": "empty_input",
            "response": "⚠️ Please enter a message. I need some input to help you!",
        }

    # --- Handle very short / gibberish input (Q4: Invalid input) ---
    if len(user_message.strip()) < 3:
        return {
            "status": "error",
            "error_type": "invalid_input",
            "response": "⚠️ Your message is too short. Could you please provide more details?",
        }

    provider_key = (provider or "gemini").lower().strip()
    if provider_key not in PROVIDERS:
        return {
            "status": "error",
            "error_type": "invalid_provider",
            "response": f"❌ Unsupported AI provider: {provider}. Please select Google Gemini or Groq.",
        }

    valid_models = {m["id"] for m in PROVIDERS[provider_key]["models"]}
    selected_model = model if (model and model in valid_models) else PROVIDERS[provider_key]["default_model"]

    api_key = resolve_api_key(user_id, provider_key)
    if not api_key:
        label = PROVIDERS[provider_key]["label"]
        return {
            "status": "error",
            "error_type": "api_config_error",
            "response": f"❌ {label} API key not configured. Open API Key Settings to add your {label} key.",
        }

    if provider_key == "gemini":
        return _call_gemini(user_message, topic, selected_model, api_key)
    return _call_groq(user_message, topic, selected_model, api_key)
