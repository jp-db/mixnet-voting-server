import pytest

from voting_common.blobs import PackError, pack, unpack


def test_round_trip():
    items = [b"", b"a", bytes(range(256)) * 3]
    assert unpack(pack(items)) == items
    assert unpack(pack([])) == []


@pytest.mark.parametrize("data", [b"\x00\x00", b"\x00\x00\x00\x05abc"])
def test_truncated(data):
    with pytest.raises(PackError):
        unpack(data)
