"""LLM factory and a single helper for reliable structured output."""
import os

from langchain_core.messages import BaseMessage
from pydantic import BaseModel

DEFAULT_MODELS = {"openai": "gpt-4o-mini", "groq": "llama-3.3-70b-versatile"}


class StructuredOutputError(RuntimeError):
    """The model could not produce a valid object for the requested schema."""


def get_llm(model: str | None = None):
    provider = os.getenv("LLM_PROVIDER", "bob").lower()
    name = model or os.getenv("LLM_MODEL") or DEFAULT_MODELS.get(provider)
    if not name and provider != "bob":     # Bob picks its own model; no name needed
        raise RuntimeError(f"Set LLM_MODEL for provider '{provider}'.")
    if provider == "bob":
        from src.bob_llm import BobShellChat
        return BobShellChat()
    if provider == "openai":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model=name, temperature=0, timeout=60, max_retries=2)
    if provider == "groq":
        from langchain_groq import ChatGroq
        return ChatGroq(model=name, temperature=0, timeout=60, max_retries=2)
    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(model=name, temperature=0, timeout=60, max_retries=2)
    if provider == "google":
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(model=name, temperature=0)
    raise RuntimeError(f"Unknown LLM_PROVIDER '{provider}'.")


def call_structured(schema: type[BaseModel], messages: list[BaseMessage]) -> BaseModel:
    """Invoke the model with Pydantic structured output.

    Tries the primary model twice, then an optional fallback model
    (FALLBACK_LLM_MODEL) twice. Raises StructuredOutputError if all fail, so
    callers can use a deterministic fallback instead of crashing.
    """
    models = [get_llm()]
    fallback = os.getenv("FALLBACK_LLM_MODEL")
    if fallback:
        models.append(get_llm(fallback))
    kwargs = {"method": "function_calling"} if os.getenv("LLM_PROVIDER", "bob") in ("openai", "groq") else {}
    last: Exception | None = None
    for llm in models:
        runnable = llm.with_structured_output(schema, **kwargs)
        for _ in range(2):
            try:
                out = runnable.invoke(messages)
                if isinstance(out, dict):
                    out = schema.model_validate(out)
                if out is None:
                    raise ValueError("empty structured output")
                return out
            except Exception as exc:  # malformed output, validation, transient API error
                last = exc
    raise StructuredOutputError(f"{schema.__name__}: {type(last).__name__}") from last
