"""MPF classification against synthetic JPEG containers."""

from io import BytesIO, FileIO
from pathlib import Path
import re
import struct

from PIL import Image
import pytest

from app.scanning.mpf import JpegDecodeStream, MpfKind, classify_mpf
from tests.mpf_fixtures import Variant, make_mpf


@pytest.mark.parametrize("big_endian", [False, True])
def test_primary_and_two_previews(big_endian: bool) -> None:
    data = make_mpf(big_endian=big_endian)
    stream = BytesIO(data)
    stream.seek(7)
    result = classify_mpf(stream)
    assert stream.tell() == 7
    assert result.kind is MpfKind.PRIMARY_WITH_PREVIEWS
    assert [part.index for part in result.segments] == [0, 1, 2]
    assert [part.mp_type for part in result.segments] == [0x030000, 0x010001, 0x010002]
    ends = [pos + 2 for pos in range(len(data)) if data[pos:pos + 2] == b"\xff\xd9"]
    assert [(part.start, part.end) for part in result.segments] == list(zip([0, *ends[:-1]], ends))


def test_plain_jpeg_and_unrelated_app_data() -> None:
    stream = BytesIO()
    with Image.new("RGB", (12, 10)) as image:
        image.save(stream, "JPEG")
    data = stream.getvalue()
    for extra in (b"", b"\xff\xe2\x00\x0aICC_MPF\0", b"\xff\xe1\x00\x06MPF\0"):
        assert classify_mpf(BytesIO(data[:2] + extra + data[2:])).kind is MpfKind.NO_MPF


def test_independent_images_require_review() -> None:
    result = classify_mpf(BytesIO(make_mpf("independent")))
    assert result.kind is MpfKind.MULTI_IMAGE
    assert len(result.segments) == 3


def _assert_invalid(data: bytes | bytearray) -> None:
    result = classify_mpf(BytesIO(data))
    assert result.kind is MpfKind.INVALID
    assert not result.segments


@pytest.mark.parametrize("variant", ["bad_count", "bad_offset", "bad_size", "bad_soi"])
@pytest.mark.parametrize("big_endian", [False, True])
def test_invalid_fixture(variant: Variant, big_endian: bool) -> None:
    _assert_invalid(make_mpf(variant, big_endian=big_endian))


# Offsets relative to the synthetic TIFF header. The directory has three tags.
TABLE = 50
SECOND = TABLE + 16
THIRD = SECOND + 16


@pytest.mark.parametrize("offset, field, value", [
    (0, "H", 0),                         # byte order
    (2, "H", 43),                        # magic
    (4, "I", 0xFFFFFFFF),                # directory out of bounds
    (8, "H", 0xFFFF),                    # tag count
    (18, "4s", b"9999"),                 # unsupported version
    (22, "H", 0xB002),                   # duplicate entry tag
    (24, "H", 3),                        # count is not LONG
    (26, "I", 2),                        # count is not scalar
    (30, "I", 0),                        # no images
    (30, "I", 0xFFFFFFFF),               # excessive count
    (36, "H", 4),                        # wrong table type
    (38, "I", 47),                       # short table
    (38, "I", 49),                       # extra table byte
    (42, "I", 46),                       # overlaps next IFD pointer
    (42, "I", 52),                       # table crosses APP2 boundary
    (46, "I", 8),                        # circular IFD
    (TABLE, "I", 0x20010001),            # missing primary
    (TABLE + 4, "I", 0),                 # empty primary
    (TABLE + 8, "I", 1),                 # primary must start at zero
    (SECOND, "I", 0x030000),             # duplicate primary
    (SECOND, "I", 0x20010001),           # conflicting representative
    (SECOND, "I", 0x01010001),           # non-JPEG format
    (SECOND, "I", 0x08010001),           # reserved attribute
    (SECOND + 12, "H", 4),               # contradictory dependency
    (SECOND + 8, "I", 0),                # overlaps primary
    (THIRD, "I", 0xABCDEF),              # unknown image type
    (THIRD + 4, "I", 0xFFFFFFFF),        # size beyond EOF
    (THIRD + 8, "I", 1),                 # overlaps earlier images
])
def test_invalid_index_field(offset: int, field: str, value: int | bytes) -> None:
    data = bytearray(make_mpf())
    base = data.index(b"MPF\0") + 4
    struct.pack_into("<" + field, data, base + offset, value)
    _assert_invalid(data)


