"""Bounded MP index inspection for seekable JPEG streams.

This validates container metadata and JPEG boundaries. Pixel decoding and
limits on decoded dimensions remain the decoder's responsibility.
"""

from bisect import bisect_left
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from enum import Enum, auto
import io
import re
import struct
from typing import BinaryIO


class MpfKind(Enum):
    NO_MPF = auto()
    PRIMARY_WITH_PREVIEWS = auto()
    MULTI_IMAGE = auto()
    INVALID = auto()
    INSPECTION_LIMIT = auto()


@dataclass(frozen=True)
class MpfSegment:
    """Zero-based index and absolute byte range [start, end)."""

    index: int
    mp_type: int
    start: int
    end: int


@dataclass(frozen=True)
class MpfResult:
    kind: MpfKind
    segments: tuple[MpfSegment, ...] = ()


_PRIMARY = 0x030000
_PREVIEWS = frozenset((0x010001, 0x010002))
_INDEPENDENT = frozenset((0x020001, 0x020002, 0x020003))
_REPRESENTATIVE = 0x20000000
# Shared across all images, including marker padding and DHT definitions. Skip unrelated payloads
# by seeking. At most one APP2 payload (under 64 KiB) is read in full.
_MAX_MARKERS = 4096
# Bound dedicated scan I/O, including read-ahead, across the entire container.
_MAX_SCAN_BYTES = 64 * 1024 * 1024
_SCAN_MARKER = re.compile(rb"\xff(?=[^\x00])")  # FF 00 encodes a literal FF.


class _InvalidMpf(ValueError):
    pass


class _InspectionLimit(Exception):
    pass


class JpegDecodeStream(io.BufferedReader):
    """Remember markers in contiguous bytes already read to decode a plain JPEG."""

    def __init__(self, raw: io.FileIO) -> None:
        super().__init__(raw)
        self._markers: list[tuple[int, int]] = []
        self._next: int | None = None
        self._ends_in_ff = False

    def read(self, size: int = -1) -> bytes:
        data = super().read(size)
        if self._next is None:
            return data
        end = self.tell()
        first = self._next - (end - len(data))
        if not 0 <= first < len(data):
            return data  # Never infer marker absence across a seek or a gap.
        block = data[first:]
        origin = self._next
        if self._ends_in_ff:
            block = b"\xff" + block
            origin -= 1
        for match in _SCAN_MARKER.finditer(block):
            index = match.start()
            self._markers.append((origin + index, block[index + 1]))
            if len(self._markers) >= _MAX_MARKERS:
                self._next = None
                return data
        self._ends_in_ff = block.endswith(b"\xff")
        self._next = end
        return data

    def markers_from_pixels(self, start: int, load: Callable[[], object]) -> list[tuple[int, int]]:
        position = self.tell()
        self._markers = []
        self._next = start
        self._ends_in_ff = False
        try:
            load()
            return self._markers
        finally:
            self._next = None
            self.seek(position)


def _entry_table(tiff: bytes) -> tuple[struct.Struct, bytes]:
    if tiff.startswith(b"II*\0"):
        order = "<"
    elif tiff.startswith(b"MM\0*"):
        order = ">"
    else:
        raise _InvalidMpf

    # Accept the single version/count/entries directory we can verify.
    # Additional directories and unrecognised layouts require review.
    directory, = struct.unpack_from(order + "I", tiff, 4)
    if directory < 8 or directory % 2:
        raise _InvalidMpf
    tags, = struct.unpack_from(order + "H", tiff, directory)
    if tags != 3:
        raise _InvalidMpf
    first = directory + 2
    if struct.unpack_from(order + "HHI4s", tiff, first) != (0xB000, 7, 4, b"0100"):
        raise _InvalidMpf
    tag, kind, length, count = struct.unpack_from(order + "HHII", tiff, first + 12)
    if (tag, kind, length) != (0xB001, 4, 1) or count < 2:
        raise _InvalidMpf
    entry = struct.Struct(order + "IIIHH")
    tag, kind, length, table = struct.unpack_from(order + "HHII", tiff, first + 24)
    if (tag, kind, length) != (0xB002, 7, count * entry.size):
        raise _InvalidMpf
    next_ifd, = struct.unpack_from(order + "I", tiff, first + 36)
    if next_ifd or table < first + 40 or table % 2 or table + length != len(tiff):
        raise _InvalidMpf
    return entry, tiff[table:]


