"""Send a timetable file to the Anthropic API and parse the JSON response."""

from __future__ import annotations

import base64
import json
import logging
import re
import time
from importlib.resources import files
from pathlib import Path

import anthropic

logger = logging.getLogger(__name__)

PDF_EXTS = {".pdf"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
IMAGE_MEDIA_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)

THINKING_BUDGET_TOKENS = 16000


def _load_system_prompt() -> str:
    return files("timetable_to_json.prompts").joinpath("system.md").read_text(encoding="utf-8")


SYSTEM_PROMPT = _load_system_prompt()


class ExtractionError(Exception):
    """Raised when the model's response cannot be parsed as JSON."""

    def __init__(self, message: str, raw_response: str) -> None:
        super().__init__(message)
        self.raw_response = raw_response


def build_user_content(path: Path) -> list[dict]:
    suffix = path.suffix.lower()
    if suffix in PDF_EXTS:
        data = base64.standard_b64encode(path.read_bytes()).decode("ascii")
        return [{
            "type": "document",
            "source": {"type": "base64", "media_type": "application/pdf", "data": data},
        }]
    if suffix in IMAGE_EXTS:
        media_type = IMAGE_MEDIA_TYPES[suffix]
        data = base64.standard_b64encode(path.read_bytes()).decode("ascii")
        return [{
            "type": "image",
            "source": {"type": "base64", "media_type": media_type, "data": data},
        }]
    return [{"type": "text", "text": path.read_text(encoding="utf-8")}]


def extract(
    path: Path, model: str, max_tokens: int, client: anthropic.Anthropic
) -> tuple[dict, anthropic.types.Usage | None]:
    content = build_user_content(path)

    started = time.monotonic()
    with client.messages.stream(
        model=model,
        max_tokens=max_tokens,
        thinking={"type": "enabled", "budget_tokens": THINKING_BUDGET_TOKENS},
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": content}],
    ) as stream:
        response = stream.get_final_message()
    elapsed_ms = int((time.monotonic() - started) * 1000)

    request_id = getattr(response, "_request_id", None) or getattr(response, "id", None)
    usage = getattr(response, "usage", None)
    if usage is not None:
        logger.info(
            "model=%s request_id=%s input_tokens=%s output_tokens=%s elapsed_ms=%d",
            model, request_id, usage.input_tokens, usage.output_tokens, elapsed_ms,
        )
    else:
        logger.info("model=%s request_id=%s elapsed_ms=%d", model, request_id, elapsed_ms)

    text = _extract_text(response)
    if getattr(response, "stop_reason", None) == "max_tokens":
        raise ExtractionError(
            f"Model hit max_tokens={max_tokens} before completing the response; "
            "raise DEFAULT_MAX_TOKENS or simplify the input.",
            raw_response=text,
        )
    return _parse_json(text), usage


def _extract_text(response: anthropic.types.Message) -> str:
    parts = []
    for block in response.content:
        if getattr(block, "type", None) == "text":
            parts.append(block.text)
    return "".join(parts)


def _parse_json(text: str) -> dict:
    candidate = text.strip()
    fence_match = _FENCE_RE.match(candidate)
    if fence_match:
        candidate = fence_match.group(1).strip()

    try:
        result = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise ExtractionError(f"Model response is not valid JSON: {exc}", raw_response=text) from exc

    if not isinstance(result, dict):
        raise ExtractionError(
            f"Model response parsed as {type(result).__name__}, expected a JSON object",
            raw_response=text,
        )
    return result
