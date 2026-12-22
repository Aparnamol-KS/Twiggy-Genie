from fastapi import APIRouter, Depends, HTTPException, status

from app.api.agent_schemas import AgentChatRequest, AgentChatResponse
from app.api.dependencies import bearer_scheme, get_current_user
from fastapi.security import HTTPAuthorizationCredentials
from app.db.models import User
from app.services.agent import (
    AgentConfigurationError,
    AgentIterationLimitError,
    AgentMCPError,
    AgentProviderError,
    send_message_with_tools,
)


router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/chat", response_model=AgentChatResponse)
async def chat(
    payload: AgentChatRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    _user: User = Depends(get_current_user),
) -> AgentChatResponse:
    # get_current_user validates this bearer token; forward that same user's token
    # so MCP applies its normal request-scoped authentication and ownership checks.
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        reply = await send_message_with_tools(payload.message, credentials.credentials)
    except AgentConfigurationError as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)) from None
    except AgentProviderError as error:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(error)) from None
    except (AgentMCPError, AgentIterationLimitError) as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)) from None
    return AgentChatResponse(reply=reply)
