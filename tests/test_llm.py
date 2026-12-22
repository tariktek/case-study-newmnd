import json
import os
import subprocess

import anthropic
import httpx2
import pytest
from pydantic import BaseModel

from sure_bekcisi import llm as llm_module
from sure_bekcisi.llm import AnthropicLLM, ClaudeCliLLM, LLMError, SchemaError


class Answer(BaseModel):
    city: str


ASK = {"step": "t", "prompt_version": "v", "system": "s", "user": "u", "schema": Answer}


def api(*replies):
    """AnthropicLLM over a fake transport. Each reply is (status, text, stop_reason)."""
    queue, seen = list(replies), []

    def handler(request):
        seen.append(json.loads(request.content))
        status, text, stop = queue.pop(0)
        if status != 200:
            return httpx2.Response(status, json={"type": "error", "error": {"type": "x", "message": "m"}})
        body = {
            "id": "m", "type": "message", "role": "assistant", "model": "claude-opus-5-6",
            "content": [{"type": "text", "text": text}] if text else [],
            "stop_reason": stop, "stop_sequence": None,
            "usage": {"input_tokens": 1000, "output_tokens": 100},
        }  # fmt: skip
        return httpx2.Response(200, json=body)

    client = anthropic.Anthropic(
        api_key="test", max_retries=0, http_client=httpx2.Client(transport=httpx2.MockTransport(handler))
    )
    return AnthropicLLM(client=client), seen


def test_api_returns_parsed_answer_and_records_cost():
    model, seen = api((200, '{"city": "Ankara"}', "end_turn"))
    assert model.complete(**ASK).city == "Ankara"
    assert seen[0]["output_config"]["effort"] == "medium"
    assert seen[0]["output_config"]["format"]["type"] == "json_schema"
    call = model.calls[0]
    assert (call.input_tokens, call.output_tokens, call.cost_usd) == (1000, 100, 0.006)


def test_schema_mismatch_is_retried_once():
    model, _ = api((200, '{"town": 1}', "end_turn"), (200, '{"city": "Ankara"}', "end_turn"))
    assert model.complete(**ASK).city == "Ankara"
    assert [c.ok for c in model.calls] == [False, True]


@pytest.mark.parametrize(
    "text, stop", [('{"town": 1}', "end_turn"), ('{"ci', "max_tokens"), ("", "schema_enforcement_failed")]
)
def test_second_schema_failure_raises(text, stop):
    model, _ = api((200, text, stop), (200, text, stop))
    with pytest.raises(SchemaError):
        model.complete(**ASK)
    assert len(model.calls) == 2


@pytest.mark.parametrize("reply", [(401, "", ""), (429, "", ""), (500, "", ""), (200, "", "refusal")])
def test_provider_errors_are_not_retried_as_schema_errors(reply):
    model, _ = api(reply)
    with pytest.raises(LLMError) as error:
        model.complete(**ASK)
    assert not isinstance(error.value, SchemaError)
    assert len(model.calls) == 1


def test_missing_credentials_become_an_llm_error(monkeypatch, tmp_path):
    for name in [n for n in os.environ if n.startswith("ANTHROPIC_")]:
        monkeypatch.delenv(name)
    for name in ("HOME", "USERPROFILE", "APPDATA", "XDG_CONFIG_HOME"):
        monkeypatch.setenv(name, str(tmp_path))
    with pytest.raises(LLMError, match="kimlik bilgisi"):
        AnthropicLLM().complete(**ASK)


def cli(monkeypatch, payload, code=0):
    out = payload if isinstance(payload, str) else json.dumps(payload)
    monkeypatch.setattr(llm_module.shutil, "which", lambda _: "claude")
    monkeypatch.setattr(
        llm_module.subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess(a, code, stdout=out, stderr=""),
    )
    return ClaudeCliLLM()


def test_cli_reads_structured_output_and_usage(monkeypatch):
    usage = {
        "input_tokens": 2,
        "cache_creation_input_tokens": 10,
        "cache_read_input_tokens": 5,
        "output_tokens": 7,
    }
    model = cli(
        monkeypatch, {"structured_output": {"city": "Ankara"}, "usage": usage, "total_cost_usd": 0.01}
    )
    assert model.complete(**ASK).city == "Ankara"
    assert (model.calls[0].input_tokens, model.calls[0].output_tokens) == (17, 7)


def test_cli_crash_is_an_llm_error(monkeypatch):
    with pytest.raises(LLMError):
        cli(monkeypatch, "not json", code=1).complete(**ASK)
