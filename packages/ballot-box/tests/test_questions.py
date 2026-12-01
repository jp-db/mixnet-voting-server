import pytest
from pydantic import ValidationError

import evmlr
from ballot_box.questions import ENCODINGS, QuestionSpec, tally

SPEC = QuestionSpec(title="Q", answers=["a", "b", "c", "d"], min_choices=1)
BLANK_OK = QuestionSpec(title="Q", answers=["a", "b", "c", "d"], min_choices=0)
ENC = ENCODINGS["candidate/v1"]


@pytest.mark.parametrize("answer", [(0,), (3,)])
def test_round_trip(answer):
    assert ENC.encode(SPEC, answer) == answer[0]
    assert ENC.decode(SPEC, ENC.encode(SPEC, answer)) == answer


def test_blank_round_trip_where_allowed():
    assert ENC.encode(BLANK_OK, ()) == evmlr.BLANK
    assert ENC.decode(BLANK_OK, evmlr.BLANK) == ()


@pytest.mark.parametrize("answer", [(), (0, 1), (4,), (1, 1), (-1,)])
def test_encode_refuses_invalid_answers(answer):
    with pytest.raises(ValueError):
        ENC.encode(SPEC, answer)


@pytest.mark.parametrize(
    ("vote", "reason"),
    [
        (evmlr.BLANK, "too_few_choices"),  # a ballot can prove a blank vote where one is required
        (4, "no_such_answer"),
        (-2, "no_such_answer"),
    ],
)
def test_malformed_votes(vote, reason):
    result, discarded = tally(SPEC, [vote, 0])
    assert [(d.index, d.reason) for d in discarded] == [(0, reason)]
    assert result == {"counts": [1, 0, 0, 0], "blank": 0, "valid": 1, "discarded": 1}


def test_blank_votes_are_counted_where_allowed():
    result, discarded = tally(BLANK_OK, [evmlr.BLANK, 2, evmlr.BLANK])
    assert not discarded
    assert result == {"counts": [0, 0, 1, 0], "blank": 2, "valid": 3, "discarded": 0}


@pytest.mark.parametrize(
    "bad",
    [
        {"answers": []},
        {"answers": ["a", "a"]},
        {"answers": ["a", " "]},
        {"answers": ["a", "b"], "max_choices": 2},  # a ballot proves one choice
        {"answers": ["a", "b"], "min_choices": 2},
        {"answers": [str(i) for i in range(evmlr.MAX_CANDIDATES + 1)]},
        {"answers": ["a"], "encoding": "n_of_m/v1"},
        {"answers": ["a"], "extra": 1},
    ],
)
def test_spec_validation(bad):
    with pytest.raises(ValidationError):
        QuestionSpec(title="Q", **bad)


def test_vectors_file_is_current():
    """test-vectors/encodings.json is what the encoders produce (the booth's tests read it)."""
    from ballot_box.questions import vectors

    assert vectors.PATH.read_text() == vectors.render(), "run: python -m ballot_box.questions.vectors"
