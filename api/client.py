"""DeepSeek API client — requests-based, no openai dependency.

Features:
- Synchronous chat completion (requests.post)
- Streaming SSE parsing (iter_lines)
- Native function calling (tools parameter)
- V4 thinking mode (reasoning_content)
- Automatic retry on transient errors
- Multi-turn tool loop with optional quality middleware
- Internal network mode (empty API key)
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any, Optional

import requests

from api.config import Config
from api.types import ChatResponse, ToolCall, assistant_message_to_dict, tool_result_to_dict

log = logging.getLogger(__name__)


class DeepSeekClient:
    """HTTP-based client for DeepSeek-compatible APIs.

    Uses raw requests.post + manual SSE parsing.
    Supports both external (api.deepseek.com) and internal network deployments.
    """

    def __init__(
        self,
        api_key: str = "",
        base_url: str = "",
        model: str = "",
        temperature: Optional[float] = None,
        timeout: Optional[float] = None,
    ):
        self.api_key = api_key or Config.API_KEY or "EMPTY"
        self.base_url = base_url or Config.BASE_URL
        self.model = model or Config.DEFAULT_MODEL
        self.temperature = (
            temperature if temperature is not None else Config.DEFAULT_TEMPERATURE
        )
        self.timeout = timeout or Config.DEFAULT_TIMEOUT
        self._session: Optional[requests.Session] = None

    # ── HTTP helpers ───────────────────────────────

    def _endpoint(self) -> str:
        """Build the chat completions endpoint URL."""
        base = self.base_url.rstrip("/")
        if base.endswith("/v1"):
            return f"{base}/chat/completions"
        return f"{base}/chat/completions"

    def _build_headers(self) -> dict[str, str]:
        """Build HTTP request headers."""
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }

    @property
    def session(self) -> requests.Session:
        if self._session is None:
            self._session = requests.Session()
        return self._session

    # ── Request building ────────────────────────────

    def _build_payload(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        *,
        tool_choice: str = "auto",
        temperature: Optional[float] = None,
        reasoning_effort: Optional[str] = None,
        stream: bool = False,
    ) -> dict[str, Any]:
        """Build the JSON payload for the API request."""
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": stream,
            "temperature": (
                temperature if temperature is not None else self.temperature
            ),
        }

        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice

        # V4 thinking mode
        effort = reasoning_effort or Config.DEFAULT_REASONING_EFFORT
        if effort:
            payload["reasoning_effort"] = effort
            payload["extra_body"] = {"thinking": {"type": "enabled"}}

        return payload

    # ── Response parsing ────────────────────────────

    def _parse_response(self, resp_json: dict) -> ChatResponse:
        """Parse a synchronous API response into a normalized ChatResponse."""
        msg = resp_json["choices"][0]["message"]

        tool_calls = []
        if msg.get("tool_calls"):
            for tc in msg["tool_calls"]:
                try:
                    args = json.loads(tc["function"]["arguments"])
                except (json.JSONDecodeError, TypeError):
                    args = {}
                tool_calls.append(ToolCall(
                    id=tc["id"],
                    name=tc["function"]["name"],
                    arguments=args,
                ))

        usage_raw = resp_json.get("usage", {})
        usage = {
            "prompt_tokens": usage_raw.get("prompt_tokens", 0),
            "completion_tokens": usage_raw.get("completion_tokens", 0),
            "total_tokens": usage_raw.get("total_tokens", 0),
        }

        return ChatResponse(
            content=msg.get("content", "") or "",
            tool_calls=tool_calls,
            reasoning_content=msg.get("reasoning_content", "") or "",
            usage=usage,
        )

    # ── HTTP request with retry ─────────────────────

    def _do_request(
        self, payload: dict, stream: bool = False
    ) -> requests.Response:
        """Send an HTTP request with retry logic.

        Retries on 5xx errors, connection errors, and timeouts.
        4xx errors are NOT retried (they indicate client problems).
        """
        max_retries = 2
        base_delay = 2.0

        for attempt in range(max_retries + 1):
            try:
                resp = self.session.post(
                    self._endpoint(),
                    json=payload,
                    headers=self._build_headers(),
                    timeout=self.timeout,
                    stream=stream,
                )
                resp.raise_for_status()
                return resp
            except requests.HTTPError as e:
                if e.response is not None and 400 <= e.response.status_code < 500:
                    raise  # 4xx: client error, don't retry
                if attempt < max_retries:
                    delay = base_delay * (2 ** attempt)
                    log.warning(
                        "HTTP %d on attempt %d/%d, retrying in %.1fs: %s",
                        e.response.status_code if e.response else 0,
                        attempt + 1, max_retries + 1, delay, e,
                    )
                    time.sleep(delay)
                else:
                    log.error("All retries exhausted (HTTP error): %s", e)
                    raise
            except (requests.ConnectionError, requests.Timeout) as e:
                if attempt < max_retries:
                    delay = base_delay * (2 ** attempt)
                    log.warning(
                        "Connection/timeout on attempt %d/%d, retrying in %.1fs: %s",
                        attempt + 1, max_retries + 1, delay, e,
                    )
                    time.sleep(delay)
                else:
                    log.error("All retries exhausted (connection): %s", e)
                    raise

    # ── Public API ──────────────────────────────────

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        *,
        tool_choice: str = "auto",
        temperature: Optional[float] = None,
        reasoning_effort: Optional[str] = None,
    ) -> Optional[ChatResponse]:
        """Send a synchronous chat request.

        Returns a normalized ChatResponse, or None on persistent failure.
        """
        try:
            payload = self._build_payload(
                messages, tools,
                tool_choice=tool_choice,
                temperature=temperature,
                reasoning_effort=reasoning_effort,
                stream=False,
            )
            resp = self._do_request(payload, stream=False)
            return self._parse_response(resp.json())
        except Exception as e:
            log.error("Chat request failed: %s", e)
            return None

    def chat_stream(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        **kwargs,
    ):
        """Generator yielding text chunks from a streaming response.

        Yields plain text chunks. Reasoning content is prefixed with
        '[REASONING]' for the caller to handle separately.
        """
        payload = self._build_payload(messages, tools, stream=True, **kwargs)

        try:
            resp = self._do_request(payload, stream=True)

            for line in resp.iter_lines(decode_unicode=True):
                if not line:
                    continue
                if line.startswith(":"):
                    continue  # SSE comment
                if line == "data: [DONE]":
                    break
                if line.startswith("data: "):
                    try:
                        data = json.loads(line[6:])
                    except json.JSONDecodeError:
                        continue

                    choices = data.get("choices", [])
                    if not choices:
                        continue

                    delta = choices[0].get("delta", {})
                    content = delta.get("content", "")
                    reasoning = delta.get("reasoning_content", "")

                    if reasoning:
                        yield f"[REASONING]{reasoning}"
                    if content:
                        yield content

        except Exception as e:
            log.error("Stream request failed: %s", e)
            yield f"\n[ERROR] {e}"

    def run_with_tools(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        tool_handler: callable,
        *,
        max_turns: int = 20,
        nudge: Optional[Any] = None,
        breaker: Optional[Any] = None,
        compactor: Optional[Any] = None,
        user_message: str = "",
        **kwargs,
    ) -> Optional[ChatResponse]:
        """Multi-turn tool-use loop with optional quality guards.

        Args:
            messages: Initial conversation (system + user).
            tools: Tool definitions in OpenAI function-calling format.
            tool_handler: callable(name, args) -> result_string.
            max_turns: Maximum conversation turns.
            nudge: Optional NudgeGuard to prevent read-only loops.
            breaker: Optional CircuitBreaker to prevent retry loops.
            compactor: Optional MicroCompactor for context management.
            user_message: Original user message (for nudge detection).

        Returns:
            Final ChatResponse, or None if max_turns exceeded.
        """
        for turn in range(max_turns):
            # ── Context compaction ──
            if compactor and compactor.should_compact(messages):
                for msg in messages:
                    if msg.get("role") == "tool":
                        content = msg.get("content", "")
                        if isinstance(content, str):
                            msg["content"] = compactor.compact_tool_result(content)

            # ── Call LLM ──
            response = self.chat(messages, tools, **kwargs)
            if response is None:
                return None

            if not response.tool_calls:
                return response  # Final answer — no more tools needed

            # ── Check for nudge (read-only loop detection) ──
            nudge_text = None
            if nudge and user_message:
                tc_dicts = [
                    {"function": {"name": tc.name}}
                    for tc in response.tool_calls
                ]
                nudge_text = nudge.check(user_message, tc_dicts)

            # ── Record assistant message ──
            messages.append(assistant_message_to_dict(
                response.content,
                response.tool_calls,
                response.reasoning_content,
            ))

            if nudge_text:
                messages.append({"role": "user", "content": nudge_text})

            # ── Execute tools with circuit breaker ──
            for tc in response.tool_calls:
                # Circuit breaker check
                block_msg = None
                if breaker:
                    block_msg = breaker.check(tc.name, dict(tc.arguments))

                if block_msg:
                    messages.append(tool_result_to_dict(tc.id, block_msg))
                    continue

                # Execute (fully synchronous)
                try:
                    result = tool_handler(tc.name, dict(tc.arguments))
                except Exception as e:
                    result = f"Tool execution error: {type(e).__name__}: {e}"

                # Mark success (reset circuit breaker counter)
                if breaker and "error" not in str(result).lower():
                    breaker.mark_success(tc.name, dict(tc.arguments))

                # Compact the result if needed
                result_str = str(result)
                if compactor:
                    result_str = compactor.compact_tool_result(
                        result_str, tool_name=tc.name,
                    )

                messages.append(tool_result_to_dict(tc.id, result_str))

        return None  # max_turns exceeded

    def close(self):
        """Close the HTTP session and release resources."""
        if self._session:
            self._session.close()
            self._session = None


# ── Convenience ──────────────────────────────────

_client: Optional[DeepSeekClient] = None


def _get_client() -> DeepSeekClient:
    global _client
    if _client is None:
        _client = DeepSeekClient()
    return _client


def chat(
    prompt: str,
    system: str = "You are a helpful assistant.",
    model: str = "",
) -> Optional[str]:
    """One-shot synchronous chat. For quick tests and simple scripts."""
    client = DeepSeekClient(model=model) if model else _get_client()
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": prompt},
    ]
    response = client.chat(messages)
    return response.content if response else None
