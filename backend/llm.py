"""Optional Google Gemini rewording layer with strict deterministic validation (Stage 6B)."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import time
from typing import Any, Callable

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are an industrial plant-operator assistant. Reword the provided diagnostic facts "
    "in at most 3 short sentences for a substation operator. Use ONLY the provided facts. "
    "Do NOT add any numbers, causes, standards, or actions that are not in the input. "
    "Keep all units exactly as given. Output plain text only, with no markdown."
)

FORBIDDEN_ACTION_KEYWORDS = (
    "de-energize",
    "deenergize",
    "disconnect",
    "trip",
    "evacuate",
    "replace",
    "shutdown",
    "shut down",
)


def _extract_numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", text))


def _allowed_numbers_from_facts(facts: dict[str, Any]) -> set[str]:
    blob = json.dumps(facts, sort_keys=True)
    return _extract_numbers(blob)


def validate_gemini_reply(reply: str, facts: dict[str, Any]) -> tuple[bool, str]:
    """Validate LLM output before displaying; returns (ok, rejection_reason)."""
    cleaned = reply.strip()
    if not cleaned:
        return False, "empty_reply"
    if len(cleaned) > 500:
        return False, "exceeds_length_limit"
    if any(ch in cleaned for ch in ("#", "*", "`", "[")):
        return False, "contains_markdown"

    sentences = [s for s in re.split(r"(?<!\d)[.!?]+(?:\s+|$)", cleaned) if s.strip()]
    if len(sentences) > 3:
        return False, "exceeds_3_sentences"

    allowed_nums = _allowed_numbers_from_facts(facts)
    for num in _extract_numbers(cleaned):
        if num not in allowed_nums:
            return False, f"invented_number:{num}"

    actions_text = json.dumps(facts.get("recommended_actions", [])).lower()
    lower_reply = cleaned.lower()
    for kw in FORBIDDEN_ACTION_KEYWORDS:
        if kw in lower_reply and kw not in actions_text:
            return False, f"invented_action_keyword:{kw}"

    return True, ""


class GeminiReworder:
    """Async cached, rate-limited, validated Gemini rewording wrapper."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout_s: float = 12.0,
        cache_ttl_s: float = 120.0,
        min_interval_s: float = 2.0,
        rejection_log_path: str | Path = "logs/explain_rejections.jsonl",
        client_fn: Callable[[str, str, str], str] | None = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else os.getenv("GEMINI_API_KEY", "").strip()
        configured_model = os.getenv("GEMINI_MODEL", "").strip() if model is None else model
        self.model = configured_model or "gemini-3.5-flash-lite"
        self.timeout_s = timeout_s
        self.cache_ttl_s = cache_ttl_s
        self.min_interval_s = min_interval_s
        self.rejection_log_path = Path(rejection_log_path)
        self._client_fn = client_fn
        self._cache: dict[str, tuple[float, str, str]] = {}
        self._last_call_ts: float = 0.0

    def _facts_payload(self, explanation: dict[str, Any]) -> dict[str, Any]:
        return {
            "part_id": explanation.get("part_id"),
            "status": explanation.get("status"),
            "contributing_factors": explanation.get("contributing_factors", []),
            "recommended_actions": explanation.get("recommended_actions", []),
            "data_quality": explanation.get("data_quality", []),
            "rule_based_text": explanation.get("rule_based_text", ""),
        }

    def _log_rejection(self, reason: str, input_hash: str, rejected_text: str) -> None:
        try:
            self.rejection_log_path.parent.mkdir(parents=True, exist_ok=True)
            entry = {
                "ts": time.time(),
                "reason": reason,
                "input_hash": input_hash,
                "rejected_text": rejected_text,
            }
            with self.rejection_log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        except OSError:
            logger.warning("Failed to write rejection log")

    def _default_sdk_call(self, model: str, system_prompt: str, user_json: str) -> str:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.api_key)
        target_model = model or "gemini-3.5-flash-lite"
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.2,
            max_output_tokens=200,
        )
        try:
            resp = client.models.generate_content(
                model=target_model,
                contents=user_json,
                config=config,
            )
            return str(resp.text or "")
        except Exception as exc:
            if target_model != "gemini-3.5-flash-lite":
                logger.warning(
                    "Gemini model '%s' failed (%s); trying fallback to gemini-3.5-flash-lite",
                    target_model,
                    exc,
                )
                resp = client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=user_json,
                    config=config,
                )
                return str(resp.text or "")
            raise

    async def reword(self, explanation: dict[str, Any]) -> dict[str, Any]:
        """Return explanation dict updated with AI wording or safe rule-based fallback."""
        rule_text = str(explanation.get("rule_based_text", explanation.get("summary_text", "")))
        if not self.api_key or not self.model:
            return {
                **explanation,
                "summary_text": rule_text,
                "provenance": "RULE-BASED (AI unavailable)",
            }

        facts = self._facts_payload(explanation)
        facts_json = json.dumps(facts, sort_keys=True)
        facts_hash = hashlib.sha256(facts_json.encode("utf-8")).hexdigest()[:16]

        now = time.monotonic()
        expired = [k for k, (ts, _, _) in self._cache.items() if (now - ts) > self.cache_ttl_s]
        for k in expired:
            del self._cache[k]
        cached = self._cache.get(facts_hash)
        if cached is not None:
            return {
                **explanation,
                "summary_text": cached[1],
                "provenance": cached[2],
            }

        if (now - self._last_call_ts) < self.min_interval_s:
            return {
                **explanation,
                "summary_text": rule_text,
                "provenance": "RULE-BASED (AI unavailable)",
            }

        self._last_call_ts = now
        caller = self._client_fn or self._default_sdk_call
        try:
            raw_reply = await asyncio.wait_for(
                asyncio.to_thread(caller, self.model, SYSTEM_PROMPT, facts_json),
                timeout=self.timeout_s,
            )
        except Exception as exc:
            logger.warning("Gemini reword failed (%s); falling back to rule-based", type(exc).__name__)
            return {
                **explanation,
                "summary_text": rule_text,
                "provenance": "RULE-BASED (AI unavailable)",
            }

        ok, reason = validate_gemini_reply(raw_reply, facts)
        if not ok:
            self._log_rejection(reason, facts_hash, raw_reply)
            return {
                **explanation,
                "summary_text": rule_text,
                "provenance": "RULE-BASED (AI output rejected)",
            }

        clean = raw_reply.strip()
        prov = "AI-WORDED (Gemini)"
        self._cache[facts_hash] = (now, clean, prov)
        return {
            **explanation,
            "summary_text": clean,
            "provenance": prov,
        }
