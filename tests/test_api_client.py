"""Unit tests for api/client.py — request building, response parsing, SSE handling."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api.client import DeepSeekClient
from api.types import ChatResponse, ToolCall


class TestClientInit:
    """Client initialization and defaults."""

    def test_default_init(self):
        client = DeepSeekClient()
        assert client.model
        assert client.base_url
        assert client.temperature == 0.3
        assert client.timeout == 180.0

    def test_custom_init(self):
        client = DeepSeekClient(
            api_key="test-key",
            base_url="http://custom:8080/v1",
            model="gpt-4o",
            temperature=0.7,
            timeout=60.0,
        )
        assert client.api_key == "test-key"
        assert client.base_url == "http://custom:8080/v1"
        assert client.model == "gpt-4o"
        assert client.temperature == 0.7
        assert client.timeout == 60.0

    def test_endpoint_url_concat(self):
        client = DeepSeekClient(base_url="https://api.deepseek.com")
        ep = client._endpoint()
        assert "/chat/completions" in ep

    def test_endpoint_url_already_has_v1(self):
        client = DeepSeekClient(base_url="http://internal-llm-proxy/v1")
        ep = client._endpoint()
        assert ep.endswith("/chat/completions")
        assert "v1/chat/completions" in ep

    def test_build_headers(self):
        client = DeepSeekClient(api_key="my-key")
        headers = client._build_headers()
        assert headers["Content-Type"] == "application/json"
        assert headers["Authorization"] == "Bearer my-key"


class TestPayloadBuilding:
    """Request payload construction."""

    def test_basic_payload(self):
        client = DeepSeekClient(model="deepseek-v4-flash", temperature=0.3)
        msgs = [{"role": "user", "content": "Hello"}]
        payload = client._build_payload(msgs, stream=False)
        assert payload["model"] == "deepseek-v4-flash"
        assert payload["messages"] == msgs
        assert payload["stream"] is False
        assert payload["temperature"] == 0.3

    def test_payload_with_tools(self):
        client = DeepSeekClient()
        tools = [{"type": "function", "function": {"name": "read_file"}}]
        payload = client._build_payload(
            [{"role": "user", "content": "Read"}],
            tools=tools, tool_choice="auto",
        )
        assert payload["tools"] == tools
        assert payload["tool_choice"] == "auto"

    def test_payload_streaming(self):
        client = DeepSeekClient()
        payload = client._build_payload(
            [{"role": "user", "content": "Hi"}], stream=True,
        )
        assert payload["stream"] is True

    def test_payload_with_reasoning_effort(self):
        client = DeepSeekClient()
        payload = client._build_payload(
            [{"role": "user", "content": "Think"}],
            reasoning_effort="high",
        )
        assert payload.get("reasoning_effort") == "high"


class TestResponseParsing:
    """Synchronous response parsing."""

    def test_parse_simple_response(self):
        client = DeepSeekClient()
        resp_json = {
            "choices": [{
                "message": {
                    "role": "assistant",
                    "content": "Hello!",
                },
            }],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        }
        result = client._parse_response(resp_json)
        assert isinstance(result, ChatResponse)
        assert result.content == "Hello!"
        assert result.tool_calls == []
        assert result.usage["total_tokens"] == 15

    def test_parse_response_with_tool_calls(self):
        client = DeepSeekClient()
        resp_json = {
            "choices": [{
                "message": {
                    "role": "assistant",
                    "content": "Let me read that file.",
                    "tool_calls": [{
                        "id": "call_123",
                        "type": "function",
                        "function": {
                            "name": "read_file",
                            "arguments": '{"file_path": "/tmp/test.py"}',
                        },
                    }],
                },
            }],
        }
        result = client._parse_response(resp_json)
        assert len(result.tool_calls) == 1
        tc = result.tool_calls[0]
        assert tc.name == "read_file"
        assert tc.id == "call_123"
        assert tc.arguments == {"file_path": "/tmp/test.py"}

    def test_parse_response_with_reasoning(self):
        client = DeepSeekClient()
        resp_json = {
            "choices": [{
                "message": {
                    "role": "assistant",
                    "content": "Done.",
                    "reasoning_content": "Let me think about this...",
                },
            }],
        }
        result = client._parse_response(resp_json)
        assert "Let me think" in result.reasoning_content

    def test_parse_invalid_tool_args(self):
        client = DeepSeekClient()
        resp_json = {
            "choices": [{
                "message": {
                    "role": "assistant",
                    "tool_calls": [{
                        "id": "call_456",
                        "type": "function",
                        "function": {
                            "name": "bad_tool",
                            "arguments": "not valid json {{{",
                        },
                    }],
                },
            }],
        }
        result = client._parse_response(resp_json)
        assert len(result.tool_calls) == 1
        assert result.tool_calls[0].arguments == {}  # Fallback to empty

    def test_parse_empty_content(self):
        client = DeepSeekClient()
        resp_json = {
            "choices": [{"message": {"role": "assistant"}}],
        }
        result = client._parse_response(resp_json)
        assert result.content == ""


class TestRetryLogic:
    """HTTP retry behavior."""

    def test_4xx_not_retried(self):
        """Client errors should NOT be retried."""
        client = DeepSeekClient()
        import requests

        with patch.object(client.session, 'post') as mock_post:
            mock_resp = MagicMock()
            mock_resp.status_code = 400
            mock_resp.raise_for_status.side_effect = requests.HTTPError(
                "Bad Request", response=mock_resp
            )
            mock_post.return_value = mock_resp

            try:
                client._do_request({"test": True}, stream=False)
                assert False, "Should have raised"
            except requests.HTTPError:
                pass
            # Should only have been called once (no retry for 4xx)
            assert mock_post.call_count == 1

    def test_5xx_is_retried(self):
        """Server errors should be retried up to max_retries."""
        client = DeepSeekClient()
        import requests

        with patch.object(client.session, 'post') as mock_post:
            mock_resp = MagicMock()
            mock_resp.status_code = 503
            mock_resp.raise_for_status.side_effect = requests.HTTPError(
                "Service Unavailable", response=mock_resp
            )
            mock_post.return_value = mock_resp

            try:
                client._do_request({"test": True}, stream=False)
                assert False, "Should have raised"
            except requests.HTTPError:
                pass
            # Should have been called max_retries+1 = 3 times
            assert mock_post.call_count == 3


class TestSSEParsing:
    """Streaming SSE response parsing."""

    def test_stream_yields_content(self):
        client = DeepSeekClient()
        import requests

        with patch.object(client, '_do_request') as mock_req:
            mock_resp = MagicMock()
            mock_resp.iter_lines.return_value = [
                'data: {"choices":[{"delta":{"content":"Hello"}}]}',
                'data: {"choices":[{"delta":{"content":" world"}}]}',
                'data: [DONE]',
            ]
            mock_req.return_value = mock_resp

            chunks = list(client.chat_stream([{"role": "user", "content": "Hi"}]))
            assert "Hello" in chunks
            assert " world" in chunks

    def test_stream_yields_reasoning(self):
        client = DeepSeekClient()
        import requests

        with patch.object(client, '_do_request') as mock_req:
            mock_resp = MagicMock()
            mock_resp.iter_lines.return_value = [
                'data: {"choices":[{"delta":{"reasoning_content":"Let me think..."}}]}',
                'data: {"choices":[{"delta":{"content":"Answer"}}]}',
                'data: [DONE]',
            ]
            mock_req.return_value = mock_resp

            chunks = list(client.chat_stream([{"role": "user", "content": "Q"}]))
            assert any(c.startswith("[REASONING]") for c in chunks)
            assert "Answer" in chunks

    def test_stream_handles_empty_lines(self):
        client = DeepSeekClient()
        import requests

        with patch.object(client, '_do_request') as mock_req:
            mock_resp = MagicMock()
            mock_resp.iter_lines.return_value = [
                '',           # empty line
                ': comment',  # SSE comment
                'data: {"choices":[{"delta":{"content":"Hi"}}]}',
                'data: [DONE]',
            ]
            mock_req.return_value = mock_resp

            chunks = list(client.chat_stream([{"role": "user", "content": "X"}]))
            assert "Hi" in chunks

    def test_stream_handles_json_error(self):
        client = DeepSeekClient()
        import requests

        with patch.object(client, '_do_request') as mock_req:
            mock_resp = MagicMock()
            mock_resp.iter_lines.return_value = [
                'data: invalid json',
                'data: {"choices":[{"delta":{"content":"Valid"}}]}',
                'data: [DONE]',
            ]
            mock_req.return_value = mock_resp

            chunks = list(client.chat_stream([{"role": "user", "content": "Y"}]))
            assert "Valid" in chunks


class TestSessionManagement:
    """HTTP session lifecycle."""

    def test_lazy_session_creation(self):
        client = DeepSeekClient()
        assert client._session is None
        sess = client.session  # triggers creation
        assert sess is not None
        assert client._session is not None

    def test_close_cleans_up(self):
        client = DeepSeekClient()
        _ = client.session  # create session
        client.close()
        assert client._session is None
