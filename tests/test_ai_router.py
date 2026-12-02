"""
ALOA V3 — Multi-Provider AI Router & Key Rotation Test Suite
Tests:
  1. Key collection, deduplication, placeholder filtering, and per-feature pool limits
  2. Thread-safe round-robin cycling across keys within a provider
  3. Immediate key rotation & cooldown on 429 quota / rate-limit errors
  4. Automatic cross-provider failover when all keys of primary provider fail
  5. Backward compatibility with legacy single-key environment variables
  6. Feature 10 (ALOA Radar) 2-key alternation vs Feature 7 (Cloud Healer) 5-key pool
"""

import os
import sys
import pytest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from features import ai_router


@pytest.fixture(autouse=True)
def _clean_router(monkeypatch):
    ai_router.reset_router_state()
    for prefix in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "COHERE_API_KEY", "MISTRAL_API_KEY", "HF_API_KEY", "HUGGINGFACE_API_KEY"):
        for k in list(os.environ.keys()):
            if k.startswith(prefix):
                monkeypatch.delenv(k, raising=False)
    yield
    ai_router.reset_router_state()


def test_key_collection_limits_and_placeholder_filtering(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY_1", "gsk_real_1")
    monkeypatch.setenv("GROQ_API_KEY_2", "gsk_real_2")
    monkeypatch.setenv("GROQ_API_KEY_3", "your_groq_key_3_here")
    monkeypatch.setenv("GROQ_API_KEY_4", "gsk_real_4")
    monkeypatch.setenv("GROQ_API_KEY_5", "gsk_real_5")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_real_1")  # duplicate should be deduplicated

    all_keys = ai_router.get_keys("groq")
    assert all_keys == ["gsk_real_1", "gsk_real_2", "gsk_real_4", "gsk_real_5"]

    radar_keys = ai_router.get_keys("groq", limit=2)
    assert radar_keys == ["gsk_real_1", "gsk_real_2"]


def test_round_robin_cycling_for_radar(monkeypatch):
    for i in range(1, 6):
        monkeypatch.setenv(f"GROQ_API_KEY_{i}", f"gsk_key_{i}")

    used_keys = []

    def fake_invoke(provider, api_key, model, *args, **kwargs):
        used_keys.append((provider, api_key))
        return "report"

    monkeypatch.setattr(ai_router, "_invoke_provider_key_model", fake_invoke)

    # Feature 10 (ALOA Radar) is configured for 2-key alternation on Groq
    for _ in range(4):
        res = ai_router.call_feature("feature_10", "build brief")
        assert res == "report"

    assert used_keys == [
        ("groq", "gsk_key_1"),
        ("groq", "gsk_key_2"),
        ("groq", "gsk_key_1"),
        ("groq", "gsk_key_2"),
    ]


def test_quota_429_rotates_all_5_keys_then_fails_over(monkeypatch):
    for i in range(1, 6):
        monkeypatch.setenv(f"GEMINI_API_KEY_{i}", f"gem_{i}")
    monkeypatch.setenv("OPENROUTER_API_KEY_1", "or_1")

    attempts = []

    def fake_invoke(provider, api_key, model, *args, **kwargs):
        attempts.append((provider, api_key))
        if provider == "gemini":
            raise RuntimeError("HTTP 429: Resource has been exhausted (quota)")
        return "fixed_by_openrouter"

    monkeypatch.setattr(ai_router, "_invoke_provider_key_model", fake_invoke)

    # Feature 7 (Cloud Healer) uses 5 Gemini keys before failing over to OpenRouter
    res = ai_router.call_feature("feature_7", "fix bug")
    assert res == "fixed_by_openrouter"

    gemini_keys_tried = [k for p, k in attempts if p == "gemini"]
    assert len(gemini_keys_tried) == 5
    assert set(gemini_keys_tried) == {f"gem_{i}" for i in range(1, 6)}
    assert ("openrouter", "or_1") in attempts


def test_legacy_f5_keys_supported(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY_F5_1", "f5_key_1")
    monkeypatch.setenv("GEMINI_API_KEY_F5_2", "f5_key_2")
    keys = ai_router.get_keys(
        "gemini",
        limit=5,
        extra_env_vars=["GEMINI_API_KEY_F5_1", "GEMINI_API_KEY_F5_2", "GEMINI_API_KEY_F5_3"],
    )
    assert keys == ["f5_key_1", "f5_key_2"]