def test_ambiguous_index_with_consistent_offsets() -> None:
    data = bytearray(make_mpf())
    base = data.index(b"MPF\0") + 4
    end = base + TABLE + 48
    size = end - (base - 8)
    for field in (TABLE + 4, SECOND + 8, THIRD + 8):
        original, = struct.unpack_from("<I", data, base + field)
        struct.pack_into("<I", data, base + field, original + size)
    data[end:end] = data[base - 8:end]
    _assert_invalid(data)


def test_truncated_and_unindexed_bytes() -> None:
    data = make_mpf()
    for length in (0, 1, 2, 5, 24, 28, 90, len(data) - 1):
        _assert_invalid(data[:length])
    _assert_invalid(data + b"extra")
    _assert_invalid(data[:-2] + b"xx")
    _assert_invalid(data.replace(b"\xff\xd8\xff\xe0", b"\xff\xd8\xff\xd9"))


def test_one_preview_is_sufficient() -> None:
    data = bytearray(make_mpf())
    base = data.index(b"MPF\0") + 4
    third_offset, = struct.unpack_from("<I", data, base + THIRD + 8)
    del data[base + third_offset:]
    del data[base + THIRD:base + THIRD + 16]
    struct.pack_into(">H", data, base - 6, THIRD + 6)
    struct.pack_into("<I", data, base + 30, 2)
    struct.pack_into("<I", data, base + 38, 32)
    for field in (TABLE + 4, SECOND + 8):
        original, = struct.unpack_from("<I", data, base + field)
        struct.pack_into("<I", data, base + field, original - 16)
    result = classify_mpf(BytesIO(data))
    assert result.kind is MpfKind.PRIMARY_WITH_PREVIEWS
    assert len(result.segments) == 2
    assert result.segments[1].end == len(data)


@pytest.mark.parametrize("marker, offset, replacement", [
    (b"\xff\xe2", 2, b"\0\x01"),         # length excludes its own field
    (b"\xff\xe2", 7, b"X"),             # malformed MPF identifier
    (b"\xff\xc0", 4, b"\0"),            # impossible sample precision
    (b"\xff\xc0", 5, b"\0\0"),         # zero height
    (b"\xff\xda", 4, b"\0"),            # empty scan
])
def test_broken_jpeg_header(marker: bytes, offset: int, replacement: bytes) -> None:
    data = bytearray(make_mpf())
    pos = data.rindex(marker) + offset
    data[pos:pos + len(replacement)] = replacement
    _assert_invalid(data)


@pytest.mark.parametrize("big_endian", [False, True])
@pytest.mark.parametrize("marker, offset, value", [
    (b"\xff\xc0", 11, 0),     # missing sampling factors
    (b"\xff\xc0", 11, 0x51),  # horizontal factor above four
    (b"\xff\xc0", 12, 3),     # valid slot but no table defined
    (b"\xff\xc0", 12, 4),     # unknown quantization table
    (b"\xff\xc0", 13, 1),     # duplicate frame component
    (b"\xff\xc0", 14, 0x31),  # unsupported fractional upsampling (3:2)
    (b"\xff\xda", 5, 9),      # unknown scan component
    (b"\xff\xda", 7, 1),      # duplicate scan component
    (b"\xff\xda", 6, 0x40),   # impossible Huffman table
    (b"\xff\xda", 11, 1),     # sequential scan must start at DC
])
def test_contradictory_components(big_endian: bool, marker: bytes, offset: int, value: int) -> None:
    data = bytearray(make_mpf(big_endian=big_endian))
    data[data.rindex(marker) + offset] = value
    _assert_invalid(data)


@pytest.mark.parametrize("big_endian", [False, True])
def test_scan_selectors_must_preserve_frame_order(big_endian: bool) -> None:
    data = bytearray(make_mpf(big_endian=big_endian))
    sos = data.rindex(b"\xff\xda")
    data[sos + 7], data[sos + 9] = data[sos + 9], data[sos + 7]
    _assert_invalid(data)


@pytest.mark.parametrize("big_endian", [False, True])
@pytest.mark.parametrize("offset, value", [
    (4, 0x14),  # AC table slot 4
    (4, 0x21),  # unknown table class
    (4, 0x10),  # AC slot 1 referenced by scan but never defined
    (5, 2),     # oversubscribed code tree
    (20, 255),  # symbol count extends beyond this segment
])
def test_invalid_huffman_table(big_endian: bool, offset: int, value: int) -> None:
    data = bytearray(make_mpf(big_endian=big_endian))
    data[data.rindex(b"\xff\xc4") + offset] = value
    _assert_invalid(data)


