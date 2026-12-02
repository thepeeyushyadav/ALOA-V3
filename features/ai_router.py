"""
ALOA V3 — Centralized Multi-Provider AI Key Router
Provides thread-safe round-robin API key cycling, quota/error cooldowns,
and priority-ordered cross-provider failover for all ALOA features.
"""

import json
import os
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

try:
    from dotenv import load_dotenv
    _PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    _ENV_PATH = os.path.join(_PROJECT_ROOT, ".env")
    if os.path.isfile(_ENV_PATH):
        load_dotenv(_ENV_PATH, override=False)
except Exception:
    pass

try:
    from google import genai as _genai
except ImportError:
    _genai = None


# ══════════════════════════════════════════════════════════
# VERIFIED MODEL LISTS (2026 Live Endpoints)
# ══════════════════════════════════════════════════════════

GEMINI_MODELS: List[str] = [
    "gemini-3-flash-preview",
    "gemini-flash-lite-latest",
    "gemini-flash-latest",
    "gemini-3.8-flash",
]

GROQ_MODELS: List[str] = [
    "openai/gpt-oss-120b",
    "qwen/qwen3.8-27b",
    "openai/gpt-oss-20b",
]

OPENROUTER_MODELS: List[str] = [
    "openrouter/auto",
]

COHERE_MODELS: List[str] = [
    "command-a-03-2025",
    "command-r-08-2024",
    "command-r7b-12-2024",
]

MISTRAL_MODELS: List[str] = [
    "mistral-medium-latest",
    "codestral-latest",
    "ministral-14b-latest",
]

HUGGINGFACE_MODELS: List[str] = [
    "Qwen/Qwen3.8-27B",
    "meta-llama/Llama-3.1-8B-Instruct",
    "deepseek-ai/DeepSeek-V4.1-Flash-1017",
]

DEFAULT_MODELS: Dict[str, List[str]] = {
    "gemini": GEMINI_MODELS,
    "groq": GROQ_MODELS,
    "openrouter": OPENROUTER_MODELS,
    "cohere": COHERE_MODELS,
    "mistral": MISTRAL_MODELS,
    "huggingface": HUGGINGFACE_MODELS,
}


# ══════════════════════════════════════════════════════════
# FEATURE PRIORITY ROUTES: (provider, max_keys_to_cycle)
# ══════════════════════════════════════════════════════════

FEATURE_ROUTES: Dict[str, List[Tuple[str, int]]] = {
    "feature_1": [("groq", 3), ("openrouter", 2), ("gemini", 2), ("cohere", 2)],
    "feature_2": [("groq", 3), ("openrouter", 2), ("gemini", 2), ("cohere", 2)],
    "feature_4": [("gemini", 5), ("openrouter", 3), ("groq", 3), ("cohere", 2)],
    "feature_5": [("gemini", 5), ("groq", 3), ("openrouter", 2)],
    "feature_6": [("gemini", 5), ("openrouter", 5), ("groq", 4), ("cohere", 3), ("mistral", 3)],
    "feature_7": [("gemini", 5), ("openrouter", 5), ("groq", 5), ("cohere", 5), ("mistral", 5)],
    "feature_8": [("huggingface", 3), ("openrouter", 3), ("groq", 2), ("gemini", 2), ("cohere", 2)],
    "feature_9": [("gemini", 5), ("openrouter", 3), ("cohere", 3), ("groq", 3)],
    "feature_10": [("groq", 2), ("cohere", 2), ("openrouter", 2), ("gemini", 2)],
    "agent_brain": [("groq", 2), ("openrouter", 2), ("gemini", 2)],
}


# ══════════════════════════════════════════════════════════
# KEY LOADING & ROTATION STATE
# ══════════════════════════════════════════════════════════