def _parse_index(tiff: bytes, base: int, file_size: int) -> MpfResult:
    entry, table = _entry_table(tiff)
    segments = []
    classification = MpfKind.PRIMARY_WITH_PREVIEWS
    expected_start = 0
    for index, fields in enumerate(entry.iter_unpack(table)):
        attribute, size, offset, dep1, dep2 = fields
        mp_type = attribute & 0xFFFFFF
        # Only JPEG, no reserved bits or dependency links, and one representative.
        flags = attribute & 0xFF000000
        if dep1 or dep2 or flags != (_REPRESENTATIVE if index == 0 else 0):
            raise _InvalidMpf
        if index == 0:
            if mp_type != _PRIMARY or offset != 0:
                raise _InvalidMpf
            start = 0
        else:
            if mp_type in _INDEPENDENT:
                classification = MpfKind.MULTI_IMAGE
            elif mp_type not in _PREVIEWS:
                raise _InvalidMpf
            # Secondary offsets are relative to the TIFF header, not the SOI.
            start = base + offset
        # Require complete, ordered coverage. A gap could hide another image.
        end = start + size
        if start != expected_start or size < 4 or end > file_size:
            raise _InvalidMpf
        segments.append(MpfSegment(index, mp_type, start, end))
        expected_start = end
    if expected_start != file_size:
        raise _InvalidMpf
    return MpfResult(classification, tuple(segments))


class _Frame:
    """Component layout and the scans already seen in one JPEG."""

    def __init__(self, marker: int, data: bytes) -> None:
        precision, height, width, count = struct.unpack_from(">BHHB", data)
        if precision != 8 and (marker == 0xC0 or precision != 12):
            raise _InvalidMpf
        if not width or not height or not count or len(data) != 6 + 3 * count:
            raise _InvalidMpf
        self.marker = marker
        self.precision = precision
        self.width = width
        self.height = height
        self.sampling: dict[int, tuple[int, int]] = {}
        self.quantization: dict[int, int] = {}
        self.used_tables: dict[int, bytes] = {}
        self.scanned: set[int] = set()
        self.approximation: dict[tuple[int, int], int] = {}
        for component, sampling, table in struct.iter_unpack("BBB", data[6:]):
            horizontal, vertical = divmod(sampling, 16)
            if not (1 <= horizontal <= 4 and 1 <= vertical <= 4):
                raise _InvalidMpf
            if component in self.sampling or table > 3:
                raise _InvalidMpf
            self.sampling[component] = horizontal, vertical
            self.quantization[component] = table
        # The decoder cannot upsample a component by a fractional ratio.
        self.max_h = max(h for h, _ in self.sampling.values())
        self.max_v = max(v for _, v in self.sampling.values())
        for h, v in self.sampling.values():
            if self.max_h % h or self.max_v % v:
                raise _InvalidMpf

    def _mcu_count(self, selectors: bytes) -> int:
        """Count minimum coded units, including partial rows and columns."""
        # An interleaved MCU spans one full sampling group. With a single
        # component each 8x8 block is an MCU, even in a progressive scan.
        unit_width, unit_height = 8 * self.max_h, 8 * self.max_v
        if len(selectors) == 1:
            h, v = self.sampling[selectors[0]]
            unit_width //= h
            unit_height //= v
        columns = (self.width + unit_width - 1) // unit_width
        rows = (self.height + unit_height - 1) // unit_height
        return columns * rows

    def add_scan(self, data: bytes, quantization: dict[int, bytes], huffman: set[int]) -> int:
        """Validate the scan header and return its minimum coded unit count."""
        count = data[0]
        if not 1 <= count <= 4 or len(data) != 4 + 2 * count:
            raise _InvalidMpf
        selectors = data[1:-3:2]
        selected = set(selectors)
        # Interleaved scans must preserve frame order, even for non-numeric IDs.
        if selectors != bytes(c for c in self.sampling if c in selected):
            raise _InvalidMpf
        for component in selectors:
            table = quantization.get(self.quantization[component])
            if table is None or (self.precision == 8 and len(table) != 64):
                raise _InvalidMpf
            # A progressive component must keep its original quantizers
            # across scans, even if its table slot is redefined.
            if self.used_tables.setdefault(component, table) != table:
                raise _InvalidMpf
        if count > 1:
            factors = (self.sampling[c] for c in selectors)
            if sum(h * v for h, v in factors) > 10:
                raise _InvalidMpf
        first, last, approx = data[-3:]
        max_table = 1 if self.marker == 0xC0 else 3
        for tables in data[2:-3:2]:
            dc, ac = divmod(tables, 16)
            if dc > max_table or ac > max_table:
                raise _InvalidMpf
            if self.marker == 0xC2 and (dc if first else ac):
                raise _InvalidMpf
            # A DC refinement scan carries raw bits and needs no Huffman code.
            if first == 0 and approx < 16 and dc not in huffman:
                raise _InvalidMpf
            if last and (0x10 | ac) not in huffman:
                raise _InvalidMpf
        if self.marker == 0xC2:  # Progressive DC or single-component AC scan
            self._progressive_scan(selected, first, last, approx)
        elif (first, last, approx) != (0, 63, 0) or selected & self.scanned:
            raise _InvalidMpf
        self.scanned.update(selected)
        return self._mcu_count(selectors)

    def _progressive_scan(self, selected: set[int], first: int, last: int, approx: int) -> None:
        if first == 0:
            if last != 0:
                raise _InvalidMpf
        elif len(selected) != 1 or not first <= last <= 63 or not selected <= self.scanned:
            raise _InvalidMpf
        high, low = divmod(approx, 16)
        if high > 13 or low > 13 or (high and high != low + 1):
            raise _InvalidMpf
        # Initial scans introduce a coefficient. Refinements must pick up
        # exactly where the previous scan for that coefficient stopped.
        for component in selected:
            for coefficient in range(first, last + 1):
                key = component, coefficient
                if self.approximation.get(key) != (high or None):
                    raise _InvalidMpf
                self.approximation[key] = low


