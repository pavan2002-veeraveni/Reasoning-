from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


class StructuredReasoningOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reasoning_steps: list[str] = Field(min_length=1, max_length=12)
    answer: str = Field(min_length=1, max_length=300)

    @field_validator("reasoning_steps")
    @classmethod
    def validate_steps(cls, v: list[str]) -> list[str]:
        cleaned = [s.strip() for s in v if isinstance(s, str) and s.strip()]
        if not cleaned:
            raise ValueError("reasoning_steps must contain at least one non-empty step")
        for step in cleaned:
            if len(step) > 400:
                raise ValueError("each reasoning step must be <= 400 characters")
        return cleaned

    @field_validator("answer")
    @classmethod
    def validate_answer(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("answer must be non-empty")
        return cleaned


class ReActStepOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    thought: str = Field(min_length=1, max_length=400)
    action: Literal["calculator", "lookup_fact", "finish"]
    action_input: dict[str, Any] = Field(default_factory=dict)

    @field_validator("thought")
    @classmethod
    def clean_thought(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("thought must be non-empty")
        return cleaned


class VerifierOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pass_check: bool = Field(alias="pass")
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("reason must be non-empty")
        return cleaned


class PlainAnswerOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: str = Field(min_length=1, max_length=300)

    @field_validator("answer")
    @classmethod
    def clean_answer(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("answer must be non-empty")
        return cleaned