_ENV_PATTERNS: Dict[str, List[str]] = {
    "gemini": [
        *[f"GEMINI_API_KEY_{i}" for i in range(1, 11)],
        "GEMINI_API_KEY",
        *[f"GEMINI_API_KEY_F5_{i}" for i in range(1, 6)],
    ],
    "groq": [
        *[f"GROQ_API_KEY_{i}" for i in range(1, 11)],
        "GROQ_API_KEY",
        "GROQ_API_KEY_F0",
    ],
    "openrouter": [
        *[f"OPENROUTER_API_KEY_{i}" for i in range(1, 11)],
        "OPENROUTER_API_KEY",
    ],
    "cohere": [
        *[f"COHERE_API_KEY_{i}" for i in range(1, 11)],
        "COHERE_API_KEY",
    ],
    "mistral": [
        *[f"MISTRAL_API_KEY_{i}" for i in range(1, 11)],
        "MISTRAL_API_KEY",
    ],
    "huggingface": [
        *[f"HF_API_KEY_{i}" for i in range(1, 11)],
        *[f"HUGGINGFACE_API_KEY_{i}" for i in range(1, 11)],
        "HUGGINGFACE_API_KEY",
        "HF_API_KEY",
    ],
}

_STATE_LOCK = threading.Lock()
_CURSORS: Dict[Tuple[str, str], int] = {}
_COOLDOWNS: Dict[Tuple[str, str], float] = {}

DEFAULT_COOLDOWN_SEC = 60.0


def reset_router_state() -> None:
    """Reset round-robin cursors and key cooldowns (primarily for tests)."""
    with _STATE_LOCK:
        _CURSORS.clear()
        _COOLDOWNS.clear()


def _is_valid_key(val: Optional[str]) -> bool:
    if not val:
        return False
    s = val.strip()
    if not s:
        return False
    lower = s.lower()
    if lower.startswith("your_") or lower.endswith("_here"):
        return False
    return True


def get_keys(
    provider: str,
    limit: Optional[int] = None,
    extra_env_vars: Optional[Sequence[str]] = None,
    extra_keys: Optional[Sequence[str]] = None,
) -> List[str]:
    """
    Collect deduplicated API keys for `provider` from environment variables.
    If `limit` is provided, caps the returned pool size while keeping order.
    """
    provider = provider.lower().strip()
    env_names: List[str] = []
    if extra_env_vars:
        env_names.extend(extra_env_vars)
    env_names.extend(_ENV_PATTERNS.get(provider, []))

    seen = set()
    keys: List[str] = []

    if extra_keys:
        for raw in extra_keys:
            if _is_valid_key(raw):
                k = raw.strip()
                if k not in seen:
                    seen.add(k)
                    keys.append(k)

    for var in env_names:
        raw = os.environ.get(var, "")
        if _is_valid_key(raw):
            k = raw.strip()
            if k not in seen:
                seen.add(k)
                keys.append(k)

    if limit is not None and limit > 0:
        return keys[:limit]
    return keys


def _ordered_keys_for_call(keys: List[str], provider: str, feature_name: str) -> List[str]:
    """Return `keys` rotated by the round-robin cursor, prioritizing non-cooled-down keys."""
    if not keys:
        return []
    now = time.monotonic()
    slot = (feature_name, provider)
    with _STATE_LOCK:
        idx = _CURSORS.get(slot, 0) % len(keys)
        _CURSORS[slot] = (idx + 1) % len(keys)
        rotated = keys[idx:] + keys[:idx]
        ready = [k for k in rotated if _COOLDOWNS.get((provider, k), 0.0) <= now]
        cooled = [k for k in rotated if _COOLDOWNS.get((provider, k), 0.0) > now]
    return ready + cooled


def _mark_cooldown(provider: str, key: str, seconds: float = DEFAULT_COOLDOWN_SEC) -> None:
    with _STATE_LOCK:
        _COOLDOWNS[(provider, key)] = time.monotonic() + seconds


def _is_key_level_error(err_msg: str) -> bool:
    """True when error is caused by key quota, auth, billing, or rate limit."""
    low = err_msg.lower()
    markers = (
        "429",
        "401",
        "402",
        "403",
        "quota",
        "rate",
        "resource has been exhausted",
        "resource_exhausted",
        "exceeded",
        "unauthorized",
        "invalid api key",
        "api_key_invalid",
        "billing",
        "credits",
        "insufficient",
    )
    return any(m in low for m in markers)


# ══════════════════════════════════════════════════════════
# LOW-LEVEL PROVIDER ADAPTERS
# ══════════════════════════════════════════════════════════

