"""Video metadata probing and timestamped frame extraction (PyAV + OpenCV fallback).

Lazily imports PyAV (``av``) as the primary decoder and falls back to OpenCV
(``cv2``) when PyAV is absent. Short clips use a single sequential pass while
longer clips seek per target timestamp to avoid decoding entire videos.
"""

from __future__ import annotations

from dataclasses import dataclass
import io
import math
import os
from pathlib import Path
import tempfile
from typing import Any

# User-facing installation guidance raised when neither PyAV nor OpenCV is present.
_INSTALL_HINT = (
    "Video frame extraction requires 'av' (PyAV) or 'opencv-python'. "
    "Install with: pip install 'agert[media]'"
)


@dataclass(frozen=True)
class VideoMeta:
    """Container and stream metadata probed from a video asset.

    Attributes:
        duration: Video duration in seconds (``0.0`` when unknown).
        width: Frame pixel width.
        height: Frame pixel height.
        fps: Average or guessed frame rate in frames per second.
        frame_count: Reported or estimated total video frame count.
        has_audio: Whether the container includes an audio stream (always
            ``False`` under the OpenCV backend).
        codec: Short video codec identifier (e.g., ``"h264"``).
        size: Raw container byte size.
    """

    duration: float
    width: int
    height: int
    fps: float
    frame_count: int
    has_audio: bool
    codec: str
    size: int


@dataclass(frozen=True)
class VideoFrame:
    """One sampled video frame encoded for model consumption.

    Attributes:
        timestamp: Frame presentation timestamp in seconds.
        data: Encoded JPEG frame bytes.
        mime: Output MIME type (``"image/jpeg"``).
        width: Encoded frame width in pixels.
        height: Encoded frame height in pixels.
    """

    timestamp: float
    data: bytes
    mime: str
    width: int
    height: int


def _load_backend() -> str:
    """Return ``'av'`` if PyAV is importable, else ``'cv2'`` if OpenCV is importable.

    Returns:
        Backend name (``"av"`` or ``"cv2"``).

    Raises:
        RuntimeError: If neither ``av`` nor ``cv2`` is installed.
    """
    try:
        import av  # noqa: F401

        return "av"
    except ImportError:
        pass
    try:
        import cv2  # noqa: F401

        return "cv2"
    except ImportError:
        pass
    raise RuntimeError(_INSTALL_HINT)


def _encode_pil_frame(pil_img: Any, max_edge: int) -> tuple[bytes, int, int]:
    """Resize a PIL RGB frame to ``max_edge`` and encode as JPEG bytes.

    Args:
        pil_img: Decoded ``PIL.Image.Image`` video frame.
        max_edge: Maximum longest-side pixel dimension.

    Returns:
        Three-tuple ``(jpeg_bytes, width, height)``.
    """
    from PIL import Image

    w, h = pil_img.size
    if max(w, h) > max_edge:
        scale = max_edge / float(max(w, h))
        pil_img = pil_img.resize(
            (max(1, round(w * scale)), max(1, round(h * scale))),
            Image.Resampling.LANCZOS,
        )
        w, h = pil_img.size
    buf = io.BytesIO()
    if pil_img.mode != "RGB":
        pil_img = pil_img.convert("RGB")
    pil_img.save(buf, format="JPEG", quality=85, optimize=True)
    return buf.getvalue(), w, h


