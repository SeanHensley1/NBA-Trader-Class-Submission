"""Verify the .env API key with one read-only OpenAI request."""

import logging
from pathlib import Path


def check_authentication():
    # Keep library diagnostics and exception details out of the output.
    logging.disable(logging.CRITICAL)
    try:
        import openai
        from dotenv import dotenv_values

        env_path = Path(__file__).resolve().parents[2] / ".env"
        api_key = dotenv_values(env_path, interpolate=False).get("OPENAI_API_KEY")
    except Exception:
        return "SDK or .env loading issue"

    if not api_key or not api_key.strip():
        return "API key missing"

    try:
        with openai.OpenAI(
            api_key=api_key.strip(),
            base_url="https://api.openai.com/v1",
            http_client=openai.DefaultHttpxClient(trust_env=False),
            max_retries=0,
            timeout=15.0,
        ) as client:
            client.models.list()
    except openai.AuthenticationError:
        return "invalid API key / authentication failed"
    except openai.PermissionDeniedError:
        return "API key lacks permission to list models"
    except openai.RateLimitError as error:
        if error.code in {"insufficient_quota", "billing_hard_limit_reached"}:
            return "billing or quota issue"
        return "API rate limit exceeded"
    except openai.APIConnectionError:
        return "SDK/network issue"
    except openai.APIStatusError as error:
        if error.status_code == 402:
            return "billing or quota issue"
        return f"OpenAI API request failed (HTTP {error.status_code})"
    except Exception:
        return "SDK/network issue"
    return None


def main():
    failure = check_authentication()
    if failure:
        print(f"OpenAI authentication: FAILURE ({failure})")
        return 1
    print("OpenAI authentication: SUCCESS")


if __name__ == "__main__":
    raise SystemExit(main())
