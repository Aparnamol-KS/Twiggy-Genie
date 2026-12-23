from fastapi import APIRouter, Depends, HTTPException, status
from uuid import UUID
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.agent_schemas import (AgentChatRequest, AgentChatResponse, ConversationCreateResponse, ConversationListResponse, ConversationMessageCreate, ConversationMessageResponse, ConversationResponse)
from app.api.dependencies import bearer_scheme, get_current_user
from fastapi.security import HTTPAuthorizationCredentials
from app.db.models import User
from app.db.models import Conversation, ConversationMessage
from app.db.session import get_db
from app.services.agent import (
    AgentConfigurationError,
    AgentIterationLimitError,
    AgentMCPError,
    AgentProviderError,
    send_message_with_tools,
)


router = APIRouter(prefix="/api/agent", tags=["agent"])


def _metadata(session: Session, conversation: Conversation) -> ConversationCreateResponse:
    count = session.scalar(select(func.count()).select_from(ConversationMessage).where(ConversationMessage.conversation_id == conversation.id)) or 0
    return ConversationCreateResponse(id=str(conversation.id), created_at=conversation.created_at, updated_at=conversation.updated_at, message_count=count)


@router.post("/conversations", response_model=ConversationCreateResponse, status_code=status.HTTP_201_CREATED)
def create_conversation(user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    conversation = Conversation(user_id=user.id)
    session.add(conversation)
    session.commit()
    session.refresh(conversation)
    return _metadata(session, conversation)


@router.get("/conversations", response_model=ConversationListResponse)
def list_conversations(limit: int = 50, offset: int = 0, user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    limit = min(max(limit, 1), 100)
    offset = max(offset, 0)
    rows = session.scalars(select(Conversation).where(Conversation.user_id == user.id).order_by(Conversation.updated_at.desc()).limit(limit).offset(offset)).all()
    return ConversationListResponse(items=[_metadata(session, row) for row in rows], limit=limit, offset=offset)


@router.get("/conversations/{conversation_id}", response_model=ConversationResponse)
def get_conversation(conversation_id: UUID, user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    row = session.scalar(select(Conversation).options(selectinload(Conversation.messages)).where(Conversation.id == conversation_id, Conversation.user_id == user.id))
    if row is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return ConversationResponse(**_metadata(session, row).model_dump(), messages=[ConversationMessageResponse(id=str(m.id), sequence=m.sequence, role=m.role, content=m.content, created_at=m.created_at) for m in row.messages])


@router.post("/conversations/{conversation_id}/messages", response_model=ConversationMessageResponse, status_code=status.HTTP_201_CREATED)
def append_message(conversation_id: UUID, payload: ConversationMessageCreate, user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    row = session.scalar(select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user.id).with_for_update())
    if row is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    sequence = session.scalar(select(func.max(ConversationMessage.sequence)).where(ConversationMessage.conversation_id == row.id)) or 0
    message = ConversationMessage(conversation_id=row.id, sequence=sequence + 1, role="user", content=payload.content)
    session.add(message)
    session.commit()
    session.refresh(message)
    return message


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(conversation_id: UUID, user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    row = session.scalar(select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user.id))
    if row is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    session.delete(row)
    session.commit()


@router.post("/chat", response_model=AgentChatResponse)
async def chat(
    payload: AgentChatRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> AgentChatResponse:
    # get_current_user validates this bearer token; forward that same user's token
    # so MCP applies its normal request-scoped authentication and ownership checks.
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    history: list[dict[str, str]] = []
    conversation = None
    if payload.conversation_id is not None:
        conversation = session.scalar(select(Conversation).where(Conversation.id == payload.conversation_id, Conversation.user_id == user.id))
        if conversation is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
        history = []
        for m in session.scalars(select(ConversationMessage).where(ConversationMessage.conversation_id == conversation.id).order_by(ConversationMessage.sequence)).all():
            if m.role in {"user", "assistant"}:
                item: dict[str, object] = {"role": m.role, "content": m.content}
                if m.tool_calls:
                    item["tool_calls"] = m.tool_calls
                history.append(item)
            elif m.role == "tool" and m.tool_call_id:
                history.append({"role": "tool", "tool_call_id": m.tool_call_id, "content": m.content})
        # Reserve and commit the user turn before external calls; lock ends at commit.
        locked = session.scalar(select(Conversation).where(Conversation.id == conversation.id).with_for_update())
        next_sequence = (session.scalar(select(func.max(ConversationMessage.sequence)).where(ConversationMessage.conversation_id == conversation.id)) or 0) + 1
        try:
            session.add(ConversationMessage(conversation_id=locked.id, sequence=next_sequence, role="user", content=payload.message))
            session.commit()
        except IntegrityError:
            session.rollback()
            locked = session.scalar(select(Conversation).where(Conversation.id == conversation.id, Conversation.user_id == user.id).with_for_update())
            next_sequence = (session.scalar(select(func.max(ConversationMessage.sequence)).where(ConversationMessage.conversation_id == conversation.id)) or 0) + 1
            session.add(ConversationMessage(conversation_id=locked.id, sequence=next_sequence, role="user", content=payload.message))
            session.commit()
    activity: list[dict[str, object]] = []
    try:
        if conversation is None:
            reply = await send_message_with_tools(payload.message, credentials.credentials)
        else:
            reply = await send_message_with_tools(payload.message, credentials.credentials, history=history, activity=activity)
    except AgentConfigurationError as error:
        _persist_activity(session, conversation, user.id, activity)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)) from None
    except AgentProviderError as error:
        _persist_activity(session, conversation, user.id, activity)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(error)) from None
    except (AgentMCPError, AgentIterationLimitError) as error:
        _persist_activity(session, conversation, user.id, activity)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)) from None
    if conversation is not None:
        locked = session.scalar(select(Conversation).where(Conversation.id == conversation.id, Conversation.user_id == user.id).with_for_update())
        if locked is not None:
            sequence = _persist_activity(session, conversation, user.id, activity)
            session.add(ConversationMessage(conversation_id=conversation.id, sequence=sequence + 1, role="assistant", content=reply))
            session.commit()
    return AgentChatResponse(reply=reply)


def _persist_activity(session: Session, conversation: Conversation | None, user_id, activity: list[dict[str, object]]) -> int:
    if conversation is None or not activity:
        return session.scalar(select(func.max(ConversationMessage.sequence)).where(ConversationMessage.conversation_id == conversation.id)) or 0 if conversation else 0
    owned = session.scalar(select(Conversation).where(Conversation.id == conversation.id, Conversation.user_id == user_id).with_for_update())
    if owned is None:
        return 0
    sequence = session.scalar(select(func.max(ConversationMessage.sequence)).where(ConversationMessage.conversation_id == conversation.id)) or 0
    for entry in activity:
        sequence += 1
        session.add(ConversationMessage(conversation_id=conversation.id, sequence=sequence, role=str(entry["role"]), content=str(entry.get("content", "")), tool_calls=entry.get("tool_calls"), tool_call_id=entry.get("tool_call_id"), tool_name=entry.get("tool_name"), tool_result_metadata=entry.get("tool_result_metadata")))
    session.commit()
    return sequence
