from fastapi import APIRouter, Depends, HTTPException, status

from app.api.agent_schemas import AgentChatRequest, AgentChatResponse
from app.api.dependencies import get_current_user
from app.db.models import User
from app.services.agent import AgentConfigurationError, AgentProviderError, send_message


router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/chat", response_model=AgentChatResponse)
async def chat(
    payload: AgentChatRequest,
    _user: User = Depends(get_current_user),
) -> AgentChatResponse:
    try:
        reply = await send_message(payload.message)
    except AgentConfigurationError as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)) from None
    except AgentProviderError as error:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(error)) from None
    return AgentChatResponse(reply=reply)
