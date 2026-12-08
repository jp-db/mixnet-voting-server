"""Python API over ``evmlr_api.h``.

Every object crosses the boundary as ``bytes`` in the library's canonical
encoding, so nothing here exposes C memory: each function copies its outputs
into Python ``bytes`` and releases the C buffers before returning.

Thread safety: the C library keeps one global random stream and is not
thread-safe, so every call takes a module-wide lock. cffi releases the GIL
while C code runs, so other Python threads (an event loop, for instance) keep
running; but only one evmlr call runs at a time per process. For parallel
work, such as verifying many ballots or counting several elections, use
several processes (Celery workers, ``ProcessPoolExecutor``).
"""

from __future__ import annotations

import enum
import threading
from collections.abc import Sequence
from dataclasses import dataclass, field

from ._evmlr_cffi import ffi, lib

ELECTION_ID_BYTES: int = lib.EVMLR_ELECTION_ID_BYTES
MAX_CANDIDATES: int = lib.evmlr_max_candidates()
"""The most candidates an election can have."""
BLANK: int = lib.EVMLR_BLANK
"""A blank vote (-1)."""

_INT64_MIN, _INT64_MAX = -(2**63), 2**63 - 1

_LOCK = threading.Lock()

Vote = int
"""A vote: a candidate number, ``0`` to ``candidates - 1``, or :data:`BLANK`.
Each ballot proves its vote is one of these, so a verified count holds no
other value."""


class Status(enum.IntEnum):
    """Mirror of ``evmlr_status``; cffi checks the values at build time."""

    OK = lib.EVMLR_OK
    TRUNCATED = lib.EVMLR_ERR_TRUNCATED
    MAGIC = lib.EVMLR_ERR_MAGIC
    VERSION = lib.EVMLR_ERR_VERSION
    TYPE = lib.EVMLR_ERR_TYPE
    PARAMS = lib.EVMLR_ERR_PARAMS
    SHAPE = lib.EVMLR_ERR_SHAPE
    VALUE = lib.EVMLR_ERR_VALUE
    TRAILING = lib.EVMLR_ERR_TRAILING
    NOMEM = lib.EVMLR_ERR_NOMEM
    ARG = lib.EVMLR_ERR_ARG
    KEY = lib.EVMLR_ERR_KEY
    INVALID = lib.EVMLR_ERR_INVALID
    SPACE = lib.EVMLR_ERR_SPACE
    UNSUPPORTED = lib.EVMLR_ERR_UNSUPPORTED
    """No voter's proof for this many servers in this build (LaZer: 2 to 4)."""


class EvmlrError(Exception):
    """A call into the C library failed. ``status`` says why."""

    def __init__(self, status: int, operation: str) -> None:
        self.status = Status(status)
        self.operation = operation
        message = ffi.string(lib.evmlr_strerror(status)).decode()
        super().__init__(f"{operation}: {message} ({self.status.name})")


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ServerKeys:
    """A mixing server's keys. Publish ``public_key``; keep ``keypair`` secret."""

    public_key: bytes
    keypair: bytes = field(repr=False)


@dataclass(frozen=True)
class ParamsInfo:
    k: int
    """Number of mixing servers."""
    candidates: int
    """Number of candidates: a vote is ``0`` to ``candidates - 1``, or :data:`BLANK`."""
    election_id: bytes


@dataclass(frozen=True)
class MixOutput:
    batch: bytes
    """Input for the next server; for the last server, the votes (see :func:`results`)."""
    record: bytes
    """The mix record to publish: the outputs, with one proof of shuffle and decryption."""


@dataclass(frozen=True)
class MixInfo:
    server: int
    n: int
    """How many ciphertexts the server took in and passed on: a server never drops one."""


# ---------------------------------------------------------------------------
# Marshalling helpers
# ---------------------------------------------------------------------------


def _check(status: int, operation: str) -> None:
    if status != lib.EVMLR_OK:
        raise EvmlrError(status, operation)


def _buf(data: bytes | bytearray | memoryview) -> object:
    """A ``uint8_t *`` view of a Python buffer (no copy). Keep ``data`` alive."""
    return ffi.from_buffer("uint8_t[]", data)


