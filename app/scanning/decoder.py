"""Native image libraries run only in a disposable, time-bounded child process."""
from __future__ import annotations

import base64
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Event
import time
from typing import BinaryIO, TYPE_CHECKING
import warnings

from app.core.models import SafetyError
from app.safety.paths import cancelled, check_path

if TYPE_CHECKING:
    from PIL import Image

RAWS = frozenset(".nef .nrw .cr2 .cr3 .crw .arw .srf .sr2 .dng .raf .orf .rw2 .pef .srw .3fr .erf .k25 .iiq .mos .mef .rwl".split())
IMAGES = frozenset(".jpg .jpeg .png .tif .tiff .bmp .webp .heic .heif .avif".split())
MAX_PIXELS = 100_000_000
TIMEOUT = 60.0


def _verify_mpf_scan(region: BinaryIO, size: tuple[int, int]) -> None:
    """Reject libjpeg recovery that Pillow can silently accept."""
    from PySide6.QtCore import QIODevice, QMessageLogContext, QSize, QtMsgType, qInstallMessageHandler
    from PySide6.QtGui import QImageReader

    class SegmentDevice(QIODevice):
        def isSequential(self) -> bool:
            return True

        def readData(self, maximum: int) -> bytes:
            return region.read(maximum) if maximum > 0 else b""

    region.seek(0)
    device = SegmentDevice()
    device.open(QIODevice.OpenModeFlag.ReadOnly)
    reader = QImageReader(device, b"jpeg")
    reader.setAutoDetectImageFormat(False)
    # Read all coded units with a reduced output bitmap to limit memory use.
    width, height = size
    reader.setScaledSize(QSize((width + 7) // 8, (height + 7) // 8))
    warned = False

    def observe(kind: QtMsgType, context: QMessageLogContext, _message: str) -> None:
        nonlocal warned
        if kind in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg):
            if context.category in ("qt.gui.imageio.jpeg", "default"):
                warned = True

    # The disposable worker decodes one file on one thread. Qt's JPEG plugin
    # reports recoverable codec errors through its process-wide message handler.
    previous = qInstallMessageHandler(observe)
    try:
        if reader.read().isNull() or warned:
            raise SafetyError("multiframe_review_required.invalid_structure")
    finally:
        qInstallMessageHandler(previous)
        device.close()


def _check_frames(original: Image.Image, source: BinaryIO) -> None:
    from PIL import Image
    from PIL.ContainerIO import ContainerIO
    from app.scanning.mpf import MpfKind, classify_mpf

    count = getattr(original, "n_frames", 1)
    if original.format in ("JPEG", "MPO"):
        load_pixels = original.load if original.format == "JPEG" and count == 1 else None
        result = classify_mpf(source, load_pixels=load_pixels)
        if result.kind is MpfKind.INSPECTION_LIMIT:
            raise SafetyError("mpf_inspection_limit")
        if result.kind is MpfKind.MULTI_IMAGE:
            raise SafetyError("multiframe_review_required.independent_images")
        if result.kind is MpfKind.INVALID:
            raise SafetyError("multiframe_review_required.invalid_structure")
        if result.kind is MpfKind.PRIMARY_WITH_PREVIEWS:
            expected = len(result.segments) if original.format == "MPO" else 1
            if count != expected:
                raise SafetyError("multiframe_review_required.invalid_structure")
            # Check the bounded primary even when Pillow exposes only frame zero.
            # Keep the original Pillow image for EXIF, preview and fingerprints.
            primary_position = source.tell()
            primary = result.segments[0]
            region = ContainerIO(source, primary.start, primary.end - primary.start)
            _verify_mpf_scan(region, original.size)
            for part in result.segments[1:]:
                region = ContainerIO(source, part.start, part.end - part.start)
                with Image.open(region, formats=("JPEG",)) as auxiliary:
                    if auxiliary.width > original.width or auxiliary.height > original.height:
                        raise SafetyError("multiframe_review_required.invalid_structure")
                    size = auxiliary.size
                    auxiliary.load()
                _verify_mpf_scan(region, size)
            source.seek(primary_position)
            return
        if result.kind is not MpfKind.NO_MPF:
            raise SafetyError("multiframe_review_required")
    if count != 1:
        raise SafetyError("multiframe_review_required")


def _decode(path: str, *, preview: bool = True, preview_size: int = 880) -> dict:
    from app.scanning.fingerprints import perceptual
    from PIL import Image, ImageOps
    from pillow_heif import register_heif_opener

    register_heif_opener()
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    warnings.simplefilter("error", Image.DecompressionBombWarning)

    def dimensions(w: int, h: int) -> None:
        if w <= 0 or h <= 0 or w * h > MAX_PIXELS:
            raise SafetyError("pixel_limit")

    if Path(path).suffix.lower() in RAWS:
        image_format = "RAW"
        import rawpy
        with rawpy.imread(path) as raw:
            w, h = int(raw.sizes.width), int(raw.sizes.height)
            dimensions(w, h)
            try:
                thumb = raw.extract_thumb()
                if thumb.format == rawpy.ThumbFormat.JPEG:
                    with Image.open(io.BytesIO(thumb.data)) as original:
                        dimensions(*original.size)
                        im = ImageOps.exif_transpose(original).copy()
                else:
                    dimensions(thumb.data.shape[1], thumb.data.shape[0])
                    im = Image.fromarray(thumb.data)
            except (rawpy.LibRawNoThumbnailError, rawpy.LibRawUnsupportedThumbnailError):
                im = Image.fromarray(raw.postprocess(half_size=True, output_bps=8))
    else:
        from app.scanning.mpf import JpegDecodeStream
        with JpegDecodeStream(io.FileIO(path, "r")) as source, Image.open(source) as original:
            image_format = original.format or "UNKNOWN"
            dimensions(*original.size)
            _check_frames(original, source)
            im = ImageOps.exif_transpose(original).copy()
            w, h = im.size

    with im:
        with im.copy() as fingerprint:
            fingerprint.thumbnail((880, 880), Image.Resampling.LANCZOS)
            with fingerprint.convert('RGB') as rgb:
                phash, dhash = perceptual(rgb)
        im.thumbnail((preview_size, preview_size), Image.Resampling.LANCZOS)
        with im.convert("RGB") as rgb:
            result = {"width": w, "height": h, "phash": phash, "dhash": dhash,
                      "image_format": image_format}
            if preview:
                buffer = io.BytesIO()
                rgb.save(buffer, format="PNG")
                result["preview"] = base64.b64encode(buffer.getvalue()).decode("ascii")
    return result


def decode(path: str | Path, cancel: Event | None = None, *, timeout: float = TIMEOUT,
           preview: bool = True, preview_size: int = 880) -> dict:
    if type(preview_size) is not int or not 1 <= preview_size <= 2048:
        raise ValueError('invalid_preview_size')
    p = check_path(path)
    cancelled(cancel)
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    process = subprocess.Popen(
        [sys.executable, "-B", "-m", "app.scanning.decoder",
         "--worker" if preview else "--index-worker", str(p)] + ([str(preview_size)] if preview_size != 880 else []),
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        cwd=Path(__file__).resolve().parents[2], env=env,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    deadline = time.monotonic() + timeout
    try:
        while True:
            cancelled(cancel)
            if time.monotonic() >= deadline:
                raise SafetyError("decoder_timeout")
            try:
                output, error = process.communicate(timeout=min(0.1, max(0.001, deadline - time.monotonic())))
                break
            except subprocess.TimeoutExpired:
                continue
        if process.returncode:
            raise SafetyError(f"decoder_failed: {error.decode('utf-8', errors='replace')[-1000:]}")
        try:
            result = json.loads(output)
            if not isinstance(result, dict):
                raise ValueError("not an object")
        except (ValueError, TypeError) as exc:
            raise SafetyError("decoder_invalid_response") from exc
        if "error" in result:
            raise SafetyError(result["error"])
        required = ("width", "height", "phash", "dhash") + (("preview",) if preview else ())
        if not all(key in result for key in required):
            raise SafetyError("decoder_invalid_response")
        return result
    finally:
        if process.poll() is None:
            process.kill()
        process.communicate()


def open_picture(path: str | Path, cancel: Event | None = None) -> tuple[Image.Image, int, int, bool]:
    from PIL import Image
    result = decode(path, cancel)
    with Image.open(io.BytesIO(base64.b64decode(result["preview"]))) as image:
        return image.copy(), result["width"], result["height"], Path(path).suffix.lower() in RAWS


if __name__ == "__main__":
    # Configure the worker before Qt initializes. Desktop logging filters must
    # not silence the libjpeg warning used to reject incomplete MPF scans.
    rules = os.environ.get("QT_LOGGING_RULES", "")
    os.environ["QT_LOGGING_RULES"] = f"{rules};qt.gui.imageio.jpeg.warning=true;default.warning=true"
    try:
        response = _decode(sys.argv[2], preview=sys.argv[1] != "--index-worker",
                           preview_size=int(sys.argv[3]) if len(sys.argv) > 3 else 880)
    except Exception as exc:
        response = {"error": f"{type(exc).__name__}: {exc}"}
    sys.stdout.buffer.write(json.dumps(response).encode("utf-8"))
