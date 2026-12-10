from dataclasses import dataclass
import json
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener


MAX_RESPONSE_BYTES = 256 * 1024
PROVIDER_TIMEOUT = 24  # two attempts stay under nginx's default 60 s proxy timeout
QWEN_CHINA_ENDPOINT = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"


class ProviderError(Exception):
    pass


class ProviderAuthError(ProviderError):
    """The provider refused the key (401/403). Never carries the key or response body."""


class InvalidProviderOutput(Exception):
    pass


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    env: str
    model_env: str
    default_model: str
    endpoint: str

    def public_info(self, env):
        return {
            "id": self.id,
            "name": self.name,
            "configured": bool(self.key(env)),
            "model": self.model(env),
            "env": self.env,
        }

    def key(self, env):
        return env.get(self.env, "").strip()

    def model(self, env):
        return env.get(self.model_env, "").strip() or self.default_model

    def request(self, env, instructions, exercise, *, key=None):
        # A user-supplied key lives only in this call's locals; it is never stored on the provider.
        key = key or self.key(env)
        model = self.model(env)
        url = self.endpoint
        if self.id == "qwen" and env.get("QWEN_REGION", "intl").strip().lower() == "cn":
            url = QWEN_CHINA_ENDPOINT
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.id == "anthropic":
            headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
            payload = {
                "model": model,
                "max_tokens": 1000,
                "system": instructions,
                "messages": [{"role": "user", "content": exercise}],
            }
        elif self.id == "gemini":
            url = self.endpoint.format(model=quote(model, safe=""))
            headers["x-goog-api-key"] = key
            payload = {
                "systemInstruction": {"parts": [{"text": instructions}]},
                "contents": [{"role": "user", "parts": [{"text": exercise}]}],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "maxOutputTokens": 1800,
                },
            }
        else:
            headers["Authorization"] = f"Bearer {key}"
            limit_field = "max_completion_tokens" if self.id == "openai" else "max_tokens"
            payload = {
                "model": model,
                # DeepSeek V4 reasons before answering; reasoning tokens count against this limit.
                limit_field: 4000 if self.id == "deepseek" else 1600,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": instructions},
                    {"role": "user", "content": exercise},
                ],
            }
            if self.id == "deepseek":
                effort = env.get("DEEPSEEK_REASONING", "off").strip().lower()
                if effort == "off":
                    payload["thinking"] = {"type": "disabled"}
                elif effort in ("low", "high", "max"):
                    payload["reasoning_effort"] = effort
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        return Request(url, headers=headers, data=body, method="POST")

    def response_text(self, response):
        try:
            if self.id == "anthropic":
                blocks = response["content"]
                return "".join(block["text"] for block in blocks if block.get("type") == "text")
            if self.id == "gemini":
                parts = response["candidates"][0]["content"]["parts"]
                return "".join(part["text"] for part in parts if "text" in part and not part.get("thought"))
            content = response["choices"][0]["message"]["content"]
            if not isinstance(content, str):
                raise InvalidProviderOutput()
            return content
        except (AttributeError, KeyError, TypeError, IndexError):
            raise InvalidProviderOutput() from None


PROVIDERS = {
    provider.id: provider
    for provider in (
        Provider("openai", "OpenAI", "OPENAI_API_KEY", "OPENAI_MODEL", "gpt-4.1-mini",
                 "https://api.openai.com/v1/chat/completions"),
        Provider("anthropic", "Anthropic", "ANTHROPIC_API_KEY", "ANTHROPIC_MODEL", "claude-sonnet-4-6",
                 "https://api.anthropic.com/v1/messages"),
        Provider("gemini", "Google Gemini", "GEMINI_API_KEY", "GEMINI_MODEL", "gemini-2.5-flash",
                 "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"),
        Provider("deepseek", "DeepSeek", "DEEPSEEK_API_KEY", "DEEPSEEK_MODEL", "deepseek-flash",
                 "https://api.deepseek.com/chat/completions"),
        Provider("qwen", "通义千问 Qwen", "DASHSCOPE_API_KEY", "QWEN_MODEL", "qwen-plus",
                 "https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions"),
    )
}

LOCAL_PROVIDER = {
    "id": "local",
    "name": "本地教练",
    "configured": True,
    "model": "本地规则",
    "env": None,
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def send_request(request):
    try:
        with build_opener(NoRedirect()).open(request, timeout=PROVIDER_TIMEOUT) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
    except HTTPError as error:
        status = error.code
        error.close()
        if status in (401, 403):
            raise ProviderAuthError() from None
        raise ProviderError() from None
    except (URLError, OSError, ValueError) as error:
        # Provider errors can contain request information. Keep client-facing messages generic.
        if hasattr(error, "close"):
            error.close()
        raise ProviderError() from None
    if len(body) > MAX_RESPONSE_BYTES:
        raise InvalidProviderOutput()
    try:
        return json.loads(body)
    except (ValueError, RecursionError):
        raise InvalidProviderOutput() from None