def _take(out: object) -> bytes:
    """Copies an ``evmlr_bytes`` into Python and frees the C buffer."""
    try:
        if out.data == ffi.NULL:
            return b""
        return bytes(ffi.buffer(out.data, out.len))
    finally:
        lib.evmlr_bytes_free(out)


class _ByteList:
    """``const uint8_t *const *`` plus ``size_t *`` lengths for a list of buffers."""

    def __init__(self, items: Sequence[bytes]) -> None:
        self._bufs = [_buf(item) for item in items]  # keeps the views alive
        self.ptrs = ffi.new("const uint8_t *[]", self._bufs)
        self.lens = ffi.new("size_t[]", [len(item) for item in items])
        self.n = len(items)


def _election_id(election_id: bytes) -> bytes:
    if len(election_id) != ELECTION_ID_BYTES:
        raise ValueError(f"election_id must be {ELECTION_ID_BYTES} bytes, got {len(election_id)}")
    return bytes(election_id)


def _voter_id(voter_id: int) -> int:
    if not _INT64_MIN <= voter_id <= _INT64_MAX:
        raise ValueError("voter_id must fit in a signed 64-bit integer")
    return voter_id


def _votes_out(votes: object, n: int) -> list[Vote]:
    return [int(votes[i]) for i in range(n)]


def servers_supported(k: int) -> bool:
    """Whether this build can make and check ballots for ``k`` servers (LaZer: 2 to 4)."""
    return 0 <= k < 2**32 and bool(lib.evmlr_servers_supported(k))


# ---------------------------------------------------------------------------
# Keys and parameters
# ---------------------------------------------------------------------------


def keygen() -> ServerKeys:
    """Generates a mixing server's key pair (each server runs this itself)."""
    pk = ffi.new("evmlr_bytes *")
    kp = ffi.new("evmlr_bytes *")
    with _LOCK:
        status = lib.evmlr_keygen(pk, kp)
    _check(status, "keygen")
    return ServerKeys(public_key=_take(pk), keypair=_take(kp))


def params(election_id: bytes, public_keys: Sequence[bytes], candidates: int) -> bytes:
    """Public parameters for an election, from the servers' public keys in mixing order.

    ``election_id`` (32 bytes, e.g. a hash of the election's description) is
    bound into every ballot: ballots of one election do not verify in another.
    A vote is one of ``candidates`` (1 to :data:`MAX_CANDIDATES`) or blank.
    Raises :class:`EvmlrError` with ``Status.UNSUPPORTED`` for a number of
    servers the voter's proof has no parameters for (see :func:`servers_supported`).
    """
    eid = _election_id(election_id)
    if not public_keys:
        raise ValueError("at least one public key is required")
    if not 1 <= candidates <= MAX_CANDIDATES:
        raise ValueError(f"an election has 1 to {MAX_CANDIDATES} candidates")
    pks = _ByteList(public_keys)
    out = ffi.new("evmlr_bytes *")
    with _LOCK:
        status = lib.evmlr_params(out, _buf(eid), pks.n, candidates, pks.ptrs, pks.lens)
    _check(status, "params")
    return _take(out)


def params_info(pp: bytes) -> ParamsInfo:
    """Reads the number of servers and of candidates, and the election id, out of public parameters."""
    k = ffi.new("uint32_t *")
    ncand = ffi.new("uint32_t *")
    eid = ffi.new("uint8_t[]", ELECTION_ID_BYTES)
    with _LOCK:
        status = lib.evmlr_params_info(_buf(pp), len(pp), k, ncand, eid)
    _check(status, "params_info")
    return ParamsInfo(k=k[0], candidates=ncand[0], election_id=bytes(ffi.buffer(eid, ELECTION_ID_BYTES)))


# ---------------------------------------------------------------------------
# Casting and the bulletin board
# ---------------------------------------------------------------------------


