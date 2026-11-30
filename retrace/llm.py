"""The only place that talks to an LLM. Every call is priced, logged and checked against a cap."""
import json
import os
import time
from dataclasses import dataclass

from . import db

# USD per million tokens (input, output). Anthropic list prices as of November 2026.
PRICES = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50)}
MAX_TOKENS = 4000


class LLMError(Exception):
    pass


@dataclass
class Reply:
    data: dict
    tokens_in: int = 0
    tokens_out: int = 0
    cost: float = 0.0


class Provider:
    name = "base"
    model = ""

    def complete(self, purpose, system, prompt, schema, context) -> Reply:
        """Return JSON matching `schema`. `context` is structured data for the stub only."""
        raise NotImplementedError


class AnthropicProvider(Provider):
    name = "anthropic"

    def __init__(self, model=None, max_spend=None, client=None):
        import anthropic
        self.sdk = anthropic
        self.model = model or os.environ.get("RETRACE_MODEL") or "claude-opus-5-5"
        if self.model not in PRICES:
            raise LLMError(f"No price on file for '{self.model}'. Add it to PRICES in retrace/llm.py first.")
        cap = max_spend if max_spend is not None else os.environ.get("RETRACE_MAX_SPEND_USD")
        if not cap:
            raise LLMError("Set RETRACE_MAX_SPEND_USD in .env before making paid calls.")
        self.max_spend = float(cap)
        self.client = client or anthropic.Anthropic()

    def complete(self, purpose, system, prompt, schema, context):
        price_in, price_out = PRICES[self.model]
        # Assume the worst before calling: about 2 characters per token, and a full-length reply.
        worst = ((len(system) + len(prompt)) / 2 * price_in + MAX_TOKENS * price_out) / 1e6
        spent = db.spent(self.name)
        if spent + worst > self.max_spend:
            raise LLMError(f"Spending cap reached: ${spent:.4f} of ${self.max_spend:.2f} used.")
        try:
            reply = self.client.messages.create(
                model=self.model, max_tokens=MAX_TOKENS, system=system,
                messages=[{"role": "user", "content": prompt}],
                output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}})
        except self.sdk.AuthenticationError as e:
            raise LLMError("The API key was rejected.") from e
        except self.sdk.RateLimitError as e:
            raise LLMError("Rate limited by the provider. Try again shortly.") from e
        except self.sdk.APIStatusError as e:
            raise LLMError(f"Provider error {e.status_code}: {e.message}") from e
        except self.sdk.APIConnectionError as e:
            raise LLMError("Could not reach the provider.") from e
        u = reply.usage
        tokens_in = u.input_tokens + (u.cache_creation_input_tokens or 0) + (u.cache_read_input_tokens or 0)
        result = Reply({}, tokens_in, u.output_tokens, (tokens_in * price_in + u.output_tokens * price_out) / 1e6)
        text = "".join(b.text for b in reply.content if b.type == "text")
        try:
            if reply.stop_reason != "end_turn":
                raise ValueError(reply.stop_reason)
            result.data = json.loads(text)
        except ValueError as e:
            error = LLMError(f"The model did not return a usable answer ({e}).")
            error.reply = result  # it was still billed, so it still gets logged
            raise error from e
        return result


def has_credentials():
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
                or os.environ.get("ANTHROPIC_PROFILE"))


def get_provider(name=None):
    """Real provider when asked for or configured; otherwise the labelled stub."""
    name = name or (os.environ.get("RETRACE_PROVIDER") if has_credentials() else None) or "stub"
    if name == "stub":
        from .stub import StubProvider
        return StubProvider()
    if name == "anthropic":
        return AnthropicProvider()
    raise LLMError(f"Unknown provider '{name}'. Use 'anthropic' or 'stub'.")


class Meter:
    """Wraps a provider for one run and records what each call used."""

    def __init__(self, provider, run_id=None):
        self.provider, self.run_id = provider, run_id
        self.calls = self.tokens_in = self.tokens_out = 0
        self.cost = 0.0

    def ask(self, purpose, system, prompt, schema, context):
        start = time.perf_counter()
        error, reply = None, None
        try:
            reply = self.provider.complete(purpose, system, prompt, schema, context)
        except LLMError as e:
            error, reply = e, getattr(e, "reply", None)
        if reply:
            self.calls += 1
            self.tokens_in += reply.tokens_in
            self.tokens_out += reply.tokens_out
            self.cost += reply.cost
            db.insert("llm_calls", run_id=self.run_id, purpose=purpose, provider=self.provider.name,
                      model=self.provider.model, tokens_in=reply.tokens_in, tokens_out=reply.tokens_out,
                      cost=reply.cost, seconds=time.perf_counter() - start, created=time.time())
        if error:
            raise error
        return reply.data
