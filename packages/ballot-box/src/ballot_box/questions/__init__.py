"""Questions: what voters answer, how answers become evmlr votes, and how votes are counted.

evmlr encrypts, mixes and decrypts votes: a vote is one of the election's
candidates or blank, and every ballot proves its vote is one. This package
gives them meaning, in two versioned, separate steps:

- an **encoding** turns an answer into a vote (in the booth, mirrored in
  TypeScript) and decodes the votes after the count, rejecting malformed ones
  (:mod:`.encodings`);
- a **counting method** turns the valid answers into a result (:mod:`.methods`).

Both names are part of the question's spec, which is bound into the
question's evmlr election id, so a count cannot be reinterpreted later.

The proof leaves one vote an encoding can refuse: a blank one, where the
question requires a choice. The count discards such votes and reports them
(:func:`tally`); since votes are anonymous by then, anyone can recheck the
list from the published output.
"""

from .encodings import ENCODINGS, Encoding, Malformed
from .methods import METHODS
from .spec import QuestionSpec, crypto_id
from .tally import Discarded, tally

__all__ = [
    "ENCODINGS",
    "METHODS",
    "Discarded",
    "Encoding",
    "Malformed",
    "QuestionSpec",
    "crypto_id",
    "tally",
]
