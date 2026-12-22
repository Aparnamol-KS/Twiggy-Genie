"""Small asynchronous Groq chat service for the Genie agent foundation."""

from groq import APIError, AsyncGroq

from app.core.config import settings


class AgentServiceError(Exception):
    """Safe application-level error raised by the chat service."""


class AgentConfigurationError(AgentServiceError):
    """Groq has not been configured with an API key."""


class AgentProviderError(AgentServiceError):
    """The model provider did not return a usable response."""


def create_groq_client() -> AsyncGroq:
    """Create a Groq client from application settings without a key fallback."""
    if not settings.groq_api_key:
        raise AgentConfigurationError("Genie chat is not configured")
    return AsyncGroq(api_key=settings.groq_api_key)


async def send_message(message: str) -> str:
    """Send one user message to the configured Groq model and return its reply."""
    client = create_groq_client()
    try:
        completion = await client.chat.completions.create(
            model=settings.groq_model,
            messages=[{"role": "user", "content": message}],
        )
        if not completion.choices or not completion.choices[0].message.content:
            raise AgentProviderError("Genie could not generate a reply")
        return completion.choices[0].message.content
    except APIError:
        raise AgentProviderError("Genie is temporarily unavailable") from None
    finally:
        await client.close()
