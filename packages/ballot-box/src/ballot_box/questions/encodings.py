"""Encodings: answers to evmlr votes and back.

Each encoding is versioned (``name/vN``) and never changes once released:
a counted election must decode the same way forever. The booth's TypeScript
encoder must produce exactly what :meth:`Encoding.encode` produces here.
"""

from __future__ import annotations

from typing import Protocol

import evmlr

from .spec import QuestionSpec

Answer = tuple[int, ...]
"""The chosen answer indices, ascending: one, or none for a blank vote."""


class Malformed(ValueError):
    """A decrypted vote that no voter using the booth could have produced."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class Encoding(Protocol):
    name: str

    def encode(self, spec: QuestionSpec, answer: Answer) -> int:
        """Raises ``ValueError`` if ``answer`` is not a valid answer to ``spec``."""
        ...

    def decode(self, spec: QuestionSpec, vote: int) -> Answer:
        """Raises :class:`Malformed` if ``vote`` is not an encoded answer to ``spec``."""
        ...


class CandidateV1:
    """The vote is the chosen answer's index, or ``evmlr.BLANK`` for none.

    It is what an evmlr ballot proves: a candidate of the election, whose
    candidates are the question's answers, or a blank vote. So a verified
    count holds nothing else, except a blank vote where ``min_choices`` is 1,
    which the proof cannot rule out and the count discards.
    """

    name = "candidate/v1"

    def encode(self, spec: QuestionSpec, answer: Answer) -> int:
        if len(set(answer)) != len(answer):
            raise ValueError("an answer is chosen twice")
        if any(not 0 <= i < len(spec.answers) for i in answer):
            raise ValueError("no such answer")
        if not spec.min_choices <= len(answer) <= spec.max_choices:
            raise ValueError(f"choose between {spec.min_choices} and {spec.max_choices} answers")
        return answer[0] if answer else evmlr.BLANK

    def decode(self, spec: QuestionSpec, vote: int) -> Answer:
        if vote == evmlr.BLANK:
            if spec.min_choices > 0:
                raise Malformed("too_few_choices")
            return ()
        if not 0 <= vote < len(spec.answers):
            raise Malformed("no_such_answer")
        return (vote,)


ENCODINGS: dict[str, Encoding] = {e.name: e for e in (CandidateV1(),)}
