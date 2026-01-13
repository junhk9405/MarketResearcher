from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

import httpx
from openai import OpenAI


@dataclass(frozen=True)
class LlmSettings:
    api_key: str
    model: str
    ssl_verify: bool | str = True
    reasoning_effort: str | None = None


def _normalize_reasoning_effort(model: str, effort: str | None) -> str | None:
    if not effort:
        return None
    effort = effort.strip().lower()
    # Some models reject `none` (e.g. gpt-5-mini). Map to the closest low-cost option.
    if effort == "none" and model.strip().lower() == "gpt-5-mini":
        return "minimal"
    return effort


class OpenAiSummarizer:
    def __init__(self, settings: LlmSettings) -> None:
        self._http = httpx.Client(verify=settings.ssl_verify, timeout=httpx.Timeout(60.0))
        self._client = OpenAI(api_key=settings.api_key, http_client=self._http)
        self._model = settings.model
        self._reasoning_effort = _normalize_reasoning_effort(settings.model, settings.reasoning_effort)

    def summarize_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_name: str,
        schema: dict[str, Any],
        max_retries: int = 5,
    ) -> dict[str, Any]:
        last_error: Exception | None = None
        for attempt in range(max_retries):
            try:
                # openai==2.x Responses API: use `text.format` for structured JSON output.
                try:
                    kwargs: dict[str, Any] = {
                        "model": self._model,
                        "input": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        "text": {
                            "format": {
                                "type": "json_schema",
                                "name": schema_name,
                                "schema": schema,
                                "strict": True,
                            }
                        },
                    }
                    if self._reasoning_effort:
                        kwargs["reasoning"] = {"effort": self._reasoning_effort}

                    resp = self._client.responses.create(
                        **kwargs,
                    )
                except TypeError:
                    # Fallback for older/alternate SDK signatures.
                    resp = self._client.responses.create(
                        model=self._model,
                        input=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        response_format={"type": "json_schema", "json_schema": schema},
                    )
                text = getattr(resp, "output_text", None)
                if not text:
                    raise RuntimeError("OpenAI response missing output_text")
                return json.loads(text)
            except Exception as exc:  # noqa: BLE001 - retry wrapper
                last_error = exc
                # If model rejects the chosen reasoning effort, retry once without reasoning.
                msg = str(exc)
                if (
                    self._reasoning_effort
                    and "reasoning.effort" in msg
                    and ("Unsupported value" in msg or "unsupported_value" in msg)
                ):
                    self._reasoning_effort = None
                    continue
                # simple exponential backoff
                time.sleep(min(10.0, 0.75 * (2**attempt)))

        raise RuntimeError(f"OpenAI request failed after {max_retries} retries: {last_error}")
