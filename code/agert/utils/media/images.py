"""Image inspection, model-bound downscaling, and lossless-source cropping.

Imports ``Pillow`` lazily so the core runtime stays dependency-free while
preserving EXIF-upright visual coordinates consistently across ``inspect_image``,
``prepare_image_for_model``, and ``crop_image``.
"""

from __future__ import annotations

import io
import math
import struct
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from .mime import SAFE_INLINE_IMAGE_MIMES, detect_mime

if TYPE_CHECKING:
    from collections.abc import Sequence

# User-facing installation guidance raised when Pillow is absent.
_INSTALL_HINT = (
    "Image processing requires 'Pillow'. Install with: pip install 'agert[media]'"
)


@dataclass(frozen=True)
class ImageInfo:
    """Decoded dimensional metadata of an image payload.

    Attributes:
        width: Upright pixel width (``0`` if dimensions could not be parsed).
        height: Upright pixel height (``0`` if dimensions could not be parsed).
        format: Image format label (e.g., ``"PNG"``, ``"JPEG"``).
        mode: Pillow pixel mode (e.g., ``"RGB"``, ``"RGBA"``), or ``""`` when
            parsed from headers without Pillow.
        size: Raw encoded byte length of the image payload.
    """

    width: int
    height: int
    format: str
    mode: str
    size: int


def _import_pil() -> tuple[Any, Any]:
    """Import ``PIL.Image`` and ``PIL.ImageOps`` lazily.

    Returns:
        Two-tuple ``(PIL.Image, PIL.ImageOps)``.

    Raises:
        RuntimeError: If Pillow is not installed.
    """
    try:
        from PIL import Image, ImageOps
    except ImportError as error:
        raise RuntimeError(_INSTALL_HINT) from error
    return Image, ImageOps


def _sniff_dimensions(data: bytes, mime: str) -> tuple[int, int]:
    """Read pixel dimensions from PNG/GIF/JPEG headers without Pillow.

    Args:
        data: Raw image bytes.
        mime: Detected MIME type selecting the header parser.

    Returns:
        Two-tuple ``(width, height)``, or ``(0, 0)`` if the format or header is
        unsupported.
    """
    # PNG IHDR chunk starts at byte 16 with big-endian (width, height).
    if (
        mime == "image/png"
        and len(data) >= 24
        and data.startswith(b"\x89PNG\r\n\x1a\n")
    ):
        w, h = struct.unpack(">II", data[16:24])
        return int(w), int(h)
    # GIF logical screen descriptor stores little-endian (width, height) at bytes 6..10.
    if mime == "image/gif" and len(data) >= 10 and data[:6] in (b"GIF87a", b"GIF89a"):
        w, h = struct.unpack("<HH", data[6:10])
        return int(w), int(h)
    # Scan JPEG markers until the first Start-of-Frame (SOF) segment.
    if mime == "image/jpeg" and data.startswith(b"\xff\xd8"):
        pos = 2
        n = len(data)
        while pos + 4 <= n:
            if data[pos] != 0xFF:
                pos += 1
                continue
            while pos < n and data[pos] == 0xFF:
                pos += 1
            if pos >= n:
                break
            marker = data[pos]
            pos += 1
            if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                continue
            if pos + 2 > n:
                break
            seg_len = struct.unpack(">H", data[pos : pos + 2])[0]
            if seg_len < 2 or pos + seg_len > n:
                break
            if (
                marker
                in (
                    0xC0,
                    0xC1,
                    0xC2,
                    0xC3,
                    0xC5,
                    0xC6,
                    0xC7,
                    0xC9,
                    0xCA,
                    0xCB,
                    0xCD,
                    0xCE,
                    0xCF,
                )
                and seg_len >= 7
            ):
                h, w = struct.unpack(">HH", data[pos + 3 : pos + 7])
                return int(w), int(h)
            pos += seg_len
    return 0, 0


def _open_upright(data: bytes) -> tuple[Any, str, bool]:
    """Open raw image bytes with Pillow and apply EXIF orientation consistently.

    Args:
        data: Raw image bytes to decode.

    Returns:
        Three-tuple ``(image, original_format, exif_changed)`` where
        ``exif_changed`` is ``True`` when EXIF transposition altered the pixel
        layout or dimensions.

    Raises:
        RuntimeError: If Pillow is not installed.
        ValueError: If Pillow cannot decode ``data``.
    """
    Image, ImageOps = _import_pil()
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception as error:
        raise ValueError(f"failed to decode image: {error}") from error
    orig_format = img.format or ""
    transposed = ImageOps.exif_transpose(img)
    # Track whether transposition actually changed orientation so already-upright
    # web-safe images can be passed through without lossy re-encoding.
    changed = transposed is not img and (
        transposed.size != img.size or transposed.tobytes() != img.tobytes()
    )
    return transposed, orig_format, changed