def _encode_rgb_array(rgb: Any, max_edge: int) -> tuple[bytes, int, int]:
    """Resize an RGB numpy array frame and encode as JPEG via Pillow or OpenCV.

    Args:
        rgb: ``(H, W, 3)`` uint8 RGB frame array.
        max_edge: Maximum longest-side pixel dimension.

    Returns:
        Three-tuple ``(jpeg_bytes, width, height)``.

    Raises:
        ValueError: If OpenCV JPEG encoding fails.
    """
    try:
        from PIL import Image

        return _encode_pil_frame(Image.fromarray(rgb), max_edge)
    except ImportError:
        import cv2

        h, w = rgb.shape[:2]
        bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        if max(w, h) > max_edge:
            scale = max_edge / float(max(w, h))
            w, h = max(1, round(w * scale)), max(1, round(h * scale))
            bgr = cv2.resize(bgr, (w, h), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        if not ok:
            raise ValueError("failed to encode video frame as JPEG")
        return bytes(buf), w, h


def _encode_av_frame(frame: Any, max_edge: int) -> tuple[bytes, int, int]:
    """Encode a PyAV ``VideoFrame`` to resized JPEG bytes via Pillow or OpenCV.

    Args:
        frame: Decoded PyAV video frame object.
        max_edge: Maximum longest-side pixel dimension.

    Returns:
        Three-tuple ``(jpeg_bytes, width, height)``.
    """
    try:
        return _encode_pil_frame(frame.to_image(), max_edge)
    except ImportError:
        return _encode_rgb_array(frame.to_ndarray(format="rgb24"), max_edge)


def _compute_targets(
    duration: float,
    start: float,
    end: float | None,
    num_frames: int,
    fps: float | None,
    max_frames: int,
) -> tuple[float, float, list[float]]:
    """Compute sorted target timestamps inside ``[start, end]``.

    Args:
        duration: Probed video duration in seconds (``0.0`` if unknown).
        start: Inclusive window start time in seconds.
        end: Optional inclusive window end time in seconds; defaults to
            ``duration``.
        num_frames: Requested frame count when ``fps`` is ``None``.
        fps: Optional sampling rate in frames per second overriding
            ``num_frames``.
        max_frames: Hard upper bound on the number of target timestamps.

    Returns:
        Three-tuple ``(start, effective_end, target_timestamps)``.

    Raises:
        ValueError: If any numeric parameter is out of range or non-finite.
    """
    if isinstance(start, bool) or not isinstance(start, (int, float)) or start < 0 or not math.isfinite(start):
        raise ValueError(f"start must be >= 0, got {start!r}")
    if end is not None and (isinstance(end, bool) or not isinstance(end, (int, float))):
        raise ValueError(f"end must be a number >= 0, got {end!r}")
    if isinstance(max_frames, bool) or not isinstance(max_frames, int) or max_frames < 1:
        raise ValueError(f"max_frames must be >= 1, got {max_frames!r}")
    effective_end = duration if end is None else float(end)
    if not math.isfinite(effective_end) or effective_end < 0:
        raise ValueError(f"end must be >= 0, got {end!r}")
    if duration > 0:
        if start > duration:
            raise ValueError(f"start ({start:.2f}s) exceeds video duration ({duration:.2f}s)")
        effective_end = min(effective_end, duration)
    if end is not None and effective_end < start:
        raise ValueError(f"end ({effective_end:.2f}s) must be >= start ({start:.2f}s)")

    span = max(0.0, effective_end - start)
    if fps is not None:
        if isinstance(fps, bool) or not isinstance(fps, (int, float)) or fps <= 0 or not math.isfinite(fps):
            raise ValueError(f"fps must be > 0, got {fps!r}")
        count = max(1, min(max_frames, int(math.floor(span * fps)) + 1))
    else:
        if isinstance(num_frames, bool) or not isinstance(num_frames, int) or num_frames < 1:
            raise ValueError(f"num_frames must be >= 1, got {num_frames!r}")
        count = min(max_frames, num_frames)

    if count == 1 or span <= 1e-6:
        return start, effective_end, [start]
    # Sample evenly across [start, effective_end), nudging the final point slightly
    # inside the end boundary so seeking doesn't overshoot EOF.
    inset = min(0.05, span * 0.01) if duration > 0 and effective_end >= duration - 1e-3 else 0.0
    last = max(start, effective_end - inset)
    step = (last - start) / float(count - 1)
    return start, effective_end, [start + i * step for i in range(count)]


def _av_open(source: Path | bytes) -> tuple[Any, int]:
    """Open a PyAV container from a filesystem ``Path`` or in-memory ``bytes``.

    Args:
        source: Path to a video file on disk or raw video container bytes.

    Returns:
        Two-tuple ``(container, byte_size)``.

    Raises:
        ValueError: If ``source`` is empty.
    """
    import av

    if isinstance(source, bytes):
        if not source:
            raise ValueError("video data is empty")
        return av.open(io.BytesIO(source)), len(source)
    path = Path(source)
    size = path.stat().st_size
    if size == 0:
        raise ValueError(f"video file is empty: {path}")
    return av.open(str(path)), size


def _av_meta(container: Any, size: int) -> tuple[Any, VideoMeta]:
    """Inspect video stream metadata from an open PyAV container.

    Args:
        container: Open PyAV input container.
        size: Raw video payload length in bytes.

    Returns:
        Two-tuple ``(video_stream, VideoMeta)``.

    Raises:
        ValueError: If ``container`` contains no video stream.
    """
    if not container.streams.video:
        raise ValueError("file contains no video stream")
    stream = container.streams.video[0]
    raw_fps = float(stream.average_rate or stream.guessed_rate or 0.0)
    fps_val = raw_fps if math.isfinite(raw_fps) and raw_fps > 0 else 0.0
    duration = 0.0
    if stream.duration is not None and stream.time_base is not None:
        duration = float(stream.duration * stream.time_base)
    elif container.duration is not None:
        duration = float(container.duration) / 1_000_000.0
    frame_count = int(stream.frames or 0)
    if duration <= 0 and frame_count > 0 and fps_val > 0:
        duration = frame_count / fps_val
    if frame_count <= 0 and duration > 0 and fps_val > 0:
        frame_count = max(1, round(duration * fps_val))
    meta = VideoMeta(
        duration=max(0.0, duration),
        width=int(stream.width or 0),
        height=int(stream.height or 0),
        fps=fps_val,
        frame_count=frame_count,
        has_audio=bool(container.streams.audio),
        codec=stream.codec_context.name if stream.codec_context else "",
        size=size,
    )
    return stream, meta


def _inspect_av(source: Path | bytes) -> VideoMeta:
    """Probe video metadata using PyAV.

    Args:
        source: Path to a video file or raw container bytes.

    Returns:
        Probed ``VideoMeta`` record.

    Raises:
        ValueError: If the video is empty, unreadable, or lacks a video stream.
    """
    try:
        container, size = _av_open(source)
    except ValueError:
        raise
    except Exception as error:
        raise ValueError(f"failed to open video: {error}") from error
    with container:
        try:
            _, meta = _av_meta(container, size)
        except ValueError:
            raise
        except Exception as error:
            raise ValueError(f"failed to inspect video: {error}") from error
        return meta


def _extract_av(
    source: Path | bytes,
    *,
    start: float,
    end: float | None,
    num_frames: int,
    fps: float | None,
    max_frames: int,
    max_edge: int,
) -> tuple[VideoMeta, list[VideoFrame]]:
    """Extract timestamped JPEG frames using PyAV.

    Args:
        source: Path to a video file or raw container bytes.
        start: Inclusive window start time in seconds.
        end: Optional window end time in seconds.
        num_frames: Desired number of frames when ``fps`` is ``None``.
        fps: Optional sampling frame rate overriding ``num_frames``.
        max_frames: Hard cap on returned frames.
        max_edge: Longest-side pixel cap applied to each encoded frame.

    Returns:
        Two-tuple ``(VideoMeta, frames)`` ordered by ascending timestamp.

    Raises:
        ValueError: If the video cannot be opened or yields no decodable frames.
    """
    try:
        container, size = _av_open(source)
    except ValueError:
        raise
    except Exception as error:
        raise ValueError(f"failed to open video: {error}") from error

    try:
        with container:
            stream, meta = _av_meta(container, size)
            _, _, targets = _compute_targets(
                meta.duration, start, end, num_frames, fps, max_frames
            )

            # For short videos (<= 30s or unknown duration) a single sequential pass is
            # both fast and avoids keyframe-seek edge cases; for longer videos, seek per target.
            frames: list[VideoFrame] = []
            seen_pts: set[int] = set()
            tb = float(stream.time_base) if stream.time_base else 0.0

            def frame_ts(frame: Any, idx: int) -> float:
                """Return presentation timestamp in seconds for a decoded frame."""
                if frame.pts is not None and tb > 0:
                    return float(frame.pts * tb)
                if meta.fps > 0:
                    return idx / meta.fps
                return 0.0

            def record(frame: Any, ts: float) -> None:
                """Deduplicate by PTS and append a resized JPEG ``VideoFrame``."""
                key = int(frame.pts) if frame.pts is not None else round(ts * 1000)
                if key in seen_pts:
                    return
                seen_pts.add(key)
                data, w, h = _encode_av_frame(frame, max_edge)
                frames.append(VideoFrame(ts, data, "image/jpeg", w, h))

            if 0.0 < meta.duration <= 30.0:
                # Single O(1)-memory sequential pass matching sorted target timestamps
                # against at most the previous and current decoded frames.
                target_idx = 0
                prev_frame: Any = None
                prev_ts = 0.0
                any_decoded = False
                for idx, frame in enumerate(container.decode(video=0)):
                    any_decoded = True
                    ts = frame_ts(frame, idx)
                    while target_idx < len(targets) and ts >= targets[target_idx]:
                        target = targets[target_idx]
                        if prev_frame is not None and abs(prev_ts - target) <= abs(ts - target):
                            record(prev_frame, prev_ts)
                        else:
                            record(frame, ts)
                        target_idx += 1
                    prev_frame, prev_ts = frame, ts
                    if target_idx >= len(targets):
                        break
                if not any_decoded:
                    raise ValueError("video contains no decodable frames")
                if target_idx < len(targets) and prev_frame is not None:
                    record(prev_frame, prev_ts)
            elif meta.duration <= 0.0:
                # Unknown duration: decode once to establish duration and select closest frames.
                decoded: list[tuple[float, Any]] = []
                for idx, frame in enumerate(container.decode(video=0)):
                    decoded.append((frame_ts(frame, idx), frame))
                if not decoded:
                    raise ValueError("video contains no decodable frames")
                est_duration = max(decoded[-1][0], len(decoded) / (meta.fps or 1.0))
                meta = VideoMeta(
                    duration=est_duration,
                    width=meta.width or decoded[0][1].width,
                    height=meta.height or decoded[0][1].height,
                    fps=meta.fps,
                    frame_count=max(meta.frame_count, len(decoded)),
                    has_audio=meta.has_audio,
                    codec=meta.codec,
                    size=meta.size,
                )
                _, _, targets = _compute_targets(
                    meta.duration, start, end, num_frames, fps, max_frames
                )
                for target in targets:
                    best_ts, best_frame = min(decoded, key=lambda item: abs(item[0] - target))
                    record(best_frame, best_ts)
            else:
                for target in targets:
                    try:
                        # Seek to nearest keyframe at or before target (in AV_TIME_BASE microseconds).
                        container.seek(max(0, int(target * 1_000_000)), backward=True, any_frame=False)
                    except Exception:
                        try:
                            container.seek(0)
                        except Exception:
                            pass
                    chosen_frame = None
                    chosen_ts = target
                    prev_frame = None
                    prev_ts = 0.0
                    for frame in container.decode(video=0):
                        if frame.pts is not None and tb > 0:
                            ts = float(frame.pts * tb)
                        else:
                            # Missing PTS after seek: keep the first decoded frame instead
                            # of scanning the rest of the stream from timestamp 0.
                            chosen_frame, chosen_ts = frame, target
                            break
                        if ts >= target - 1e-3:
                            if prev_frame is not None and abs(prev_ts - target) < abs(ts - target):
                                chosen_frame, chosen_ts = prev_frame, prev_ts
                            else:
                                chosen_frame, chosen_ts = frame, ts
                            break
                        prev_frame, prev_ts = frame, ts
                        chosen_frame, chosen_ts = frame, ts
                    if chosen_frame is not None:
                        record(chosen_frame, chosen_ts)

            if not frames:
                raise ValueError("could not decode any frames from video")
            return meta, frames
    except ValueError:
        raise
    except Exception as error:
        raise ValueError(f"failed to decode video: {error}") from error


def _cv2_source_path(source: Path | bytes) -> tuple[str, int, str | None]:
    """Materialize ``source`` as a filesystem path suitable for ``cv2.VideoCapture``.

    OpenCV cannot decode directly from an in-memory buffer, so raw ``bytes``
    are written to a temporary file that the caller must unlink in ``finally``.

    Args:
        source: Path to a video file or raw container bytes.

    Returns:
        Three-tuple ``(file_path, byte_size, temp_path_to_unlink)``.

    Raises:
        ValueError: If ``source`` is empty.
    """
    if isinstance(source, bytes):
        if not source:
            raise ValueError("video data is empty")
        fd, tmp = tempfile.mkstemp(prefix="agert-vid-", suffix=".mp4")
        try:
            try:
                view = memoryview(source)
                while view:
                    view = view[os.write(fd, view) :]
            finally:
                os.close(fd)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        return tmp, len(source), tmp
    path = Path(source)
    try:
        size = path.stat().st_size
    except OSError as error:
        raise ValueError(f"failed to open video: {error}") from error
    if size == 0:
        raise ValueError(f"video file is empty: {path}")
    return str(path), size, None


def _inspect_cv2(source: Path | bytes) -> VideoMeta:
    """Probe video metadata using OpenCV.

    Args:
        source: Path to a video file or raw container bytes.

    Returns:
        Probed ``VideoMeta`` record (``has_audio`` is always ``False`` under
        OpenCV).

    Raises:
        ValueError: If OpenCV cannot open ``source``.
    """
    import cv2

    file_path, size, tmp = _cv2_source_path(source)
    try:
        cap = cv2.VideoCapture(file_path)
        if not cap.isOpened():
            raise ValueError("failed to open video with OpenCV")
        try:
            raw_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            fps = raw_fps if math.isfinite(raw_fps) and raw_fps > 0 else 0.0
            raw_count = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
            frame_count = int(raw_count) if math.isfinite(raw_count) and raw_count > 0 else 0
            width = max(0, int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0))
            height = max(0, int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0))
            duration = frame_count / fps if fps > 0 and frame_count > 0 else 0.0
            # Unpack the little-endian 32-bit FOURCC integer into a 4-character codec tag.
            fourcc = int(cap.get(cv2.CAP_PROP_FOURCC) or 0)
            codec = "".join(chr((fourcc >> (8 * i)) & 0xFF) for i in range(4)).strip("\x00 ")
            return VideoMeta(
                duration=duration,
                width=width,
                height=height,
                fps=fps,
                frame_count=frame_count,
                has_audio=False,
                codec=codec,
                size=size,
            )
        finally:
            cap.release()
    finally:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def _extract_cv2(
    source: Path | bytes,
    *,
    start: float,
    end: float | None,
    num_frames: int,
    fps: float | None,
    max_frames: int,
    max_edge: int,
) -> tuple[VideoMeta, list[VideoFrame]]:
    """Extract timestamped JPEG frames using OpenCV.

    Args:
        source: Path to a video file or raw container bytes.
        start: Inclusive window start time in seconds.
        end: Optional window end time in seconds.
        num_frames: Desired number of frames when ``fps`` is ``None``.
        fps: Optional sampling frame rate overriding ``num_frames``.
        max_frames: Hard cap on returned frames.
        max_edge: Longest-side pixel cap applied to each encoded frame.

    Returns:
        Two-tuple ``(VideoMeta, frames)`` ordered by ascending timestamp.

    Raises:
        ValueError: If OpenCV cannot open ``source`` or decode any frames.
    """
    import cv2

    file_path, size, tmp = _cv2_source_path(source)
    try:
        cap = cv2.VideoCapture(file_path)
        if not cap.isOpened():
            raise ValueError("failed to open video with OpenCV")
        try:
            raw_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            vid_fps = raw_fps if math.isfinite(raw_fps) and raw_fps > 0 else 0.0
            raw_count = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
            frame_count = int(raw_count) if math.isfinite(raw_count) and raw_count > 0 else 0
            width = max(0, int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0))
            height = max(0, int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0))
            duration = frame_count / vid_fps if vid_fps > 0 and frame_count > 0 else 0.0
            # Unpack the little-endian 32-bit FOURCC integer into a 4-character codec tag.
            fourcc = int(cap.get(cv2.CAP_PROP_FOURCC) or 0)
            codec = "".join(chr((fourcc >> (8 * i)) & 0xFF) for i in range(4)).strip("\x00 ")
            meta = VideoMeta(
                duration=duration,
                width=width,
                height=height,
                fps=vid_fps,
                frame_count=frame_count,
                has_audio=False,
                codec=codec,
                size=size,
            )
            frames: list[VideoFrame] = []
            if duration <= 0.0:
                # Header lacks frame count / duration (e.g. streamed WebM/MKV): scan once.
                _compute_targets(0.0, start, end, num_frames, fps, max_frames)
                decoded: list[tuple[float, int, Any]] = []
                idx = 0
                while True:
                    ok, bgr = cap.read()
                    if not ok or bgr is None:
                        break
                    ms = float(cap.get(cv2.CAP_PROP_POS_MSEC) or 0.0)
                    ts = ms / 1000.0 if math.isfinite(ms) and ms > 0 else (idx / vid_fps if vid_fps > 0 else 0.0)
                    decoded.append((ts, idx, bgr))
                    idx += 1
                if not decoded:
                    raise ValueError("video contains no decodable frames")
                est_duration = max(decoded[-1][0], len(decoded) / (vid_fps or 1.0))
                h0, w0 = decoded[0][2].shape[:2]
                meta = VideoMeta(
                    duration=est_duration,
                    width=width or w0,
                    height=height or h0,
                    fps=vid_fps,
                    frame_count=max(frame_count, len(decoded)),
                    has_audio=False,
                    codec=codec,
                    size=size,
                )
                _, _, targets = _compute_targets(
                    meta.duration, start, end, num_frames, fps, max_frames
                )
                seen_seq: set[int] = set()
                for target in targets:
                    best_ts, best_idx, best_bgr = min(decoded, key=lambda item: abs(item[0] - target))
                    if best_idx in seen_seq:
                        continue
                    seen_seq.add(best_idx)
                    rgb = cv2.cvtColor(best_bgr, cv2.COLOR_BGR2RGB)
                    data, out_w, out_h = _encode_rgb_array(rgb, max_edge)
                    frames.append(VideoFrame(best_ts, data, "image/jpeg", out_w, out_h))
            else:
                _, _, targets = _compute_targets(
                    duration, start, end, num_frames, fps, max_frames
                )
                seen_idx: set[int] = set()
                for target in targets:
                    if vid_fps > 0:
                        idx = max(0, round(target * vid_fps))
                        if frame_count > 0:
                            idx = min(frame_count - 1, idx)
                        if idx in seen_idx:
                            continue
                        seen_idx.add(idx)
                        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
                    else:
                        cap.set(cv2.CAP_PROP_POS_MSEC, target * 1000.0)
                    ok, bgr = cap.read()
                    if not ok or bgr is None:
                        continue
                    actual_ms = float(cap.get(cv2.CAP_PROP_POS_MSEC) or 0.0)
                    ts = actual_ms / 1000.0 if actual_ms > 0 else target
                    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                    data, out_w, out_h = _encode_rgb_array(rgb, max_edge)
                    frames.append(VideoFrame(ts, data, "image/jpeg", out_w, out_h))
            if not frames:
                raise ValueError("could not decode any frames from video")
            return meta, frames
        finally:
            cap.release()
    finally:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def inspect_video(source: Path | bytes, *, backend: str | None = None) -> VideoMeta:
    """Inspect duration, resolution, FPS, and stream metadata of a video.

    Uses PyAV (``av``) by default and falls back to OpenCV (``cv2``).

    Args:
        source: Filesystem ``Path`` or raw video container ``bytes``.
        backend: Optional explicit backend override (``"av"`` or ``"cv2"``).

    Returns:
        Probed ``VideoMeta`` record.

    Raises:
        ValueError: If ``backend`` is unknown or ``source`` cannot be opened.
        RuntimeError: If no video decoding backend is installed.
    """
    chosen = backend or _load_backend()
    if chosen == "av":
        return _inspect_av(source)
    if chosen == "cv2":
        return _inspect_cv2(source)
    raise ValueError(f"unknown video backend: {chosen!r}")