def cast(pp: bytes, voter_id: int, candidate: Vote) -> bytes:
    """Encrypts a vote for ``candidate`` (or :data:`BLANK`) for ``voter_id``, with its proof.

    Voters normally cast in the browser through the WebAssembly build; this is
    for tests, tooling and load generation. It takes seconds and about a
    gigabyte of memory at two servers (2.5 GB at three). Raises
    :class:`EvmlrError` with ``Status.ARG`` for a candidate the election does
    not have.
    """
    vid = _voter_id(voter_id)
    if not BLANK <= candidate < MAX_CANDIDATES:
        raise ValueError(f"a vote is a candidate number from 0, or BLANK ({BLANK})")
    out = ffi.new("evmlr_bytes *")
    with _LOCK:
        status = lib.evmlr_cast(out, _buf(pp), len(pp), vid, candidate)
    _check(status, "cast")
    return _take(out)


def check_ballot(pp: bytes, ballot: bytes) -> int:
    """What the ballot box runs before accepting a ballot. Returns its voter id.

    Raises :class:`EvmlrError` if the ballot does not decode for this election
    or its proof fails (``Status.INVALID``, e.g. a ballot copied under another
    voter id). The proof covers the whole ballot: one that passes decrypts, at
    every server, to a vote for one of the candidates or a blank one. The
    caller must still check that the returned voter id is the authenticated
    voter's.
    """
    vid = ffi.new("int64_t *")
    with _LOCK:
        status = lib.evmlr_check_ballot(_buf(pp), len(pp), _buf(ballot), len(ballot), vid)
    _check(status, "check_ballot")
    return vid[0]


def is_valid_ballot(pp: bytes, ballot: bytes) -> bool:
    """:func:`check_ballot` as a boolean."""
    try:
        check_ballot(pp, ballot)
    except EvmlrError:
        return False
    return True


# ---------------------------------------------------------------------------
# Mixing
# ---------------------------------------------------------------------------


def first_batch(pp: bytes, ballots: Sequence[bytes]) -> bytes:
    """Server 0's input: the last valid ballot of each voter, in board order.

    ``ballots`` must be every ballot on the board in cast order: the revote
    policy is applied here, not by the caller. Checks every ballot's proof
    again, at the cost of :func:`check_ballot` per ballot.
    """
    lst = _ByteList(ballots)
    out = ffi.new("evmlr_bytes *")
    with _LOCK:
        status = lib.evmlr_first_batch(out, _buf(pp), len(pp), lst.ptrs, lst.lens, lst.n)
    _check(status, "first_batch")
    return _take(out)


def mix(pp: bytes, keypair: bytes, batch: bytes, prev_record: bytes | None = None) -> MixOutput:
    """One server's step: decrypt its layer, shuffle, and prove both.

    ``prev_record`` is server j-1's mix record (``None`` for server 0); the
    library checks that ``batch`` is what that record says was output. That
    is the hand-over only: call :func:`verify_mixes` first to check the
    proofs of servers 0..j-1. A single ciphertext is mixed too (shuffled with
    a copy of itself), though nothing can hide whose it is.
    """
    out_batch = ffi.new("evmlr_bytes *")
    out_record = ffi.new("evmlr_bytes *")
    prev = _buf(prev_record) if prev_record is not None else ffi.NULL
    prev_len = len(prev_record) if prev_record is not None else 0
    with _LOCK:
        status = lib.evmlr_mix(
            out_batch,
            out_record,
            _buf(pp),
            len(pp),
            _buf(keypair),
            len(keypair),
            _buf(batch),
            len(batch),
            prev,
            prev_len,
        )
    _check(status, "mix")
    return MixOutput(batch=_take(out_batch), record=_take(out_record))


def verify_mixes(pp: bytes, ballots: Sequence[bytes], records: Sequence[bytes]) -> int:
    """Checks the first ``len(records)`` mix records (server 0's first) against the board.

    Everything :func:`verify` checks of those servers, without the rest of the
    chain: server j runs it on records 0..j-1 before mixing, and the ballot
    box after every step. ``ballots`` is every ballot on the board, in board
    order. Returns how many ciphertexts the last record says were output (with
    no records: the ballots that count). Raises :class:`EvmlrError`
    (``Status.INVALID`` if a record does not verify, ``Status.ARG`` if there
    are more records than servers).
    """
    lst, mixes = _ByteList(ballots), _ByteList(records)
    n_out = ffi.new("uint32_t *")
    with _LOCK:
        status = lib.evmlr_verify_mixes(
            n_out, _buf(pp), len(pp), lst.ptrs, lst.lens, lst.n, mixes.ptrs, mixes.lens, mixes.n
        )
    _check(status, "verify_mixes")
    return n_out[0]


