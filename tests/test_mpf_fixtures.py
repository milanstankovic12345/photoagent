"""Structural and decoder checks for three-image JPEG/MPF."""

from io import BytesIO
from pathlib import Path
import struct

from PIL import Image, JpegImagePlugin
import pytest

from app.core.models import SafetyError
from app.scanning.decoder import _check_frames, decode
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


def _primary_metadata(data: bytes, payload: bytes) -> bytes:
    """Insert APP1 before the MP index, keeping TIFF-relative offsets intact."""
    base, _, entries = _index(data)
    metadata = b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload
    updated = bytearray(data)
    table = struct.unpack_from("<I", data, base + 42)[0]
    struct.pack_into("<I", updated, base + table + 4, entries[0][1] + len(metadata))
    return bytes(updated[:2] + metadata + updated[2:])


@pytest.mark.parametrize("fallback", [False, True])
def test_decoder_uses_oriented_primary(tmp_path: Path, fallback: bool) -> None:
    exif = Image.Exif()
    exif[274] = 6
    data = _primary_metadata(make_mpf(), exif.tobytes())
    if fallback:
        # Pillow exposes gain-map containers as JPEG without seekable frames.
        data = _primary_metadata(data, b' hdrgm:Version="1.0"')
    path = tmp_path / "with-previews.jpg"
    path.write_bytes(data)
    base, _, entries = _index(data)
    app2 = base - 8
    after = app2 + 2 + int.from_bytes(data[app2 + 2:app2 + 4], "big")
    primary = tmp_path / "primary.jpg"
    primary.write_bytes(data[:app2] + data[after:entries[0][1]])
    control = decode(primary)
    assert (control["width"], control["height"]) == (96, 128)
    assert decode(path) == {**control, "image_format": "JPEG" if fallback else "MPO"}


@pytest.mark.parametrize("variant", ["independent", "bad_count", "bad_offset", "bad_size", "bad_soi"])
@pytest.mark.parametrize("fallback", [False, True])
def test_decoder_rejects_unapproved_mpf(tmp_path: Path, variant: Variant, fallback: bool) -> None:
    path = tmp_path / "multi.jpg"
    data = make_mpf(variant)
    if fallback:
        data = _primary_metadata(data, b' hdrgm:Version="1.0"')
    path.write_bytes(data)
    with pytest.raises(SafetyError):
        decode(path)


@pytest.mark.parametrize("height,width", [(97, 16), (16, 129)])
def test_decoder_checks_both_preview_dimensions(tmp_path: Path, height: int, width: int) -> None:
    data = bytearray(make_mpf())
    base, _, entries = _index(data)
    frame = data.index(b"\xff\xc0", base + entries[-1][2])
    struct.pack_into(">HH", data, frame + 5, height, width)
    path = tmp_path / "previews.jpg"
    path.write_bytes(data)
    with pytest.raises(SafetyError, match="multiframe_review_required"):
        decode(path)


def test_auxiliary_load_failure_propagates(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "fallback.jpg"
    path.write_bytes(_primary_metadata(make_mpf(), b' hdrgm:Version="1.0"'))
    sizes = []
    load = JpegImagePlugin.JpegImageFile.load

    def load_auxiliary(image):
        sizes.append(image.size)
        if image.size == (64, 48):
            raise OSError("cannot decode last preview")
        return load(image)

    monkeypatch.setattr(JpegImagePlugin.JpegImageFile, "load", load_auxiliary)
    with path.open("rb") as source, Image.open(source) as primary:
        with pytest.raises(OSError, match="cannot decode last preview"):
            _check_frames(primary, source)
    assert sizes == [(32, 24), (64, 48)]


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