def _encode_pil(img: Any, preferred_mime: str = "image/jpeg") -> tuple[bytes, str]:
    """Encode a PIL image to PNG (for alpha) or JPEG (for opaque images).

    Args:
        img: Decoded ``PIL.Image.Image`` instance.
        preferred_mime: Preferred output MIME type (``"image/png"`` or
            ``"image/jpeg"``); images with transparency always encode as PNG.

    Returns:
        Two-tuple ``(encoded_bytes, out_mime)``.
    """
    buf = io.BytesIO()
    if img.mode.startswith("I;16"):
        img = img.convert("I").point(lambda p: p * (1.0 / 256.0)).convert("L")
    elif img.mode == "I":
        lo, hi = img.getextrema()
        span = (hi - lo) if hi > lo else 1
        img = img.point(lambda p, lo=lo, span=span: (p - lo) * (255.0 / span)).convert(
            "L"
        )
    has_alpha = img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info
    if has_alpha or preferred_mime == "image/png":
        if has_alpha:
            out = img if img.mode in ("RGBA", "LA") else img.convert("RGBA")
        else:
            out = img if img.mode in ("RGB", "L") else img.convert("RGB")
        out.save(buf, format="PNG", optimize=True)
        return buf.getvalue(), "image/png"
    out = img.convert("RGB") if img.mode != "RGB" else img
    out.save(buf, format="JPEG", quality=85, optimize=True)
    return buf.getvalue(), "image/jpeg"


def inspect_image(data: bytes, mime: str = "") -> ImageInfo:
    """Inspect image dimensions, format, mode, and byte size.

    Applies EXIF orientation when Pillow is installed so reported dimensions
    match the upright visual coordinates used by ``prepare_image_for_model``
    and ``crop_image``.

    Args:
        data: Raw image bytes.
        mime: Optional MIME type hint.

    Returns:
        Populated ``ImageInfo`` dataclass.

    Raises:
        ValueError: If ``data`` is empty or cannot be decoded by Pillow.
    """
    if not data:
        raise ValueError("image data is empty")
    detected = detect_mime(data, hint=mime)
    try:
        img, orig_format, _ = _open_upright(data)
        return ImageInfo(
            width=img.width,
            height=img.height,
            format=orig_format or detected.partition("/")[2].upper(),
            mode=img.mode,
            size=len(data),
        )
    except RuntimeError:
        # Pillow not installed; fall back to header parsing.
        w, h = _sniff_dimensions(data, detected)
        return ImageInfo(
            width=w,
            height=h,
            format=detected.partition("/")[2].upper() or "UNKNOWN",
            mode="",
            size=len(data),
        )


def prepare_image_for_model(
    data: bytes,
    mime: str = "",
    *,
    max_edge: int = 2048,
) -> tuple[bytes, str, tuple[int, int]]:
    """Resize and normalize an image copy for model delivery without altering storage.

    If Pillow is absent and ``data`` is already a standard web raster image,
    returns ``data`` unchanged. Otherwise applies EXIF orientation, converts
    non-web formats (such as BMP/TIFF) to PNG/JPEG, and downscales images whose
    longest edge exceeds ``max_edge``.

    Args:
        data: Raw image bytes.
        mime: Optional MIME type hint.
        max_edge: Maximum longest-side pixel dimension allowed for model input.

    Returns:
        Tuple ``(encoded_bytes, out_mime, (width, height))``.

    Raises:
        ValueError: If ``data`` is empty, ``max_edge < 1``, or decoding fails.
        RuntimeError: If Pillow is absent and ``data`` is not a web-safe raster.
    """
    if not data:
        raise ValueError("image data is empty")
    if isinstance(max_edge, bool) or not isinstance(max_edge, int) or max_edge < 1:
        raise ValueError(f"max_edge must be >= 1, got {max_edge!r}")
    detected = detect_mime(data, hint=mime)
    try:
        Image, _ = _import_pil()
    except RuntimeError:
        if detected in SAFE_INLINE_IMAGE_MIMES:
            return data, detected, _sniff_dimensions(data, detected)
        raise

    img, _, exif_changed = _open_upright(data)
    width, height = img.size
    longest = max(width, height)
    web_safe = detected in {"image/png", "image/jpeg", "image/webp", "image/gif"}
    if longest <= max_edge and web_safe and not exif_changed:
        return data, detected, (width, height)

    if longest > max_edge:
        scale = max_edge / float(longest)
        new_size = (max(1, round(width * scale)), max(1, round(height * scale)))
        img = img.resize(new_size, Image.Resampling.LANCZOS)
        width, height = img.size

    # Keep PNG for small/transparent graphics, JPEG for large opaque photos.
    preferred = (
        "image/png"
        if detected == "image/png" and width * height <= 1_000_000
        else "image/jpeg"
    )
    out_bytes, out_mime = _encode_pil(img, preferred_mime=preferred)
    return out_bytes, out_mime, (width, height)