def extract_video_frames(
    source: Path | bytes,
    *,
    start: float = 0.0,
    end: float | None = None,
    num_frames: int = 8,
    fps: float | None = None,
    max_frames: int = 24,
    max_edge: int = 1280,
    backend: str | None = None,
) -> tuple[VideoMeta, list[VideoFrame]]:
    """Sample timestamped JPEG frames across ``[start, end]`` of a video.

    Uses PyAV (``av``) when installed, falling back to OpenCV (``cv2``).
    Audio transcription and subtitle extraction are intentionally omitted.

    Args:
        source: Filesystem ``Path`` or raw video container ``bytes``.
        start: Inclusive window start time in seconds.
        end: Optional window end time in seconds; defaults to video duration.
        num_frames: Number of evenly spaced frames when ``fps`` is ``None``.
        fps: Optional sampling rate in frames per second.
        max_frames: Upper bound on the number of sampled frames returned.
        max_edge: Longest-side pixel cap applied to each encoded frame.
        backend: Optional explicit backend override (``"av"`` or ``"cv2"``).

    Returns:
        Two-tuple ``(VideoMeta, frames)`` ordered by ascending timestamp.

    Raises:
        ValueError: If parameters are invalid, ``backend`` is unknown, or no
            frames can be decoded.
        RuntimeError: If no video decoding backend is installed.
    """
    if isinstance(max_edge, bool) or not isinstance(max_edge, int) or max_edge < 1:
        raise ValueError(f"max_edge must be >= 1, got {max_edge!r}")
    chosen = backend or _load_backend()
    if chosen == "av":
        return _extract_av(
            source,
            start=start,
            end=end,
            num_frames=num_frames,
            fps=fps,
            max_frames=max_frames,
            max_edge=max_edge,
        )
    if chosen == "cv2":
        return _extract_cv2(
            source,
            start=start,
            end=end,
            num_frames=num_frames,
            fps=fps,
            max_frames=max_frames,
            max_edge=max_edge,
        )
    raise ValueError(f"unknown video backend: {chosen!r}")