@pytest.mark.parametrize("big_endian", [False, True])
def test_invalid_dc_category(big_endian: bool) -> None:
    data = bytearray(make_mpf(big_endian=big_endian))
    dht = data.index(b"\xff\xc4", data.rindex(b"\xff\xd8"))
    assert data[dht + 4] == 0
    data[dht + 21] = 16
    _assert_invalid(data)


def _replace_last_preview(preview: bytes, *, big_endian: bool = False) -> bytes:
    data = bytearray(make_mpf(big_endian=big_endian))
    base = data.index(b"MPF\0") + 4
    order = ">I" if big_endian else "<I"
    offset, = struct.unpack_from(order, data, base + THIRD + 8)
    struct.pack_into(order, data, base + THIRD + 4, len(preview))
    return bytes(data[:base + offset]) + preview


@pytest.mark.parametrize("big_endian", [False, True])
@pytest.mark.parametrize("primary", [True, False])
def test_zero_quantizer_is_invalid(big_endian: bool, primary: bool) -> None:
    data = bytearray(make_mpf(big_endian=big_endian))
    pos = data.index(b"\xff\xdb") + 5 if primary else data.rindex(b"\xff\xdb") + 68
    assert data[pos] > 0
    data[pos] = 0
    _assert_invalid(data)


@pytest.mark.parametrize("big_endian", [False, True])
def test_quantizer_precision_and_complete_values(big_endian: bool) -> None:
    data = make_mpf(big_endian=big_endian)
    preview = bytearray(data[data.rindex(b"\xff\xd8"):])
    start = preview.index(b"\xff\xdb")
    values = struct.pack(">64H", *preview[start + 5:start + 69])
    preview[start + 2:start + 69] = b"\x00\x83\x10" + values
    _assert_invalid(_replace_last_preview(bytes(preview), big_endian=big_endian))

    # A 12-bit extended frame can reference a 16-bit table. This is a header
    # control only, not a claim that the synthetic scan encodes 12-bit pixels.
    sof = preview.index(b"\xff\xc0")
    preview[sof + 1] = 0xC1
    preview[sof + 4] = 12
    control = _replace_last_preview(bytes(preview), big_endian=big_endian)
    assert classify_mpf(BytesIO(control)).kind is MpfKind.PRIMARY_WITH_PREVIEWS
    truncated = preview[:start + 132] + preview[start + 133:]
    struct.pack_into(">H", truncated, start + 2, 130)
    _assert_invalid(_replace_last_preview(bytes(truncated), big_endian=big_endian))
    preview[start + 131:start + 133] = b"\x00\x00"
    _assert_invalid(_replace_last_preview(bytes(preview), big_endian=big_endian))


def test_progressive_component_cannot_change_quantization_between_scans() -> None:
    output = BytesIO()
    with Image.new("L", (17, 15), 85) as image:
        image.save(output, "JPEG", progressive=True)
    preview = output.getvalue()
    start = preview.index(b"\xff\xdb")
    table = bytearray(preview[start:start + 69])
    last = preview.rindex(b"\xff\xda")
    assert classify_mpf(BytesIO(_replace_last_preview(preview))).kind is MpfKind.PRIMARY_WITH_PREVIEWS
    table[5] += 1
    _assert_invalid(_replace_last_preview(preview[:last] + table + preview[last:]))


def test_multiple_huffman_definitions_in_one_segment() -> None:
    data = make_mpf()
    preview = data[data.rindex(b"\xff\xd8"):]
    first = preview.index(b"\xff\xc4")
    sos = preview.index(b"\xff\xda")
    tables = bytearray()
    pos = first
    while pos < sos:
        assert preview[pos:pos + 2] == b"\xff\xc4"
        end = pos + 2 + int.from_bytes(preview[pos + 2:pos + 4], "big")
        last = len(tables)
        tables.extend(preview[pos + 4:end])
        pos = end
    header = preview[:first + 2] + struct.pack(">H", len(tables) + 2)
    result = classify_mpf(BytesIO(_replace_last_preview(header + tables + preview[sos:])))
    assert result.kind is MpfKind.PRIMARY_WITH_PREVIEWS
    tables[last] = 0x14
    _assert_invalid(_replace_last_preview(header + tables + preview[sos:]))


@pytest.mark.parametrize("big_endian", [False, True])
def test_declared_preview_cannot_hide_another_jpeg(big_endian: bool) -> None:
    data = make_mpf(big_endian=big_endian)
    preview = data[data.rindex(b"\xff\xd8"):]
    extra = BytesIO()
    with Image.new("RGB", (100, 80), "red") as image:
        image.save(extra, "JPEG")
    _assert_invalid(_replace_last_preview(preview + extra.getvalue(), big_endian=big_endian))


