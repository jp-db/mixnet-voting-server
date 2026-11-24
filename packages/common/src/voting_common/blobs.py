"""A list of byte strings as one byte string: how the ballot box sends a mix
node the board's ballots and the earlier mix records, each in one request part.

Each item is its length (4 bytes, big endian) followed by its bytes.
"""

from __future__ import annotations

import struct
from collections.abc import Sequence

_LEN = struct.Struct(">I")


class PackError(ValueError):
    pass


def pack(items: Sequence[bytes]) -> bytes:
    out = bytearray()
    for item in items:
        if len(item) >= 2**32:
            raise PackError("an item is too large")
        out += _LEN.pack(len(item))
        out += item
    return bytes(out)


def unpack(data: bytes) -> list[bytes]:
    items, at = [], 0
    while at < len(data):
        if at + _LEN.size > len(data):
            raise PackError("truncated length")
        (n,) = _LEN.unpack_from(data, at)
        at += _LEN.size
        if at + n > len(data):
            raise PackError("truncated item")
        items.append(data[at : at + n])
        at += n
    return items
