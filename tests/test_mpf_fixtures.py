"""Structural and decoder checks for three-image JPEG/MPF."""

from io import BytesIO
from pathlib import Path
import struct

from PIL import Image, JpegImagePlugin
import pytest

from app.core.models import SafetyError
from app.scanning.decoder import _check_frames, _decode, decode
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


def test_large_plain_jpeg_keeps_fingerprints(tmp_path: Path) -> None:
    import numpy as np
    from app.scanning.fingerprints import perceptual

    path = tmp_path / "ordinary.jpg"
    rng = np.random.default_rng(4)
    with Image.fromarray(rng.integers(0, 256, (3840, 5120, 3), dtype=np.uint8)) as pixels:
        pixels.save(path, quality=100, subsampling=0)
    assert path.stat().st_size > 64 * 1024 * 1024
    with Image.open(path) as control:
        # Match PhotoAgent's full-resolution load before thumbnailing.
        control.load()
        control.thumbnail((880, 880), Image.Resampling.LANCZOS)
        phash, dhash = perceptual(control)
    assert decode(path, preview=False) == {
        "image_format": "JPEG", "width": 5120, "height": 3840, "phash": phash, "dhash": dhash,
    }


def test_plain_jpeg_at_inspection_boundary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "plain.jpg"
    with Image.new("RGB", (64, 48), "navy") as image:
        image.save(path)
    data = path.read_bytes()
    header = data.index(b"\xff\xda") + 2
    scan_start = header + int.from_bytes(data[header:header + 2], "big")
    scan_size = len(data) - scan_start
    expected = _decode(str(path))
    for budget in (scan_size + 1, scan_size, scan_size - 1, 2):
        monkeypatch.setattr("app.scanning.mpf._MAX_SCAN_BYTES", budget)
        assert _decode(str(path)) == expected
    path.write_bytes(data + data)
    with pytest.raises(SafetyError, match="multiframe_review_required"):
        _decode(str(path))


def test_mpf_budget_exhaustion_requires_review(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "fallback.jpg"
    path.write_bytes(_primary_metadata(make_mpf(), b' hdrgm:Version="1.0"'))
    monkeypatch.setattr("app.scanning.mpf._MAX_SCAN_BYTES", 800)
    with pytest.raises(SafetyError, match="mpf_inspection_limit"):
        _decode(str(path), preview=False)


def test_progressive_restarts_checked_on_pixel_reads(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "progressive.jpg"
    with Image.new("RGB", (128, 96), "navy") as image:
        image.save(path, progressive=True, restart_marker_blocks=2)
    data = path.read_bytes()
    expected = _decode(str(path), preview=False)
    monkeypatch.setattr("app.scanning.mpf._MAX_SCAN_BYTES", 2)
    assert _decode(str(path), preview=False) == expected
    assert b"\xff\xd0" in data
    path.write_bytes(data.replace(b"\xff\xd0", b"\xff\xd1", 1))
    with pytest.raises(SafetyError, match="multiframe_review_required"):
        _decode(str(path), preview=False)


def _primary_metadata(data: bytes, payload: bytes) -> bytes:
    """Insert APP1 before the MP index, keeping TIFF-relative offsets intact."""
    base, _, entries = _index(data)
    metadata = b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload
    updated = bytearray(data)
    order = "<" if data[base:base + 2] == b"II" else ">"
    table = struct.unpack_from(order + "I", data, base + 42)[0]
    struct.pack_into(order + "I", updated, base + table + 4, entries[0][1] + len(metadata))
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


@pytest.mark.parametrize("big_endian", [False, True])
@pytest.mark.parametrize("fallback", [False, True])
@pytest.mark.parametrize("part,preview", [(0, True), (0, False), (1, False), (2, True)])
def test_incomplete_mpf_scan_requires_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, big_endian: bool, fallback: bool, part: int,
    preview: bool,
) -> None:
    data = bytearray(make_mpf(big_endian=big_endian))
    if fallback:
        data = bytearray(_primary_metadata(data, b' hdrgm:Version="1.0"'))
    base, _, entries = _index(data)
    _, size, offset = entries[part]
    start = 0 if part == 0 else base + offset
    end = start + size
    scan_header = data.index(b"\xff\xda", start, end) + 2
    scan_start = scan_header + int.from_bytes(data[scan_header:scan_header + 2], "big")
    missing = (end - 2 - scan_start) // 2
    assert missing > 0 and data[end - 2:end] == b"\xff\xd9"
    path = tmp_path / "previews.jpg"
    # Integrity checking must still work when the desktop suppresses Qt warnings.
    monkeypatch.setenv("QT_LOGGING_RULES", "*.warning=false")
    path.write_bytes(data)
    assert decode(path, preview=preview)["image_format"] == ("JPEG" if fallback else "MPO")

    # Preserve EOI and a consistent MP index. Only the coded pixels are incomplete.
    del data[end - 2 - missing:end - 2]
    order = ">" if big_endian else "<"
    table = base + struct.unpack_from(order + "I", data, base + 42)[0]
    struct.pack_into(order + "I", data, table + 16 * part + 4, size - missing)
    for index in range(part + 1, len(entries)):
        struct.pack_into(order + "I", data, table + 16 * index + 8, entries[index][2] - missing)
    with Image.open(BytesIO(data[start:end - missing])) as partial:
        partial.load()
    path.write_bytes(data)
    with pytest.raises(SafetyError, match="multiframe_review_required"):
        decode(path, preview=preview)


def _index(data: bytes) -> tuple[int, int, list[tuple[int, int, int]]]:
    """Read the raw MP index independently of Pillow's frame detection."""
    marker = data.index(b"MPF\0") - 4
    assert data[marker:marker + 2] == b"\xff\xe2"
    end = marker + 2 + int.from_bytes(data[marker + 2:marker + 4], "big")
    base = marker + 8
    tiff = data[base:end]
    assert tiff[:4] in (b"II*\0", b"MM\0*")
    order = "<" if tiff[:2] == b"II" else ">"
    directory, = struct.unpack_from(order + "I", tiff, 4)
    tags, = struct.unpack_from(order + "H", tiff, directory)
    start = directory + 2
    fields = {
        tag: (kind, length, value)
        for tag, kind, length, value in struct.iter_unpack(order + "HHII", tiff[start:start + 12 * tags])
    }
    kind, length, count = fields[0xB001]
    assert (kind, length) == (4, 1)
    kind, size, offset = fields[0xB002]
    assert kind == 7 and offset + size == len(tiff)
    return base, count, list(struct.iter_unpack(order + "III4x", tiff[offset:]))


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