def crop_image(
    data: bytes,
    box: Sequence[float],
    *,
    unit: str = "normalized",
    max_edge: int = 2048,
) -> tuple[bytes, str, tuple[int, int, int, int], tuple[int, int]]:
    """Crop a region from original raw image bytes and downscale only if needed.

    Args:
        data: Original full-resolution image bytes.
        box: Four-element ``[x1, y1, x2, y2]`` bounding box.
        unit: ``"normalized"`` (fractions in ``[0.0, 1.0]``) or ``"pixels"``.
        max_edge: Maximum longest edge for the returned cropped image.

    Returns:
        Tuple ``(encoded_bytes, out_mime, (px1, py1, px2, py2), (out_w, out_h))``.

    Raises:
        ValueError: If ``data`` is empty, ``unit`` or ``box`` is invalid, or the
            requested region falls out of bounds.
        RuntimeError: If Pillow is not installed.
    """
    if not data:
        raise ValueError("image data is empty")
    if isinstance(max_edge, bool) or not isinstance(max_edge, int) or max_edge < 1:
        raise ValueError(f"max_edge must be >= 1, got {max_edge!r}")
    if unit not in ("normalized", "pixels"):
        raise ValueError(f"unit must be 'normalized' or 'pixels', got {unit!r}")
    if (
        isinstance(box, (str, bytes, bytearray, Mapping))
        or not hasattr(box, "__len__")
        or len(box) != 4
    ):
        raise ValueError("crop must be a 4-element list [x1, y1, x2, y2]")
    coords = []
    for v in box:
        if (
            isinstance(v, bool)
            or not isinstance(v, (int, float))
            or not math.isfinite(v)
        ):
            raise ValueError(f"crop coordinates must be finite numbers, got {box!r}")
        coords.append(float(v))
    x1, y1, x2, y2 = coords
    if x1 >= x2 or y1 >= y2:
        raise ValueError(f"crop box must satisfy x1 < x2 and y1 < y2, got {box!r}")

    Image, _ = _import_pil()
    img, _, _ = _open_upright(data)
    orig_w, orig_h = img.size

    if unit == "normalized":
        if not (
            0.0 <= x1 <= 1.0
            and 0.0 <= y1 <= 1.0
            and 0.0 <= x2 <= 1.0
            and 0.0 <= y2 <= 1.0
        ):
            raise ValueError(
                "normalized crop coordinates must be within [0, 1]; pass unit='pixels' for pixel coordinates"
            )
        px1 = max(0, min(orig_w - 1, int(math.floor(x1 * orig_w))))
        py1 = max(0, min(orig_h - 1, int(math.floor(y1 * orig_h))))
        px2 = max(px1 + 1, min(orig_w, int(math.ceil(x2 * orig_w))))
        py2 = max(py1 + 1, min(orig_h, int(math.ceil(y2 * orig_h))))
    else:
        if x1 < 0 or y1 < 0 or x2 > orig_w or y2 > orig_h:
            raise ValueError(
                f"pixel crop {box!r} is out of bounds for image size {orig_w}x{orig_h}"
            )
        px1, py1 = int(math.floor(x1)), int(math.floor(y1))
        px2, py2 = int(math.ceil(x2)), int(math.ceil(y2))
        if px2 <= px1 or py2 <= py1:
            raise ValueError(f"crop region is empty: {(px1, py1, px2, py2)}")

    cropped = img.crop((px1, py1, px2, py2))
    width, height = cropped.size
    if max(width, height) > max_edge:
        scale = max_edge / float(max(width, height))
        cropped = cropped.resize(
            (max(1, round(width * scale)), max(1, round(height * scale))),
            Image.Resampling.LANCZOS,
        )
        width, height = cropped.size

    detected = detect_mime(data)
    preferred = (
        "image/png"
        if detected == "image/png" and width * height <= 1_000_000
        else "image/jpeg"
    )
    out_bytes, out_mime = _encode_pil(cropped, preferred_mime=preferred)
    return out_bytes, out_mime, (px1, py1, px2, py2), (width, height)
