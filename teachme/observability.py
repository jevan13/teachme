"""Opt-in Langfuse timing and outcome telemetry for a study turn."""

import logging
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from functools import lru_cache, wraps
from typing import Literal, ParamSpec, TypeVar

from langfuse import Langfuse
from openai.types.responses import Response

from teachme.config import setting

logger = logging.getLogger(__name__)
_client: ContextVar[Langfuse | None] = ContextVar("study_trace_client", default=None)
_observation: ContextVar = ContextVar("study_observation", default=None)
P = ParamSpec("P")
T = TypeVar("T")
ObservationType = Literal["span", "agent", "retriever", "generation"]


@lru_cache(maxsize=1)
def trace_client() -> Langfuse | None:
    if (setting("LANGFUSE_TRACING_ENABLED") or "").lower() != "true":
        return None
    public_key = setting("LANGFUSE_PUBLIC_KEY")
    secret_key = setting("LANGFUSE_SECRET_KEY")
    base_url = setting("LANGFUSE_BASE_URL")
    if not (public_key and secret_key and base_url):
        logger.warning("Langfuse tracing is enabled but project configuration is incomplete.")
        return None
    try:
        return Langfuse(public_key=public_key, secret_key=secret_key, base_url=base_url)
    except Exception:
        logger.warning("Could not initialise Langfuse tracing.")
        return None


@contextmanager
def observation(name: str, kind: ObservationType = "span", *, model: str | None = None) -> Iterator[None]:
    client = _client.get()
    if client is None:
        yield
        return
    stack = ExitStack()
    try:
        options = {"model": model} if model is not None else {}
        span = stack.enter_context(client.start_as_current_observation(name=name, as_type=kind, **options))
    except Exception:
        logger.warning("Could not start a Langfuse observation.")
        yield
        return
    token = _observation.set(span)
    try:
        yield
    except Exception as error:
        update_observation(level="ERROR", status_message=type(error).__name__)
        raise
    finally:
        _observation.reset(token)
        # Close without the exception so SDK telemetry never receives its message or stack trace.
        try:
            stack.close()
        except Exception:
            logger.warning("Could not finish a Langfuse observation.")


def update_observation(**fields: object) -> None:
    if (span := _observation.get()) is not None:
        try:
            span.update(**fields)
        except Exception:
            logger.warning("Could not update a Langfuse observation.")


def openai_usage(response: Response) -> None:
    if _observation.get() is None:
        return
    usage = getattr(response, "usage", None)
    if usage is None:
        return
    cached = getattr(usage.input_tokens_details, "cached_tokens", None) or 0
    counts = {"input": usage.input_tokens - cached, "output": usage.output_tokens}
    if cached:
        counts["input_cached_tokens"] = cached
    update_observation(model=response.model, usage_details=counts)


@contextmanager
def study_trace() -> Iterator[None]:
    token = _client.set(trace_client())
    try:
        with observation("teachme-study-turn"):
            yield
    finally:
        _client.reset(token)


def traced_step(name: str, kind: ObservationType = "span") -> Callable[[Callable[P, T]], Callable[P, T]]:
    def decorate(function: Callable[P, T]) -> Callable[P, T]:
        @wraps(function)
        def wrapped(*args: P.args, **kwargs: P.kwargs) -> T:
            with observation(name, kind):
                return function(*args, **kwargs)

        return wrapped

    return decorate
