"""Requests and responses shared by the local server and experiment clients."""

from dataclasses import dataclass
from typing import Annotated

from pydantic import Field


@dataclass(frozen=True)
class GenerationRequest:
    prompt: Annotated[str, Field(min_length=1)]
    max_new_tokens: Annotated[int, Field(ge=1, le=8192)] = 8192
    temperature: Annotated[float, Field(ge=0, le=2, allow_inf_nan=False)] = 0.7


@dataclass(frozen=True)
class GenerationResponse:
    model: str
    text: str
    input_tokens: int
    output_tokens: int
    output_token_ids: list[int]
    stop_reason: str
    generation_seconds: float
