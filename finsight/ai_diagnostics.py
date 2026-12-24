"""Redacted authentication diagnostics. Run this module for a local config check."""
import os
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values


def authentication_diagnostic(error):
    """Describe a 401 using known codes. Provider messages can contain secrets."""
    code = getattr(error, "code", None)
    if code == "invalid_api_key":
        return "OpenAI rejected the configured API key (HTTP 401, invalid_api_key)."
    if code == "ip_not_authorized":
        return "OpenAI rejected the request's network address (HTTP 401, ip_not_authorized)."
    return "OpenAI rejected authentication (HTTP 401, unclassified reason)."


def configuration_summary(env, dotenv):
    """Report where configuration comes from without showing its values."""
    def source(name):
        if name in env:
            if not env[name].strip():
                return "process environment (empty)"
            if dotenv.get(name) and env[name].strip() != dotenv[name].strip():
                return "process environment (differs from .env)"
            return "process environment"
        return ".env" if (dotenv.get(name) or "").strip() else "unset"

    base_url = env.get("OPENAI_BASE_URL", dotenv.get("OPENAI_BASE_URL"))
    try:
        url = urlsplit(base_url or "https://api.openai.com/v1")
        official = (url.scheme == "https" and url.hostname == "api.openai.com"
                    and url.port in (None, 443) and url.path.rstrip("/") == "/v1"
                    and url.username is None and not url.query and not url.fragment)
    except ValueError:
        official = False
    return {
        "API key source": source("OPENAI_API_KEY"),
        "API endpoint": "standard OpenAI" if official else "custom or invalid override",
        "Organization override source": source("OPENAI_ORG_ID"),
        "Project override source": source("OPENAI_PROJECT_ID"),
    }


if __name__ == "__main__":
    dotenv = dotenv_values(Path(__file__).resolve().parent.parent / ".env")
    for label, value in configuration_summary(os.environ, dotenv).items():
        print(f"{label}: {value}")
