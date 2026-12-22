"""The only module that talks to a model provider."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from typing import TYPE_CHECKING, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

if TYPE_CHECKING:
    import anthropic

DEFAULT_MODEL = "claude-opus-5-6"
DEFAULT_EFFORT = "medium"
MAX_TOKENS = 16000

# List price, USD per million tokens: input, output. Requests do not use prompt caching.
PRICES = {
    "claude-opus-5-6": (4.00, 20.00),
    "claude-sonnet-5-6": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    """The provider could not return an answer."""


class SchemaError(LLMError):
    """The answer did not match the schema."""


class CallRecord(BaseModel):
    step: str
    provider: str
    model: str
    effort: str
    prompt_version: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = None
    seconds: float = 0.0
    ok: bool = True
    error: str | None = None


class LLM(Protocol):
    calls: list[CallRecord]

    def complete(self, *, step: str, prompt_version: str, system: str, user: str, schema: type[T]) -> T: ...


class _Base:
    provider = ""

    def __init__(self, model: str = DEFAULT_MODEL, effort: str = DEFAULT_EFFORT):
        self.model = model
        self.effort = effort
        self.calls: list[CallRecord] = []

    def complete(self, *, step: str, prompt_version: str, system: str, user: str, schema: type[T]) -> T:
        """Retries once when the answer does not match the schema. Every attempt is recorded."""
        for attempt in (1, 2):
            record = CallRecord(
                step=step,
                provider=self.provider,
                model=self.model,
                effort=self.effort,
                prompt_version=prompt_version,
            )
            self.calls.append(record)
            began = time.perf_counter()
            try:
                return self._call(record, system, user, schema)
            except (ValidationError, json.JSONDecodeError, SchemaError) as exc:
                record.ok, record.error = False, f"{type(exc).__name__}: {str(exc)[:300]}"
                if attempt == 2:
                    raise SchemaError("Model çıktısı iki denemede de şemaya uymadı.") from exc
            except LLMError as exc:
                record.ok, record.error = False, str(exc)[:300]
                raise
            finally:
                record.seconds = round(time.perf_counter() - began, 2)
        raise AssertionError("unreachable")

    def _call(self, record: CallRecord, system: str, user: str, schema: type[T]) -> T:
        raise NotImplementedError


class AnthropicLLM(_Base):
    """Claude API. Credentials come from the environment."""

    provider = "anthropic"

    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        effort: str = DEFAULT_EFFORT,
        client: anthropic.Anthropic | None = None,
    ):
        import anthropic  # slow import, not needed to show a recorded run

        super().__init__(model, effort)
        self.client = client or anthropic.Anthropic()

    def _call(self, record: CallRecord, system: str, user: str, schema: type[T]) -> T:
        import anthropic

        try:
            response = self.client.messages.parse(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config={"effort": self.effort},
                output_format=schema,
            )
        except anthropic.AuthenticationError as exc:
            raise LLMError("Claude API kimlik bilgisi geçersiz veya eksik.") from exc
        except anthropic.RateLimitError as exc:
            raise LLMError("Claude API hız sınırına ulaşıldı.") from exc
        except anthropic.APIStatusError as exc:
            raise LLMError(f"Claude API hatası ({exc.status_code}).") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMError("Claude API'ye bağlanılamadı.") from exc
        except TypeError as exc:  # the SDK raises a bare TypeError when no credentials are configured
            if "authentication" not in str(exc):
                raise
            raise LLMError("Claude API kimlik bilgisi bulunamadı.") from exc

        record.input_tokens = response.usage.input_tokens
        record.output_tokens = response.usage.output_tokens
        if self.model in PRICES:
            price_in, price_out = PRICES[self.model]
            record.cost_usd = round(
                (record.input_tokens * price_in + record.output_tokens * price_out) / 1e6, 6
            )
        if response.stop_reason == "refusal":
            raise LLMError("Model isteği reddetti.")
        if response.stop_reason != "end_turn" or response.parsed_output is None:
            raise SchemaError(f"Kullanılabilir çıktı yok: {response.stop_reason}")
        return response.parsed_output


class ClaudeCliLLM(_Base):
    """Local Claude Code session. For development and evals without an API key.

    `cost_usd` is the list price the CLI reports, not necessarily an amount billed.
    """

    provider = "claude-cli"

    def _call(self, record: CallRecord, system: str, user: str, schema: type[T]) -> T:
        executable = shutil.which("claude")
        if not executable:
            raise LLMError("claude komutu bulunamadı.")
        command = [executable, "-p", "--model", self.model, "--effort", self.effort]
        command += ["--tools", "", "--strict-mcp-config", "--safe-mode", "--no-session-persistence"]
        command += ["--output-format", "json", "--system-prompt", system]
        command += ["--json-schema", json.dumps(schema.model_json_schema(), ensure_ascii=False)]
        try:
            # An empty working directory keeps project files such as CLAUDE.md out of the context.
            with tempfile.TemporaryDirectory() as cwd:
                done = subprocess.run(
                    command, input=user, capture_output=True, encoding="utf-8", timeout=300, cwd=cwd
                )
        except subprocess.TimeoutExpired as exc:
            raise LLMError("claude komutu zaman aşımına uğradı.") from exc
        try:
            payload = json.loads(done.stdout)
        except json.JSONDecodeError as exc:
            raise LLMError(f"claude komutu başarısız (kod {done.returncode}).") from exc

        usage = payload.get("usage") or {}
        record.input_tokens = sum(
            usage.get(k) or 0
            for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
        )
        record.output_tokens = usage.get("output_tokens") or 0
        record.cost_usd = payload.get("total_cost_usd")
        if payload.get("structured_output") is None:
            if payload.get("is_error") and "structured" not in str(payload.get("subtype")):
                raise LLMError(f"claude komutu hata döndürdü: {payload.get('subtype')}")
            raise SchemaError("Şemalı çıktı yok.")
        return schema.model_validate(payload["structured_output"])


def from_env() -> _Base:
    provider = os.getenv("LLM_PROVIDER", "anthropic")
    model = os.getenv("LLM_MODEL", DEFAULT_MODEL)
    effort = os.getenv("LLM_EFFORT", DEFAULT_EFFORT)
    if provider == "anthropic":
        return AnthropicLLM(model, effort)
    if provider == "claude-cli":
        return ClaudeCliLLM(model, effort)
    raise ValueError(f"Bilinmeyen LLM_PROVIDER: {provider}")
