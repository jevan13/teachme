"""Configuration and structured chat requests for the vLLM tutor."""

from openai import APIConnectionError, APIStatusError, OpenAI, OpenAIError
from openai.types.shared_params import ResponseFormatJSONSchema, ResponseFormatText
from pydantic import BaseModel

from teachme.config import setting
from teachme.observability import observation, update_observation


DEFAULT_VLLM_MODEL = "Qwen/Qwen2.5-1.5B-Instruct"
DEFAULT_VLLM_URL = "http://127.0.0.1:8002/v1"


class LocalModelError(RuntimeError):
    """The configured vLLM server could not complete a request."""


def local_tutor_model() -> str | None:
    """Return the selected vLLM model, or None for the default OpenAI tutor."""
    provider = (setting("TEACHME_LLM_PROVIDER") or "openai").strip().lower()
    if provider == "openai":
        return None
    if provider == "vllm":
        return setting("TEACHME_VLLM_MODEL") or DEFAULT_VLLM_MODEL
    raise ValueError("Set TEACHME_LLM_PROVIDER to openai or vllm.")


def local_client() -> OpenAI:
    """Connect to vLLM using its own endpoint and credentials."""
    return OpenAI(
        base_url=setting("TEACHME_VLLM_BASE_URL") or DEFAULT_VLLM_URL,
        api_key=setting("TEACHME_VLLM_API_KEY") or "EMPTY",
        timeout=60,
        max_retries=0,
    )


def local_completion(
    client: OpenAI,
    model: str,
    instructions: str,
    content: str,
    *,
    operation: str,
    max_tokens: int,
    schema: type[BaseModel] | None = None,
) -> str:
    """Request plain text or JSON constrained to a Pydantic model's schema."""
    response_format: ResponseFormatText | ResponseFormatJSONSchema = {"type": "text"}
    if schema is not None:
        response_format = {
            "type": "json_schema",
            "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema()},
        }
    with observation(f"vllm-{operation}", "generation", model=model):
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": instructions},
                    {"role": "user", "content": content},
                ],
                response_format=response_format,
                temperature=0,
                max_tokens=max_tokens,
            )
        except APIConnectionError as error:
            raise LocalModelError("Could not reach the local vLLM server. Check that it is running.") from error
        except APIStatusError as error:
            raise LocalModelError(f"The local vLLM server rejected the request (HTTP {error.status_code}).") from error
        except OpenAIError as error:
            raise LocalModelError("The local vLLM server could not complete the request.") from error
        if response.usage is not None:
            update_observation(
                model=response.model,
                usage_details={"input": response.usage.prompt_tokens, "output": response.usage.completion_tokens},
            )
    if not response.choices:
        return ""
    return response.choices[0].message.content or ""
