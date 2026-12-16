"""Interfaces for pluggable generation/reasoning backends."""
from __future__ import annotations

import abc
from dataclasses import dataclass, field
from typing import Any

from ..schemas import Answer, Conflict, Evidence, Grade, Plan, Verification


@dataclass
class PlanContext:
    lexicon: dict[str, Any]
    as_of: str


@dataclass
class GradeContext:
    iteration: int
    max_iterations: int


@dataclass
class TemporalContext:
    conflicts: list[Conflict] = field(default_factory=list)
    superseded_chunk_ids: list[str] = field(default_factory=list)
    current_doc_ids: list[str] = field(default_factory=list)


class LLMBackend(abc.ABC):
    """A backend implements the four cognitive tasks of the agent.

    ``heuristic`` is a deterministic offline implementation; ``ollama`` and
    ``openai_compat`` wrap local / hosted instruction-tuned LLMs with the same contract.
    """

    name: str = "base"

    def __init__(self) -> None:
        self.usage: dict[str, int] = {"prompt_tokens": 0, "completion_tokens": 0}

    def begin_query(self) -> None:
        self.usage = {"prompt_tokens": 0, "completion_tokens": 0}

    def _add_usage(self, prompt_text: str, completion_text: str) -> None:
        from ..text import approx_tokens
        self.usage["prompt_tokens"] += approx_tokens(prompt_text)
        self.usage["completion_tokens"] += approx_tokens(completion_text)

    @property
    def total_tokens(self) -> int:
        return self.usage["prompt_tokens"] + self.usage["completion_tokens"]

    @abc.abstractmethod
    def plan(self, query: str, ctx: PlanContext) -> Plan: ...

    @abc.abstractmethod
    def grade(self, query: str, plan: Plan, evidence: list[Evidence], ctx: GradeContext) -> Grade: ...

    @abc.abstractmethod
    def synthesize(self, query: str, plan: Plan, evidence: list[Evidence],
                   temporal: TemporalContext, ctx: GradeContext) -> Answer: ...

    @abc.abstractmethod
    def verify(self, query: str, plan: Plan, answer: Answer, evidence: list[Evidence],
               ctx: GradeContext) -> Verification: ...
