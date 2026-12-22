from typing import Annotated

from pydantic import BaseModel, Field, field_validator


class AgentChatRequest(BaseModel):
    message: Annotated[str, Field(min_length=1, max_length=4000)]

    @field_validator("message")
    @classmethod
    def reject_whitespace_only(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("message cannot contain only whitespace")
        return value


class AgentChatResponse(BaseModel):
    reply: str