@pytest.mark.parametrize("big_endian", [False, True])
def test_primary_missing_required_restart_markers(big_endian: bool) -> None:
    data = bytearray(make_mpf(big_endian=big_endian))
    base = data.index(b"MPF\0") + 4
    order = ">I" if big_endian else "<I"
    sos = data.index(b"\xff\xda")
    dri = b"\xff\xdd\x00\x04\x00\x00"
    data[sos:sos] = dri
    for field in (TABLE + 4, SECOND + 8, THIRD + 8):
        value, = struct.unpack_from(order, data, base + field)
        struct.pack_into(order, data, base + field, value + len(dri))

    # The primary has 48 interleaved units. No restart is needed at the end.
    for interval in (0, 48):
        data[sos + 5] = interval
        assert classify_mpf(BytesIO(data)).kind is MpfKind.PRIMARY_WITH_PREVIEWS
    for interval in (1, 47):
        data[sos + 5] = interval
        _assert_invalid(data)


@pytest.mark.parametrize("big_endian", [False, True])
@pytest.mark.parametrize("interval", [0, 1, 3, 65535])
def test_preview_restart_count_must_match_interval(big_endian: bool, interval: int) -> None:
    output = BytesIO()
    with Image.new("RGB", (64, 48), "navy") as image:
        image.save(output, "JPEG", subsampling=2, restart_marker_blocks=2)
    preview = bytearray(output.getvalue())
    assert len(re.findall(rb"\xff[\xd0-\xd7]", preview)) == 5
    control = _replace_last_preview(bytes(preview), big_endian=big_endian)
    assert classify_mpf(BytesIO(control)).kind is MpfKind.PRIMARY_WITH_PREVIEWS
    struct.pack_into(">H", preview, preview.index(b"\xff\xdd") + 4, interval)
    _assert_invalid(_replace_last_preview(bytes(preview), big_endian=big_endian))


@pytest.mark.parametrize("subsampling", [0, 1, 2])
def test_progressive_restart_count_uses_geometry_of_each_scan(subsampling: int) -> None:
    output = BytesIO()
    with Image.new("RGB", (51, 37), "navy") as image:
        image.save(output, "JPEG", progressive=True, subsampling=subsampling, restart_marker_blocks=3)
    preview = output.getvalue()
    assert classify_mpf(BytesIO(_replace_last_preview(preview))).kind is MpfKind.PRIMARY_WITH_PREVIEWS
    # Override the interval only for the last, single-component scan.
    last = preview.rindex(b"\xff\xda")
    assert preview[last + 4] == 1 and b"\xff\xd0" in preview[last:]
    changed = preview[:last] + b"\xff\xdd\x00\x04\xff\xff" + preview[last:]
    _assert_invalid(_replace_last_preview(changed))


def test_progressive_preview_checks_later_scans_and_restart_markers() -> None:
    output = BytesIO()
    with Image.new("RGB", (64, 48), "navy") as image:
        image.save(output, "JPEG", progressive=True, restart_marker_blocks=2)
    preview = bytearray(output.getvalue())
    assert preview.count(b"\xff\xda") > 1 and b"\xff\xd0" in preview
    result = classify_mpf(BytesIO(_replace_last_preview(bytes(preview))))
    assert result.kind is MpfKind.PRIMARY_WITH_PREVIEWS
    bad_restart = preview.replace(b"\xff\xd0", b"\xff\xd1", 1)
    _assert_invalid(_replace_last_preview(bytes(bad_restart)))
    preview[preview.rindex(b"\xff\xda") + 5] = 9
    _assert_invalid(_replace_last_preview(bytes(preview)))


def test_progressive_refinement_requires_an_initial_scan() -> None:
    output = BytesIO()
    with Image.new("RGB", (64, 48), "gold") as image:
        image.save(output, "JPEG", progressive=True)
    preview = bytearray(output.getvalue())
    first = preview.index(b"\xff\xda")
    preview[first + 13] = 0x21  # Refine bit 2 to bit 1 without an initial DC scan.
    _assert_invalid(_replace_last_preview(bytes(preview)))


def test_scan_chunk_boundary_and_byte_stuffing() -> None:
    data = make_mpf()
    preview = data[data.rindex(b"\xff\xd8"):]
    start = preview.index(b"\xff\xda") + 14
    padded = preview[:start] + b"x" * (32768 - 1)
    stuffed = padded + b"\xff\x00\xd9" + preview[start:]
    assert classify_mpf(BytesIO(_replace_last_preview(stuffed))).kind is MpfKind.PRIMARY_WITH_PREVIEWS
    _assert_invalid(_replace_last_preview(padded + b"\xff\xd9" + preview))
    _assert_invalid(_replace_last_preview(preview[:start] + b"\xff\xd9"))