def _http_post_json(url: str, headers: Dict[str, str], payload: Dict[str, Any], timeout: int) -> Dict[str, Any]:
    merged_headers = {
        "Content-Type": "application/json",
        "User-Agent": "ALOA-Agent/3.0",
        **headers,
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=merged_headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code}: {err_body[:300]}") from e


def _normalize_messages(
    messages: Sequence[Dict[str, str]], system_prompt: str = ""
) -> List[Dict[str, str]]:
    normalized: List[Dict[str, str]] = []
    if system_prompt:
        normalized.append({"role": "system", "content": system_prompt})
    for m in messages:
        role = m.get("role", "user")
        content = m.get("content", "")
        if role not in ("system", "user", "assistant"):
            role = "user"
        normalized.append({"role": role, "content": content})
    return normalized


def _call_openai_compat(
    url: str,
    api_key: str,
    model: str,
    messages: Sequence[Dict[str, str]],
    system_prompt: str,
    max_tokens: int,
    temperature: float,
    timeout: int,
    extra_headers: Optional[Dict[str, str]] = None,
) -> str:
    headers = {"Authorization": f"Bearer {api_key}", **(extra_headers or {})}
    payload: Dict[str, Any] = {
        "model": model,
        "messages": _normalize_messages(messages, system_prompt),
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    result = _http_post_json(url, headers, payload, timeout=timeout)
    choices = result.get("choices") or []
    if not choices:
        raise ValueError(f"Empty response choices: {result}")
    content = choices[0].get("message", {}).get("content", "")
    if content is None:
        return ""
    return str(content)


def _call_cohere_single(
    api_key: str,
    model: str,
    messages: Sequence[Dict[str, str]],
    system_prompt: str,
    max_tokens: int,
    temperature: float,
    timeout: int,
) -> str:
    headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}
    payload: Dict[str, Any] = {
        "model": model,
        "messages": _normalize_messages(messages, system_prompt),
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    result = _http_post_json("https://api.cohere.com/v2/chat", headers, payload, timeout=timeout)
    parts = result.get("message", {}).get("content", [])
    if isinstance(parts, list) and parts:
        texts = [p.get("text", "") for p in parts if isinstance(p, dict) and p.get("text")]
        if texts:
            return "".join(texts)
    if isinstance(result.get("text"), str):
        return result["text"]
    raise ValueError(f"Unexpected Cohere response: {result}")


def _call_gemini_single(
    api_key: str,
    model: str,
    messages: Sequence[Dict[str, str]],
    system_prompt: str,
    max_tokens: int,
    temperature: float,
    timeout: int,
) -> str:
    if len(messages) == 1 and messages[0].get("role", "user") == "user":
        prompt_text: Any = messages[0].get("content", "")
    else:
        prompt_text = "\n".join(
            f"{'User' if m.get('role') == 'user' else 'Assistant'}: {m.get('content', '')}"
            for m in messages
        )

    if _genai is not None:
        timeout_ms = max(5000, min(int(timeout * 1000), 30000))
        try:
            client = _genai.Client(
                api_key=api_key,
                http_options=_genai.types.HttpOptions(timeout=timeout_ms),
            )
        except TypeError:
            client = _genai.Client(api_key=api_key)
        cfg_kwargs: Dict[str, Any] = {"temperature": temperature, "max_output_tokens": max_tokens}
        if system_prompt:
            cfg_kwargs["system_instruction"] = system_prompt
        cfg = _genai.types.GenerateContentConfig(**cfg_kwargs)
        resp = client.models.generate_content(model=model, contents=prompt_text, config=cfg)
        if resp and getattr(resp, "text", None):
            return resp.text
        raise ValueError("Empty response from Gemini SDK.")

    # REST fallback if google-genai isn't installed
    contents = []
    for m in messages:
        role = "model" if m.get("role") == "assistant" else "user"
        contents.append({"role": role, "parts": [{"text": m.get("content", "")}]})
    body: Dict[str, Any] = {
        "contents": contents,
        "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
    }
    if system_prompt:
        body["systemInstruction"] = {"parts": [{"text": system_prompt}]}
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    result = _http_post_json(url, {}, body, timeout=timeout)
    candidates = result.get("candidates") or []
    if not candidates:
        raise ValueError(f"Empty Gemini candidates: {result}")
    parts = candidates[0].get("content", {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
    if not text:
        raise ValueError("Empty Gemini candidate text.")
    return text


def _invoke_provider_key_model(
    provider: str,
    api_key: str,
    model: str,
    messages: Sequence[Dict[str, str]],
    system_prompt: str,
    max_tokens: int,
    temperature: float,
    timeout: int,
    title: str,
) -> str:
    if provider == "gemini":
        return _call_gemini_single(api_key, model, messages, system_prompt, max_tokens, temperature, timeout)
    if provider == "groq":
        return _call_openai_compat(
            "https://api.groq.com/openai/v1/chat/completions",
            api_key, model, messages, system_prompt, max_tokens, temperature, timeout,
        )
    if provider == "openrouter":
        return _call_openai_compat(
            "https://openrouter.ai/api/v1/chat/completions",
            api_key, model, messages, system_prompt, max_tokens, temperature, timeout,
            extra_headers={"HTTP-Referer": "https://aloa-agent.local", "X-Title": title},
        )
    if provider == "mistral":
        return _call_openai_compat(
            "https://api.mistral.ai/v1/chat/completions",
            api_key, model, messages, system_prompt, max_tokens, temperature, timeout,
        )
    if provider == "cohere":
        return _call_cohere_single(api_key, model, messages, system_prompt, max_tokens, temperature, timeout)
    if provider == "huggingface":
        return _call_openai_compat(
            "https://router.huggingface.co/v1/chat/completions",
            api_key, model, messages, system_prompt, max_tokens, temperature, timeout,
        )
    raise ValueError(f"Unsupported AI provider: {provider}")


# ══════════════════════════════════════════════════════════
# PUBLIC ROUTING API
# ══════════════════════════════════════════════════════════

def call_provider(
    provider: str,
    messages: Sequence[Dict[str, str]],
    system_prompt: str = "",
    *,
    models: Optional[Sequence[str]] = None,
    key_limit: Optional[int] = None,
    extra_env_vars: Optional[Sequence[str]] = None,
    extra_keys: Optional[Sequence[str]] = None,
    max_tokens: int = 4096,
    temperature: float = 0.2,
    timeout: int = 60,
    feature_name: str = "default",
    title: str = "ALOA V3",
) -> str:
    """
    Execute a chat completion on `provider`, cycling cleanly across its key pool
    and model fallback list on quota/rate/availability errors.
    """
    provider = provider.lower().strip()
    raw_keys = get_keys(provider, limit=key_limit, extra_env_vars=extra_env_vars, extra_keys=extra_keys)
    if not raw_keys:
        raise EnvironmentError(f"No API keys configured for provider '{provider}'.")

    ordered_keys = _ordered_keys_for_call(raw_keys, provider, feature_name)
    model_list = list(models) if models else list(DEFAULT_MODELS.get(provider, []))
    if not model_list:
        raise ValueError(f"No models configured for provider '{provider}'.")

    last_error: Optional[Exception] = None
    for key in ordered_keys:
        for model in model_list:
            try:
                text = _invoke_provider_key_model(
                    provider, key, model, messages, system_prompt,
                    max_tokens, temperature, timeout, title,
                )
                if text and text.strip():
                    return text
                last_error = ValueError(f"{provider}/{model} returned empty text.")
            except Exception as exc:
                last_error = exc
                if _is_key_level_error(str(exc)):
                    _mark_cooldown(provider, key)
                    break  # Key exhausted/invalid -> advance immediately to next key

    raise ConnectionError(f"{provider} keys exhausted: {last_error}")


def call_with_failover(
    route: Sequence[Tuple[str, int]],
    messages: Sequence[Dict[str, str]],
    system_prompt: str = "",
    *,
    models_by_provider: Optional[Dict[str, Sequence[str]]] = None,
    extra_env_by_provider: Optional[Dict[str, Sequence[str]]] = None,
    extra_keys_by_provider: Optional[Dict[str, Sequence[str]]] = None,
    max_tokens: int = 4096,
    temperature: float = 0.2,
    timeout: int = 60,
    feature_name: str = "default",
    title: str = "ALOA V3",
) -> str:
    """
    Attempt each `(provider, key_limit)` stage in `route` sequentially until one succeeds.
    """
    errors: List[str] = []
    for provider, key_limit in route:
        try:
            return call_provider(
                provider,
                messages,
                system_prompt,
                models=(models_by_provider or {}).get(provider),
                key_limit=key_limit,
                extra_env_vars=(extra_env_by_provider or {}).get(provider),
                extra_keys=(extra_keys_by_provider or {}).get(provider),
                max_tokens=max_tokens,
                temperature=temperature,
                timeout=timeout,
                feature_name=feature_name,
                title=title,
            )
        except Exception as exc:
            errors.append(f"{provider}: {exc}")
            continue

    raise ConnectionError("All AI providers exhausted:\n  " + "\n  ".join(errors))


def call_feature(
    feature_name: str,
    prompt_or_messages: Any,
    system_prompt: str = "",
    *,
    models_by_provider: Optional[Dict[str, Sequence[str]]] = None,
    extra_env_by_provider: Optional[Dict[str, Sequence[str]]] = None,
    extra_keys_by_provider: Optional[Dict[str, Sequence[str]]] = None,
    max_tokens: int = 4096,
    temperature: float = 0.2,
    timeout: int = 60,
    title: Optional[str] = None,
) -> str:
    """
    Convenience entrypoint using `FEATURE_ROUTES[feature_name]`.
    Accepts either a string prompt or an OpenAI-style `messages` list.
    """
    if isinstance(prompt_or_messages, str):
        messages = [{"role": "user", "content": prompt_or_messages}]
    else:
        messages = list(prompt_or_messages)

    route = FEATURE_ROUTES.get(feature_name, FEATURE_ROUTES["feature_7"])
    return call_with_failover(
        route,
        messages,
        system_prompt=system_prompt,
        models_by_provider=models_by_provider,
        extra_env_by_provider=extra_env_by_provider,
        extra_keys_by_provider=extra_keys_by_provider,
        max_tokens=max_tokens,
        temperature=temperature,
        timeout=timeout,
        feature_name=feature_name,
        title=title or f"ALOA {feature_name}",
    )


def call_gemini_contents(
    contents: Any,
    system_prompt: str = "",
    *,
    models: Optional[Sequence[str]] = None,
    key_limit: int = 5,
    extra_env_vars: Optional[Sequence[str]] = None,
    feature_name: str = "gemini_multimodal",
) -> str:
    """
    Execute a Gemini SDK call with arbitrary `contents` (e.g., multimodal video URIs)
    rotating across up to `key_limit` Gemini keys and fallback models.
    """
    if _genai is None:
        raise ImportError("google-genai is not installed.")

    raw_keys = get_keys("gemini", limit=key_limit, extra_env_vars=extra_env_vars)
    if not raw_keys:
        raise EnvironmentError("No Gemini API keys configured.")

    ordered_keys = _ordered_keys_for_call(raw_keys, "gemini", feature_name)
    model_list = list(models) if models else list(GEMINI_MODELS)

    last_error: Optional[Exception] = None
    for key in ordered_keys:
        try:
            try:
                client = _genai.Client(
                    api_key=key,
                    http_options=_genai.types.HttpOptions(timeout=30000),
                )
            except TypeError:
                client = _genai.Client(api_key=key)
        except Exception as exc:
            last_error = exc
            continue
        for model in model_list:
            try:
                cfg = (
                    _genai.types.GenerateContentConfig(system_instruction=system_prompt)
                    if system_prompt
                    else None
                )
                resp = client.models.generate_content(model=model, contents=contents, config=cfg)
                if resp and getattr(resp, "text", None):
                    return resp.text
                last_error = ValueError(f"gemini/{model} returned empty text.")
            except Exception as exc:
                last_error = exc
                if _is_key_level_error(str(exc)):
                    _mark_cooldown("gemini", key)
                    break

    raise ConnectionError(f"Gemini multimodal keys exhausted: {last_error}")
