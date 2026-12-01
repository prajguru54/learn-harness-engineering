"""
Build the Anthropic SDK client pointed at the Elitea proxy.

Why a factory function instead of a module-level client:
- Tests can call it with a fake token to verify the error path.
- Later phases can pass extra kwargs (timeout, retry policy) without
  changing every call site.
"""

import os

import anthropic
from dotenv import load_dotenv

load_dotenv()  # loads .env from cwd (or any parent) into os.environ

ELITEA_BASE_URL = "https://next.elitea.ai/llm"
MODEL = "global.anthropic.claude-sonnet-5-5"


def build_client() -> anthropic.Anthropic:
    """Return an SDK client configured for Elitea.

    Raises RuntimeError (not KeyError) so callers get a clear message
    without needing to know which env var to look up.
    """
    pat = os.environ.get("ELITEA_PAT")
    if not pat:
        raise RuntimeError(
            "ELITEA_PAT is not set. "
            "Export it in your shell before running: export ELITEA_PAT=<your-token>"
        )
    return anthropic.Anthropic(
        api_key=pat,
        base_url=ELITEA_BASE_URL,
    )