class _MeasuredStream(BytesIO):
    bytes_read = 0
    scan_bytes = 0

    def __init__(self, data: bytes | bytearray) -> None:
        super().__init__(data)
        # Our sequential RGB fixtures have a 14-byte SOS. Count scan reads
        # independently of the number of structural header bytes inspected.
        self.scan_starts = {m.start() + 14 for m in re.finditer(rb"\xff\xda", data)}

    def read(self, size: int = -1) -> bytes:
        assert 0 <= size <= 65535
        if self.tell() in self.scan_starts:
            self.scan_bytes += size
        chunk = super().read(size)
        self.bytes_read += len(chunk)
        return chunk


@pytest.mark.parametrize("optimize", [False, True])
def test_large_metadata_is_skipped_by_seeking(optimize: bool) -> None:
    data = bytearray(make_mpf(optimize=optimize))
    control = _MeasuredStream(data)
    assert classify_mpf(control).kind is MpfKind.PRIMARY_WITH_PREVIEWS
    base = data.index(b"MPF\0") + 4
    # Inserting before the TIFF header keeps all TIFF-relative offsets intact.
    extra = (b"\xff\xe1\xff\xff" + bytes(65533)) * 128
    size, = struct.unpack_from("<I", data, base + TABLE + 4)
    struct.pack_into("<I", data, base + TABLE + 4, size + len(extra))
    data[2:2] = extra
    stream = _MeasuredStream(data)
    result = classify_mpf(stream)
    assert result.kind is MpfKind.PRIMARY_WITH_PREVIEWS
    assert result.segments[0].end == size + len(extra)
    # Each extra APP1 costs only its marker and length, regardless of payload.
    assert stream.bytes_read == control.bytes_read + 4 * 128
    assert stream.scan_bytes == control.scan_bytes
    assert stream.bytes_read - stream.scan_bytes < 2048
    if optimize:
        # Each of the three images now also validates two 8-bit DQT payloads.
        assert stream.bytes_read < 2048 + 3 * 2 * 64


def test_excessive_marker_padding_stops_early() -> None:
    stream = _MeasuredStream(b"\xff\xd8" + b"\xff" * 100_000)
    assert classify_mpf(stream).kind is MpfKind.INSPECTION_LIMIT
    assert stream.bytes_read < 5000


def test_scan_read_budget_is_shared(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.scanning.mpf._MAX_SCAN_BYTES", 800)
    stream = _MeasuredStream(make_mpf())
    stream.seek(7)
    result = classify_mpf(stream)
    assert result.kind is MpfKind.INSPECTION_LIMIT and not result.segments
    assert stream.tell() == 7
    assert stream.scan_bytes == 800


def test_markers_cross_pixel_read_boundaries(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data = make_mpf()
    jpeg = data[data.rindex(b"\xff\xd8"):]
    scan = jpeg.index(b"\xff\xda") + 14
    path = tmp_path / "single.jpg"
    # This test supplies bytes directly to exercise the structural reader.
    # Both a stuffed FF and the EOI prefix are split across consecutive reads.
    single = jpeg[:scan] + b"\xff\x00\xd9" + jpeg[scan:]
    path.write_bytes(single)
    monkeypatch.setattr("app.scanning.mpf._MAX_SCAN_BYTES", 2)
    with JpegDecodeStream(FileIO(path, "r")) as stream:
        def read_pixels() -> None:
            stream.seek(0)
            stream.read(scan + 1)
            stream.read(len(single) - stream.tell() - 1)
            stream.read(1)

        assert classify_mpf(stream, load_pixels=read_pixels).kind is MpfKind.NO_MPF
        assert stream.tell() == 0

    with JpegDecodeStream(FileIO(path, "r")) as stream:
        def skip_pixels() -> None:
            stream.seek(scan)
            stream.read(1)
            stream.seek(-2, 2)
            stream.read(2)

        result = classify_mpf(stream, load_pixels=skip_pixels)
        assert result.kind is MpfKind.INSPECTION_LIMIT and not result.segments
        assert stream.tell() == 0


def test_io_error_propagates_and_restores_position() -> None:
    class OfflineStream(BytesIO):
        def read(self, size: int = -1) -> bytes:
            raise OSError("offline")

    stream = OfflineStream(make_mpf())
    stream.seek(12)
    with pytest.raises(OSError, match="offline"):
        classify_mpf(stream)
    assert stream.tell() == 12
