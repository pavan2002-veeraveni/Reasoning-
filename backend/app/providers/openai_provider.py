from openai import APIConnectionError, APITimeoutError, BadRequestError, OpenAI, RateLimitError, APIStatusError

from app.errors import ProviderClientError, ProviderTimeoutError, TransientProviderError
from app.providers.base import CallOptions, ProviderResponse


class OpenAIProvider:
    name = "openai"

    def __init__(self, api_key: str):
        if not api_key:
            raise ProviderClientError("OPENAI_API_KEY is not configured in server environment.")
        self._client = OpenAI(api_key=api_key)

    def generate(self, messages: list[dict[str, str]], options: CallOptions) -> ProviderResponse:
        kwargs = {
            "model": options.model,
            "messages": messages,
            "temperature": options.temperature,
            "max_tokens": options.max_output_tokens,
            "timeout": options.timeout_seconds,
        }
        if options.json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        try:
            completion = self._client.chat.completions.create(**kwargs)
        except APITimeoutError as exc:
            raise ProviderTimeoutError(f"OpenAI timeout: {exc}") from exc
        except (RateLimitError, APIConnectionError) as exc:
            raise TransientProviderError(f"Transient OpenAI error: {exc}") from exc
        except BadRequestError as exc:
            raise ProviderClientError(f"OpenAI client error: {exc}") from exc
        except APIStatusError as exc:
            if exc.status_code >= 500:
                raise TransientProviderError(f"OpenAI server error ({exc.status_code})") from exc
            raise ProviderClientError(f"OpenAI HTTP error ({exc.status_code})") from exc

        choice = completion.choices[0].message.content or ""
        usage = completion.usage
        return ProviderResponse(
            content=choice,
            model=completion.model or options.model,
            prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
            total_tokens=getattr(usage, "total_tokens", 0) or 0,
        )
