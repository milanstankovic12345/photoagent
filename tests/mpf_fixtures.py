"""Small synthetic JPEGs for MPF tests. No source photographs are needed."""

from io import BytesIO
import struct
from typing import Literal

from PIL import Image


def _jpeg(image: Image.Image, *, optimize: bool) -> bytes:
    output = BytesIO()
    image.save(output, format="JPEG", quality=90, optimize=optimize)
    return output.getvalue()


Variant = Literal["previews", "changed_preview", "independent", "bad_count", "bad_offset", "bad_size", "bad_soi"]


def make_mpf(
    variant: Variant = "previews", *, big_endian: bool = False, optimize: bool = False,
) -> bytes:
    """Build a three-image MPO, optionally changing one field or JPEG marker."""
    with Image.new("RGB", (128, 96), "navy") as main:
        main.paste("gold", (16, 8, 64, 72))
        primary = _jpeg(main, optimize=optimize)
        if variant == "independent":
            with Image.new("RGB", main.size, "red") as red, Image.new("RGB", main.size, "green") as green:
                second, third = _jpeg(red, optimize=optimize), _jpeg(green, optimize=optimize)
            types = (0x020003, 0x020003)  # Multi-angle images
        else:
            with main.resize((32, 24)) as small, main.resize((64, 48)) as large:
                second, third = _jpeg(small, optimize=optimize), _jpeg(large, optimize=optimize)
            types = (0x010001, 0x010002)

    # Insert APP2 after the JPEG writer's initial JFIF APP0 segment.
    assert primary.startswith(b"\xff\xd8\xff\xe0")
    insert_at = 4 + int.from_bytes(primary[4:6], "big")
    tiff_start = insert_at + 8  # APP2 marker, length and MPF identifier
    # TIFF header, IFD tag count, three tags and the next-IFD pointer.
    table = 8 + 2 + 3 * 12 + 4
    order = ">" if big_endian else "<"
    entry = struct.Struct(order + "IIIHH")
    table_size = 3 * entry.size
    app2_size = 8 + table + table_size
    primary_size = len(primary) + app2_size

    count = 3
    second_offset = primary_size - tiff_start
    third_offset = second_offset + len(second)
    third_size = len(third)
    if variant == "changed_preview":
        # Change the last preview's luminance without changing its length or the MP index.
        dqt = third.index(b"\xff\xdb\x00\x43\x00")  # 8-bit luminance table
        preview = bytearray(third)
        preview[dqt + 5] += 1  # DC quantizer
        third = bytes(preview)
    elif variant == "bad_count":
        count = 4
    elif variant == "bad_offset":
        third_offset += third_size  # points to EOF
    elif variant == "bad_size":
        third_size -= 2  # excludes the end-of-image marker
    elif variant == "bad_soi":
        third = b"\0\0" + third[2:]
    elif variant not in ("previews", "independent"):
        raise ValueError(variant)

    # JPEG lengths stay big-endian regardless of the TIFF byte order.
    app2 = b"".join((
        b"\xff\xe2" + struct.pack(">H", app2_size - 2) + b"MPF\0",
        (b"MM" if big_endian else b"II") + struct.pack(order + "HIH", 42, 8, 3),
        struct.pack(order + "HHI4s", 0xB000, 7, 4, b"0100"),
        struct.pack(order + "HHII", 0xB001, 4, 1, count),
        struct.pack(order + "HHII", 0xB002, 7, table_size, table),
        struct.pack(order + "I", 0),
        entry.pack(0x20030000, primary_size, 0, 0, 0),  # representative primary
        entry.pack(types[0], len(second), second_offset, 0, 0),
        entry.pack(types[1], third_size, third_offset, 0, 0),
    ))
    return primary[:insert_at] + app2 + primary[insert_at:] + second + third
