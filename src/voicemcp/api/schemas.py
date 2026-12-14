"""Pydantic schemas for request and response bodies."""

from datetime import datetime

from pydantic import BaseModel, Field


class CloneIn(BaseModel):
    text: str = Field(min_length=1)


class ErrorBody(BaseModel):
    code: str
    message: str


class ProfileOut(BaseModel):
    id: str
    created_at: datetime
    sample_duration_s: float
    consent_confirmed: bool
    active: bool


class JobErrorOut(BaseModel):
    code: str
    message: str


class JobOut(BaseModel):
    id: str
    status: str
    attempts: int
    created_at: datetime
    updated_at: datetime
    error: JobErrorOut | None = None
    audio_url: str | None = None


class SubmitOut(BaseModel):
    job_id: str
    status: str
    replayed: bool
    idempotency_key: str | None
    poll_url: str
