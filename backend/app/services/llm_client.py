"""OpenAI-compatible LLM client with JSON/LaTeX fault-tolerant parsing and auto-retry."""

from __future__ import annotations

import json
import logging
import re
from typing import Any, TypeVar

from openai import AsyncOpenAI
from pydantic import BaseModel, ValidationError

from app.core.config import settings

logger = logging.getLogger(__name__)

TModel = TypeVar("TModel", bound=BaseModel)

# LaTeX commands starting with 'n' whose `\n` prefix collides with JSON newline escape.
_LATEX_N_COMMANDS = (
    "nabla",
    "natural",
    "nearrow",
    "neg",
    "neq",
    "newline",
    "ni",
    "nless",
    "nmid",
    "notin",
    "nu",
    "nwarrow",
)


class LLMServiceError(Exception):
    """Base error raised when LLM invocation or structured parsing fails."""


class LLMConfigurationError(LLMServiceError):
    """Raised when LLM API credentials are missing or unconfigured."""


class LLMValidationError(LLMServiceError):
    """Raised when LLM output fails JSON parsing or Pydantic validation after retries."""


def strip_markdown_fences(raw_text: str) -> str:
    """Remove Markdown code fences and extract the primary JSON object/array span."""
    text = raw_text.strip()

    fence_match = re.search(r"```(?:json|JSON)?\s*([\s\S]*?)\s*```", text)
    if fence_match:
        text = fence_match.group(1).strip()

    first_brace = text.find("{")
    first_bracket = text.find("[")
    candidates = [pos for pos in (first_brace, first_bracket) if pos != -1]
    if not candidates:
        return text

    start = min(candidates)
    open_char = text[start]
    close_char = "}" if open_char == "{" else "]"
    end = text.rfind(close_char)
    if end > start:
        return text[start : end + 1]
    return text[start:]


def repair_latex_in_json(json_text: str) -> str:
    """Normalize unescaped LaTeX backslashes and control chars inside JSON string literals.

    Handles both invalid JSON escapes (e.g. `\\sqrt`, `\\alpha`, `\\cdot`, `\\Delta`)
    and ambiguous valid JSON escapes used by LaTeX commands (`\\frac`, `\\times`,
    `\\text`, `\\right`, `\\begin`, `\\neq`), while preserving real JSON escapes
    (`\\n`, `\\"`, `\\\\`, `\\uXXXX`).
    """
    out: list[str] = []
    n = len(json_text)
    i = 0
    in_string = False

    while i < n:
        ch = json_text[i]

        if not in_string:
            if ch == '"':
                in_string = True
            out.append(ch)
            i += 1
            continue

        # Inside a JSON string literal.
        if ch == '"':
            in_string = False
            out.append(ch)
            i += 1
            continue

        # Escape raw unescaped control chars inside strings.
        if ch == "\n":
            out.append("\\n")
            i += 1
            continue
        if ch == "\r":
            out.append("\\r")
            i += 1
            continue
        if ch == "\t":
            out.append("\\t")
            i += 1
            continue

        if ch != "\\":
            out.append(ch)
            i += 1
            continue

        # Handle backslash inside JSON string.
        if i + 1 >= n:
            out.append("\\\\")
            i += 1
            continue

        nxt = json_text[i + 1]

        # Already-escaped backslash, quote, or slash -> keep intact.
        if nxt in ('"', "\\", "/"):
            out.append("\\" + nxt)
            i += 2
            continue

        # Unicode escape \uXXXX -> keep if valid 4 hex digits, else escape backslash.
        if nxt == "u":
            hex_part = json_text[i + 2 : i + 6]
            if len(hex_part) == 4 and all(c in "0123456789abcdefABCDEF" for c in hex_part):
                out.append("\\u" + hex_part)
                i += 6
            else:
                out.append("\\\\u")
                i += 2
            continue

        # Ambiguous JSON escapes (\b, \f, \r, \t) followed by ASCII letters are LaTeX commands
        # such as \begin, \beta, \frac, \right, \rho, \times, \text, \theta, \triangle.
        if nxt in ("b", "f", "r", "t"):
            after = json_text[i + 2 : i + 3]
            if after and after.isalpha():
                out.append("\\\\" + nxt)
            else:
                out.append("\\" + nxt)
            i += 2
            continue

        # \n followed by known LaTeX command suffix (e.g. \neq, \nu, \notin) -> escape backslash.
        if nxt == "n":
            tail = json_text[i + 1 :].lower()
            is_latex_n = any(
                tail.startswith(cmd) and (len(tail) == len(cmd) or not tail[len(cmd)].isalpha())
                for cmd in _LATEX_N_COMMANDS
            )
            if is_latex_n:
                out.append("\\\\n")
            else:
                out.append("\\n")
            i += 2
            continue

        # Any other \X is not a valid JSON escape -> double-escape it for LaTeX preservation.
        out.append("\\\\" + nxt)
        i += 2

    return "".join(out)