def verify_mixes_from(pp: bytes, first: bytes, records: Sequence[bytes]) -> bytes:
    """:func:`verify_mixes` from the first batch, without checking the ballots again.

    Only for a caller that made ``first`` itself, from the board, with
    :func:`first_batch`; anyone else uses :func:`verify_mixes` or
    :func:`verify`. Returns the batch the last record says was output (with
    no records: ``first``). After the last server, :func:`results` reads the
    votes from it.
    """
    mixes = _ByteList(records)
    out = ffi.new("evmlr_bytes *")
    with _LOCK:
        status = lib.evmlr_verify_mixes_from(
            out, _buf(pp), len(pp), _buf(first), len(first), mixes.ptrs, mixes.lens, mixes.n
        )
    _check(status, "verify_mixes_from")
    return _take(out)


def mix_info(pp: bytes, record: bytes) -> MixInfo:
    """What a mix record says: which server made it, and how many ciphertexts it mixed."""
    server, n = ffi.new("uint32_t *"), ffi.new("uint32_t *")
    with _LOCK:
        status = lib.evmlr_mix_info(_buf(pp), len(pp), _buf(record), len(record), server, n)
    _check(status, "mix_info")
    return MixInfo(server=server[0], n=n[0])


# ---------------------------------------------------------------------------
# The count
# ---------------------------------------------------------------------------


def transcript(pp: bytes, records: Sequence[bytes]) -> bytes:
    """Assembles the k mix records (in server order) into one counting transcript."""
    lst = _ByteList(records)
    out = ffi.new("evmlr_bytes *")
    with _LOCK:
        status = lib.evmlr_transcript(out, _buf(pp), len(pp), lst.ptrs, lst.lens, lst.n)
    _check(status, "transcript")
    return _take(out)


def verify(pp: bytes, ballots: Sequence[bytes], transcript_bytes: bytes) -> list[Vote]:
    """Checks a count from public data and returns the votes.

    ``ballots`` is every ballot on the board, in board order. The votes are
    candidate numbers or :data:`BLANK`. Raises :class:`EvmlrError` with
    ``Status.INVALID`` if the count does not verify.
    """
    lst = _ByteList(ballots)
    # The revote policy never yields more votes than ballots, so one call suffices.
    cap = max(lst.n, 1)
    votes = ffi.new("int32_t[]", cap)
    n_votes = ffi.new("size_t *")
    with _LOCK:
        status = lib.evmlr_verify(
            votes, cap, n_votes, _buf(pp), len(pp), lst.ptrs, lst.lens, lst.n,
            _buf(transcript_bytes), len(transcript_bytes),
        )  # fmt: skip
    _check(status, "verify")
    return _votes_out(votes, n_votes[0])


def results(pp: bytes, final_batch: bytes) -> list[Vote]:
    """The votes in the last server's output batch."""
    n_votes = ffi.new("size_t *")
    pp_buf, batch_buf = _buf(pp), _buf(final_batch)
    with _LOCK:
        # First call with no room, only to learn the count (decoding is cheap).
        status = lib.evmlr_results(ffi.NULL, 0, n_votes, pp_buf, len(pp), batch_buf, len(final_batch))
        if status == lib.EVMLR_ERR_SPACE:
            cap = n_votes[0]
            votes = ffi.new("int32_t[]", cap)
            status = lib.evmlr_results(votes, cap, n_votes, pp_buf, len(pp), batch_buf, len(final_batch))
        else:
            votes = ffi.NULL
    _check(status, "results")
    return _votes_out(votes, n_votes[0]) if n_votes[0] else []
