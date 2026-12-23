from typing import Annotated

from pydantic import BaseModel, Field, field_validator
from uuid import UUID


class AgentChatRequest(BaseModel):
    message: Annotated[str, Field(min_length=1, max_length=4000)]
    conversation_id: UUID | None = None

    @field_validator("message")
    @classmethod
    def reject_whitespace_only(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("message cannot contain only whitespace")
        return value


class AgentChatResponse(BaseModel):
    reply: str


class ConversationCreateResponse(BaseModel):
    id: str
    created_at: object
    updated_at: object
    message_count: int = 0


class ConversationMessageCreate(BaseModel):
    content: Annotated[str, Field(min_length=1, max_length=4000)]

    @field_validator("content")
    @classmethod
    def reject_whitespace_only(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("content cannot contain only whitespace")
        return value


class ConversationMessageResponse(BaseModel):
    id: UUID
    sequence: int
    role: str
    content: str
    created_at: object


class ConversationResponse(ConversationCreateResponse):
    messages: list[ConversationMessageResponse] = []


class ConversationListResponse(BaseModel):
    items: list[ConversationCreateResponse]
    limit: int
    offset: int