def parse_and_validate_json(raw_text: str, response_model: type[TModel]) -> TModel:
    """Strip fences, repair LaTeX backslashes, deserialize JSON, and validate with Pydantic."""
    stripped = strip_markdown_fences(raw_text)
    if not stripped:
        raise ValueError("LLM 返回内容为空，无法解析 JSON。")

    repaired = repair_latex_in_json(stripped)
    try:
        parsed = json.loads(repaired)
    except json.JSONDecodeError:
        # Fallback: try raw stripped text directly in case repair altered an unexpected sequence.
        parsed = json.loads(stripped)

    return response_model.model_validate(parsed)


class LLMClient:
    """Async OpenAI-compatible chat client with structured JSON validation and 1x auto-retry."""

    def __init__(self, client: Any | None = None, model: str | None = None) -> None:
        self._injected_client = client
        self._model_override = model

    def _get_client_and_model(self) -> tuple[Any, str]:
        model = (self._model_override or settings.LLM_MODEL or "").strip()
        if self._injected_client is not None:
            return self._injected_client, model or "mock-model"

        api_key = (settings.LLM_API_KEY or "").strip()
        if not api_key or api_key == "your_api_key_here":
            raise LLMConfigurationError(
                "未配置有效的 LLM_API_KEY，请在 .env 中设置可用的 OpenAI 兼容 API Key。"
            )
        base_url = (settings.LLM_BASE_URL or "").strip()
        client = AsyncOpenAI(api_key=api_key, base_url=base_url)
        return client, model

    async def _call_chat(
        self,
        client: Any,
        model: str,
        messages: list[dict[str, str]],
        temperature: float,
    ) -> str:
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        }
        try:
            response = await client.chat.completions.create(**kwargs)
        except Exception as exc:
            # Some OpenAI-compatible providers reject response_format={"type": "json_object"}.
            if "response_format" in str(exc).lower():
                kwargs.pop("response_format", None)
                response = await client.chat.completions.create(**kwargs)
            else:
                raise

        content = response.choices[0].message.content
        return content or ""

    async def generate_structured(
        self,
        messages: list[dict[str, str]],
        response_model: type[TModel],
        *,
        max_retries: int = 1,
        temperature: float = 0.2,
    ) -> TModel:
        """Invoke LLM and validate response against `response_model` with auto-retry."""
        client, model = self._get_client_and_model()
        conversation = [dict(m) for m in messages]
        last_error: Exception | None = None

        for attempt in range(max_retries + 1):
            try:
                raw_output = await self._call_chat(client, model, conversation, temperature)
            except LLMServiceError:
                raise
            except Exception as exc:
                raise LLMServiceError(f"调用 LLM 接口失败：{exc}") from exc

            try:
                return parse_and_validate_json(raw_output, response_model)
            except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                last_error = exc
                logger.warning(
                    "Structured output validation failed on attempt %d/%d: %s",
                    attempt + 1,
                    max_retries + 1,
                    exc,
                )
                if attempt >= max_retries:
                    break

                conversation.append({"role": "assistant", "content": raw_output})
                conversation.append(
                    {
                        "role": "user",
                        "content": (
                            "你上一次输出的 JSON 未通过格式或 Schema 校验，请立即修复并仅输出合法的纯 JSON 对象（不要包含代码块或额外说明）。\n"
                            f"校验错误信息：{exc}\n"
                            "注意：JSON 字符串中的 LaTeX 反斜杠请规范转义（例如 \\\\frac、\\\\sqrt、\\\\times），并确保所有必填字段类型与枚举值严格匹配。"
                        ),
                    }
                )

        raise LLMValidationError(
            f"LLM 结构化输出在重试 {max_retries} 次后仍未通过校验：{last_error}"
        )


def get_llm_client() -> LLMClient:
    """Return a default configured LLMClient instance."""
    return LLMClient()
