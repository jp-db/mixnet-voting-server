"""Test vectors for the encodings, shared with the booth's TypeScript encoder.

``python -m ballot_box.questions.vectors`` rewrites ``test-vectors/encodings.json``
at the repository root. Both test suites check their encoder against that file,
so the two stay identical. Regenerate it only when adding an encoding or cases:
a released encoding never changes.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import evmlr

from .encodings import ENCODINGS
from .spec import QuestionSpec
from .tally import tally

PATH = Path(__file__).resolve().parents[5] / "test-vectors" / "encodings.json"

_SPECS: list[dict[str, Any]] = [
    {"title": "One of three", "answers": ["a", "b", "c"], "min_choices": 1, "max_choices": 1},
    {"title": "One of four, or blank", "answers": ["a", "b", "c", "d"], "min_choices": 0, "max_choices": 1},
]
_ANSWERS: list[tuple[int, ...]] = [(), (0,), (2,), (3,), (0, 1), (1, 1), (5,), (-1,)]
_DECODE: list[int] = [0, 2, evmlr.BLANK, 3, 4, -2]


def generate() -> dict[str, Any]:
    out: dict[str, Any] = {"blank": evmlr.BLANK, "encodings": {}}
    for name, encoding in ENCODINGS.items():
        cases = []
        for raw in _SPECS:
            spec = QuestionSpec.model_validate({**raw, "encoding": name})
            encode = []
            for answer in _ANSWERS:
                try:
                    encode.append({"answer": list(answer), "vote": encoding.encode(spec, answer)})
                except ValueError:
                    encode.append({"answer": list(answer), "error": True})
            decode = []
            for vote in _DECODE:
                try:
                    decode.append({"vote": vote, "answer": list(encoding.decode(spec, vote))})
                except ValueError as e:
                    decode.append({"vote": vote, "malformed": getattr(e, "reason", str(e))})
            result, discarded = tally(spec, _DECODE)
            cases.append(
                {
                    "spec": spec.model_dump(mode="json"),
                    "encode": encode,
                    "decode": decode,
                    "tally": {
                        "votes": _DECODE,
                        "result": result,
                        "discarded": [{"index": d.index, "reason": d.reason} for d in discarded],
                    },
                }
            )
        out["encodings"][name] = cases
    return out


def render() -> str:
    return json.dumps(generate(), indent=1) + "\n"


if __name__ == "__main__":
    PATH.parent.mkdir(exist_ok=True)
    PATH.write_text(render())
    print(f"wrote {PATH}")
