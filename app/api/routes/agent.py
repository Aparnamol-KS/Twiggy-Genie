import re
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.agent_schemas import (AgentChatRequest, AgentChatResponse, ConversationCreateResponse, ConversationListResponse, ConversationMessageCreate, ConversationMessageResponse, ConversationResponse)
from app.api.dependencies import bearer_scheme, get_current_user
from fastapi.security import HTTPAuthorizationCredentials
from app.db.models import Conversation, ConversationMessage, OrderConfirmation, User
from app.db.session import get_db
from app.services.agent import (
    AgentConfigurationError,
    AgentIterationLimitError,
    AgentMCPError,
    AgentProviderError,
    send_message_with_tools,
    summarize_conversation,
    bound_conversation_history,
    bound_summary_messages,
    compact_tool_result,
    MAX_SUMMARY_CONTEXT_CHARS,
    MAX_SCOPE_CONTEXT_MESSAGES,
    MAX_SCOPE_CONTEXT_CHARS,
    SCOPE_PREDEFINED_REPLIES,
    classify_request_scope,
)
from app.core.config import settings
from app.api.routes.orders import record_conversational_order_approval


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
    request: Request,
    response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> AgentChatResponse:
    supplied_request_id = request.headers.get("x-request-id", "")
    request_id = supplied_request_id if re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", supplied_request_id) else str(uuid4())
    response.headers["X-Request-ID"] = request_id
    # get_current_user validates this bearer token; forward that same user's token
    # so MCP applies its normal request-scoped authentication and ownership checks.
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    history: list[dict[str, object]] = []
    summary: str | None = None
    conversation = None
    if payload.conversation_id is not None:
        conversation = session.scalar(select(Conversation).where(Conversation.id == payload.conversation_id, Conversation.user_id == user.id))
        if conversation is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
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
        # Summarize only when there are enough stored messages to move older
        # context behind the rolling summary. No database lock is held in Groq.
        stored = session.scalars(select(ConversationMessage).where(ConversationMessage.conversation_id == conversation.id).order_by(ConversationMessage.sequence)).all()
        recent_scope_context = [
            {"role": item.role, "content": item.content[:MAX_SCOPE_CONTEXT_CHARS], "tool_name": item.tool_name}
            for item in stored[:-1][-MAX_SCOPE_CONTEXT_MESSAGES:]
        ]
        scope_reply = SCOPE_PREDEFINED_REPLIES.get(
            classify_request_scope(payload.message, recent_scope_context)
        )
        if scope_reply is not None:
            locked = session.scalar(
                select(Conversation).where(
                    Conversation.id == conversation.id,
                    Conversation.user_id == user.id,
                ).with_for_update()
            )
            if locked is not None:
                sequence = session.scalar(
                    select(func.max(ConversationMessage.sequence)).where(
                        ConversationMessage.conversation_id == conversation.id
                    )
                ) or 0
                session.add(ConversationMessage(
                    conversation_id=conversation.id,
                    sequence=sequence + 1,
                    role="assistant",
                    content=scope_reply,
                ))
                session.commit()
            return AgentChatResponse(reply=scope_reply)
        if len(stored) >= settings.conversation_summary_threshold:
            old_marker = conversation.summary_through_sequence
            cutoff_index = max(0, len(stored) - settings.conversation_recent_message_limit)
            eligible = [m for m in stored[:cutoff_index] if old_marker is None or m.sequence > old_marker]
            if eligible:
                base_summary = conversation.summary
                try:
                    summary_messages: list[dict[str, str]] = []
                    for message_row in eligible:
                        content = compact_tool_result(message_row.tool_name or "", message_row.content) if message_row.role == "tool" else message_row.content[:4000]
                        summary_messages.append({"role": message_row.role, "content": content})
                    summary_messages = bound_summary_messages(summary_messages)
                    updated_summary = await summarize_conversation(base_summary, summary_messages, request_id=request_id)
                except Exception:
                    # A summary is an optimization. Provider/configuration
                    # failures must not prevent the bounded chat turn.
                    updated_summary = None
                if updated_summary:
                    result = session.execute(update(Conversation).where(
                        Conversation.id == conversation.id,
                        Conversation.summary_through_sequence == old_marker,
                        Conversation.summary.is_(None) if base_summary is None else Conversation.summary == base_summary,
                    ).values(summary=updated_summary, summary_through_sequence=eligible[-1].sequence))
                    session.commit()
                    if result.rowcount == 1:
                        conversation.summary = updated_summary
                        conversation.summary_through_sequence = eligible[-1].sequence
                    else:
                        session.refresh(conversation)
        summary = conversation.summary[:MAX_SUMMARY_CONTEXT_CHARS] if conversation.summary else None
        marker = conversation.summary_through_sequence or 0
        # Keep the current turn as the explicit final user message in the service.
        recent = [m for m in stored if m.sequence > marker and m.sequence != stored[-1].sequence][-settings.conversation_recent_message_limit:]
        for m in recent:
            if m.role in {"user", "assistant"}:
                item: dict[str, object] = {"role": m.role, "content": m.content}
                if m.tool_calls:
                    item["tool_calls"] = m.tool_calls
                if m.tool_result_metadata:
                    item["tool_result_metadata"] = m.tool_result_metadata
                history.append(item)
            elif m.role == "tool" and m.tool_call_id:
                history.append({"role": "tool", "tool_call_id": m.tool_call_id, "tool_name": m.tool_name or "", "content": m.content})
        history = bound_conversation_history(history)
    else:
        scope_reply = SCOPE_PREDEFINED_REPLIES.get(classify_request_scope(payload.message))
        if scope_reply is not None:
            return AgentChatResponse(reply=scope_reply)
    activity: list[dict[str, object]] = []
    eligible_confirmation = session.scalar(
        select(OrderConfirmation)
        .where(
            OrderConfirmation.user_id == user.id,
            OrderConfirmation.consumed_at.is_(None),
        )
        .order_by(OrderConfirmation.created_at.desc(), OrderConfirmation.id.desc())
        .limit(1)
    )
    eligible_confirmation_id = eligible_confirmation.confirmation_id if eligible_confirmation else None
    approval_recorder = lambda confirmation_id: record_conversational_order_approval(
        session, user, confirmation_id
    )
    approval_context = (
        {"eligible_confirmation_id": eligible_confirmation_id, "approval_recorder": approval_recorder}
        if eligible_confirmation_id is not None else {}
    )
    profile = {
        "city": user.city,
        "diet": user.diet.value,
        "allergens": list(user.allergens),
        "default_budget": float(user.default_budget) if user.default_budget is not None else None,
    }
    try:
        if conversation is None:
            reply = await send_message_with_tools(
                payload.message, credentials.credentials, profile=profile, request_id=request_id,
                **approval_context,
            )
        else:
            if summary:
                reply = await send_message_with_tools(
                    payload.message, credentials.credentials, history=history, activity=activity,
                    summary=summary, profile=profile, request_id=request_id,
                    **approval_context,
                )
            else:
                reply = await send_message_with_tools(
                    payload.message, credentials.credentials, history=history, activity=activity,
                    profile=profile, request_id=request_id,
                    **approval_context,
                )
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
