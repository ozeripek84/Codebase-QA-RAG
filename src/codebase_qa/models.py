"""The model that words the answer. Which one is a setting: see .env.example. Empty means: no model."""

import os
from collections.abc import Callable

Model = Callable[[str, str], str]  # (system text, user text) -> answer


def openai_compatible(name: str) -> Model:
    """OpenAI and every service or server that speaks its format."""
    from openai import OpenAI

    return _chat(OpenAI(), name)  # reads OPENAI_BASE_URL and OPENAI_API_KEY


def ollama(name: str) -> Model:
    """A local model, asked the same way every time, so that a measurement can be repeated."""
    from openai import OpenAI

    url = os.environ.get("OPENAI_BASE_URL") or "http://127.0.0.1:11434/v1"
    return _chat(OpenAI(base_url=url, api_key="none"), name, temperature=0, seed=7, max_tokens=120)


def _chat(client, name: str, **options) -> Model:
    def complete(system: str, user: str) -> str:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        reply = client.chat.completions.create(model=name, messages=messages, **options)
        return reply.choices[0].message.content or ""

    return complete


def anthropic(name: str = "") -> Model:
    from anthropic import Anthropic

    client = Anthropic()  # reads ANTHROPIC_API_KEY
    options = {}
    if not name:  # these options fit the default model; not every model accepts them
        name = "claude-opus-5-6"
        options = {
            "output_config": {"effort": "low"},
            "betas": ["server-side-fallback-2026-07-01"],
            "fallbacks": "default",
        }

    def complete(system: str, user: str) -> str:
        messages = [{"role": "user", "content": user}]
        reply = client.beta.messages.create(model=name, max_tokens=16000, system=system, messages=messages, **options)
        if reply.stop_reason == "refusal":
            return "The model declined to answer."
        return "".join(block.text for block in reply.content if block.type == "text")

    return complete


def chosen() -> str:
    """The setting as "provider:model". MODEL is the older, single setting and still works."""
    provider, name = os.environ.get("LLM_PROVIDER", ""), os.environ.get("LLM_MODEL", "")
    return f"{provider}:{name}" if provider else os.environ.get("MODEL", "")


def load(setting: str | None = None) -> Model | None:
    setting = chosen() if setting is None else setting
    provider, _, name = setting.partition(":")
    if not setting:
        return None
    if provider in ("anthropic", "claude"):
        return anthropic(name)
    if provider in ("ollama", "openai") and name:
        return {"ollama": ollama, "openai": openai_compatible}[provider](name)
    raise ValueError(f"unknown model setting: {setting!r}. See .env.example")
