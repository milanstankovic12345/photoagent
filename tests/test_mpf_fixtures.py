"""Structural checks and a temporary regression test for three-image JPEG/MPF."""

from io import BytesIO
from pathlib import Path
import struct

from PIL import Image
import pytest

from app.core.models import SafetyError
from app.scanning.decoder import decode
from tests.mpf_fixtures import Variant, make_mpf


def test_pillow_reads_three_frames_from_jpg(tmp_path: Path) -> None:
    path = tmp_path / "previews.jpg"
    path.write_bytes(make_mpf())
    with Image.open(path) as image:
        assert image.format == "MPO"
        assert image.n_frames == 3
        for index, size in enumerate(((128, 96), (32, 24), (64, 48))):
            image.seek(index)
            image.load()
            assert image.size == size


def test_decoder_currently_rejects_primary_with_previews(tmp_path: Path) -> None:
    # TASK-004 will replace this expectation when decoding the primary is supported.
    path = tmp_path / "previews.jpg"
    path.write_bytes(make_mpf())
    with pytest.raises(SafetyError, match="multiframe_review_required"):
        decode(path)


def _index(data: bytes) -> tuple[int, int, list[tuple[int, int, int]]]:
    """Read the raw MP index independently of Pillow's frame detection."""
    marker = data.index(b"MPF\0") - 4
    assert data[marker:marker + 2] == b"\xff\xe2"
    end = marker + 2 + int.from_bytes(data[marker + 2:marker + 4], "big")
    base = marker + 8
    tiff = data[base:end]
    assert tiff[:4] == b"II*\0"
    directory = int.from_bytes(tiff[4:8], "little")
    tags = int.from_bytes(tiff[directory:directory + 2], "little")
    start = directory + 2
    fields = {
        tag: (kind, length, value)
        for tag, kind, length, value in struct.iter_unpack("<HHII", tiff[start:start + 12 * tags])
    }
    kind, length, count = fields[0xB001]
    assert (kind, length) == (4, 1)
    kind, size, offset = fields[0xB002]
    assert kind == 7 and offset + size == len(tiff)
    return base, count, list(struct.iter_unpack("<III4x", tiff[offset:]))


@pytest.mark.parametrize("variant, types", [
    ("previews", [0x030000, 0x010001, 0x010002]),
    ("independent", [0x030000, 0x020003, 0x020003]),
])
def test_index_covers_complete_jpegs(variant: Variant, types: list[int]) -> None:
    data = make_mpf(variant)
    assert data == make_mpf(variant)
    base, count, entries = _index(data)
    assert count == len(entries) == 3
    assert [attribute & 0xFFFFFF for attribute, _, _ in entries] == types
    assert entries[0][2] == 0
    position = 0
    for index, (_, size, offset) in enumerate(entries):
        if index:
            assert base + offset == position
        segment = data[position:position + size]
        assert segment.startswith(b"\xff\xd8") and segment.endswith(b"\xff\xd9")
        with Image.open(BytesIO(segment)) as frame:
            frame.load()
            if variant == "independent":
                assert frame.size == (128, 96)
                dominant_channel = (2, 0, 1)[index]  # navy, red, green
                pixel = frame.getpixel((0, 0))
                assert pixel[dominant_channel] == max(pixel) > 100
        position += size
    assert position == len(data)


def test_malformed_records_and_marker() -> None:
    _, count, entries = _index(make_mpf("bad_count"))
    assert count == 4 and len(entries) == 3

    data = make_mpf("bad_offset")
    base, _, entries = _index(data)
    assert base + entries[-1][2] == len(data)

    data = make_mpf("bad_size")
    base, _, entries = _index(data)
    _, size, offset = entries[-1]
    assert data[base + offset + size:] == b"\xff\xd9"

    data = make_mpf("bad_soi")
    base, _, entries = _index(data)
    start = base + entries[-1][2]
    assert data[start:start + 2] == b"\0\0"