class _JpegReader:
    def __init__(self, stream: BinaryIO, size: int, load_pixels: Callable[[], object] | None) -> None:
        self.stream = stream
        self.load_pixels = load_pixels
        self.pixel_markers: list[tuple[int, int]] | None = None
        self.size = size
        self.remaining = _MAX_MARKERS
        self.scan_remaining = _MAX_SCAN_BYTES
        self.result = MpfResult(MpfKind.NO_MPF)

    def _read(self, size: int) -> bytes:
        data = self.stream.read(size)
        if len(data) != size:
            raise _InvalidMpf
        return data

    def _marker_byte(self) -> int:
        if self.remaining == 0:
            raise _InspectionLimit
        self.remaining -= 1
        return self._read(1)[0]

    def _quantization_tables(self, stop: int, defined: dict[int, bytes]) -> None:
        """Read each DQT as 64 nonzero 8- or 16-bit values (T.81 B.2.4.1)."""
        if not 65 <= stop - self.stream.tell() <= 4 * 129:
            raise _InvalidMpf
        while self.stream.tell() < stop:
            precision, slot = divmod(self._read(1)[0], 16)
            size = 64 * (precision + 1)
            if precision > 1 or slot > 3 or self.stream.tell() + size > stop:
                raise _InvalidMpf
            table = self._read(size)
            values = struct.unpack(">64H", table) if precision else table
            if 0 in values:
                raise _InvalidMpf
            defined[slot] = table

    def _huffman_tables(self, stop: int, defined: set[int]) -> None:
        """Validate bounded DHT definitions and the DC category range."""
        if self.stream.tell() == stop:
            raise _InvalidMpf
        while self.stream.tell() < stop:
            if stop - self.stream.tell() < 17:
                raise _InvalidMpf
            table = self._marker_byte()
            table_class, slot = divmod(table, 16)
            if table_class > 1 or slot > 3:
                raise _InvalidMpf
            counts = self._read(16)
            symbols = sum(counts)
            if not 1 <= symbols <= 256 or self.stream.tell() + symbols > stop:
                raise _InvalidMpf
            # The all-ones code is reserved, so a full tree is invalid too.
            available = 1
            for count in counts:
                available = 2 * available - count
                if available <= 0:
                    raise _InvalidMpf
            if table_class == 0:
                if max(self._read(symbols)) > 15:
                    raise _InvalidMpf
            else:
                self.stream.seek(symbols, 1)
            defined.add(table)

    def _scan_markers(self, end: int) -> Iterator[tuple[int, int]]:
        while self.stream.tell() < end:
            pos = self.stream.tell()
            if (end - pos > self.scan_remaining and self.result.kind is MpfKind.NO_MPF
                    and self.load_pixels is not None and isinstance(self.stream, JpegDecodeStream)):
                if self.pixel_markers is None:
                    self.pixel_markers = self.stream.markers_from_pixels(pos, self.load_pixels)
                index = bisect_left(self.pixel_markers, (pos, 0))
                if index < len(self.pixel_markers):
                    offset, code = self.pixel_markers[index]
                    if offset + 2 > end:
                        raise _InvalidMpf
                    yield offset, code
                    self.stream.seek(offset + 2)
                    continue
            if end - pos < 2:
                raise _InvalidMpf
            if self.scan_remaining < 2:
                raise _InspectionLimit
            size = min(32768, end - pos, self.scan_remaining)
            chunk = self._read(size)
            self.scan_remaining -= size
            for match in _SCAN_MARKER.finditer(chunk):
                yield pos + match.start(), chunk[match.start() + 1]
            if chunk.endswith(b"\xff"):
                # The next byte distinguishes a stuffed byte from a marker.
                self.stream.seek(pos + size - 1)
        raise _InvalidMpf

    def _skip_scan(self, end: int, remaining_restarts: int) -> None:
        """Check restart geometry and seek back to the first terminating marker."""
        data_start = self.stream.tell()
        expected = 0xD0
        for offset, marker in self._scan_markers(end):
            if offset == data_start:
                raise _InvalidMpf
            if not 0xD0 <= marker <= 0xD7:
                if remaining_restarts:
                    raise _InvalidMpf
                self.stream.seek(offset)
                return
            if not remaining_restarts or marker != expected:
                raise _InvalidMpf
            remaining_restarts -= 1
            expected = 0xD0 if marker == 0xD7 else marker + 1
            data_start = offset + 2

    def inspect_image(self, start: int, end: int) -> None:
        """Walk JPEG markers through the first structural end of image."""
        self.stream.seek(start)
        if self._read(2) != b"\xff\xd8":
            raise _InvalidMpf
        frame = None
        restart_interval = 0
        quantization: dict[int, bytes] = {}
        huffman: set[int] = set()
        while self.stream.tell() < end:
            if self._read(1) != b"\xff":
                raise _InvalidMpf
            marker = self._marker_byte()
            while marker == 0xFF:
                marker = self._marker_byte()
            if marker == 0xD9:
                if self.stream.tell() != end or frame is None or frame.scanned != frame.sampling.keys():
                    raise _InvalidMpf
                return
            length = int.from_bytes(self._read(2), "big")
            stop = self.stream.tell() + length - 2
            if length < 2 or stop > end - 2:
                raise _InvalidMpf

            if marker == 0xE2:
                prefix = self._read(min(4, length - 2))
                if prefix.startswith(b"MPF"):
                    if prefix != b"MPF\0" or start or self.result.segments or (frame and frame.scanned):
                        raise _InvalidMpf
                    base = self.stream.tell()
                    self.result = _parse_index(self._read(stop - base), base, self.size)
                    end = self.result.segments[0].end
                    if stop >= end - 2:
                        raise _InvalidMpf
            elif marker in (0xC0, 0xC1, 0xC2):  # Sequential or progressive SOF
                if frame is not None or not 11 <= length <= 8 + 3 * 255:
                    raise _InvalidMpf
                frame = _Frame(marker, self._read(length - 2))
            elif marker == 0xDA:  # Start of scan
                if frame is None or not 8 <= length <= 14:
                    raise _InvalidMpf
                units = frame.add_scan(self._read(length - 2), quantization, huffman)
                # Restart markers separate intervals. None follows the last MCU.
                restarts = (units - 1) // restart_interval if restart_interval else 0
                self._skip_scan(end, restarts)
                continue
            elif marker == 0xC4:
                self._huffman_tables(stop, huffman)
            elif marker == 0xDB:
                self._quantization_tables(stop, quantization)
            elif marker == 0xDD:  # Define restart interval
                if length != 4:
                    raise _InvalidMpf
                restart_interval = int.from_bytes(self._read(2), "big")
            elif not (0xE0 <= marker <= 0xEF or marker == 0xFE):
                raise _InvalidMpf
            self.stream.seek(stop)
        raise _InvalidMpf


def classify_mpf(stream: BinaryIO, *, load_pixels: Callable[[], object] | None = None) -> MpfResult:
    """Inspect a JPEG from byte zero and restore the caller's position.

    Budget exhaustion and invalid structures return distinct results without ranges.
    A decoder may supply its normal pixel load on the same JpegDecodeStream.
    I/O errors propagate so a disconnected drive cannot look like a plain JPEG.
    """
    original = stream.tell()
    try:
        size = stream.seek(0, 2)
        reader = _JpegReader(stream, size, load_pixels)
        reader.inspect_image(0, size)
        for part in reader.result.segments[1:]:
            reader.inspect_image(part.start, part.end)
        return reader.result
    except _InspectionLimit:
        return MpfResult(MpfKind.INSPECTION_LIMIT)
    except (_InvalidMpf, struct.error):
        return MpfResult(MpfKind.INVALID)
    finally:
        stream.seek(original)
