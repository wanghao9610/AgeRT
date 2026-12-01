"""Document parsing for PDF, Office (docx/pptx/xlsx), and plain-text files.

All third-party document parsers are imported lazily so the core runtime stays
dependency-free and reports clear installation instructions when an optional
dependency group (``agert[docs]`` / ``agert[media]``) is missing.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from agert.utils.text.markdown import markdown_table

from .images import _encode_pil
from .mime import EXT_TO_MIME, detect_mime, is_document_suffix

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

# Shared installation hint appended when an optional document parser is missing.
_DOCS_HINT = "Install with: pip install 'agert[docs]'"
# Virtual pagination sizes for formats without native page boundaries.
_DOCX_PAGE_CHARS: int = 3500
_XLSX_PAGE_ROWS: int = 50
_TEXT_PAGE_LINES: int = 100


@dataclass(frozen=True)
class DocumentUnit:
    """One logical unit (page, slide, section, or sheet) of a parsed document.

    Attributes:
        index: 1-based sequential unit number within the parsed document.
        label: Human-readable heading (e.g., ``"Page 1"``, ``"Slide 3"``).
        text: Extracted plain or Markdown-formatted body text for this unit.
    """

    index: int
    label: str
    text: str


@dataclass(frozen=True)
class ParsedDocument:
    """Structured text and outline extracted from a PDF, Office, or text file.

    Attributes:
        format: Short lowercase format tag (``"pdf"``, ``"docx"``, ``"pptx"``,
            ``"xlsx"``, or ``"text"``).
        name: Display filename of the source document.
        units: Ordered tuple of paginated ``DocumentUnit`` slices.
        outline: Optional table-of-contents, heading, slide, or worksheet summary.
    """

    format: str
    name: str
    units: tuple[DocumentUnit, ...]
    outline: tuple[str, ...] = field(default_factory=tuple)

    @property
    def total_chars(self) -> int:
        """Return total character count across all extracted document units."""
        return sum(len(unit.text) for unit in self.units)


def _extract_pdf_pypdf(data: bytes, name: str) -> ParsedDocument:
    """Extract PDF text and outline using ``pypdf``.

    Args:
        data: Raw PDF file bytes.
        name: Display filename included in error messages and metadata.

    Returns:
        ``ParsedDocument`` with one ``DocumentUnit`` per page.

    Raises:
        ValueError: If the PDF is unreadable or password-encrypted.
    """
    import pypdf

    try:
        reader = pypdf.PdfReader(io.BytesIO(data))
    except Exception as error:
        raise ValueError(f"failed to read PDF {name!r}: {error}") from error
    if reader.is_encrypted:
        # Attempt empty-password unlock to support owner-locked PDFs that allow reading.
        unlocked = False
        if hasattr(reader, "decrypt"):
            try:
                unlocked = bool(reader.decrypt(""))
            except Exception:
                unlocked = False
        if not unlocked:
            try:
                import pypdfium2  # noqa: F401
            except ImportError:
                pass
            else:
                return _extract_pdf_pypdfium2(data, name)
            raise ValueError(f"PDF {name!r} is encrypted and cannot be read")

    outline: list[str] = []

    def walk_outline(items: Any, depth: int = 0) -> None:
        """Recursively flatten nested ``pypdf`` bookmark entries into Markdown bullets."""
        for item in items:
            if isinstance(item, list):
                walk_outline(item, depth + 1)
                continue
            title = getattr(item, "title", None)
            if not title and isinstance(item, dict):
                title = item.get("/Title") or item.get("title")
            if not title:
                continue
            page_str = ""
            try:
                page_idx = reader.get_destination_page_number(item)
                if isinstance(page_idx, int) and page_idx >= 0:
                    page_str = f" (p. {page_idx + 1})"
            except Exception:
                pass
            outline.append(f"{'  ' * depth}- {str(title).strip()}{page_str}")

    try:
        if reader.outline:
            walk_outline(reader.outline)
    except Exception:
        pass

    units: list[DocumentUnit] = []
    for idx, page in enumerate(reader.pages, start=1):
        try:
            text = (page.extract_text() or "").strip()
        except Exception:
            text = ""
        units.append(DocumentUnit(index=idx, label=f"Page {idx}", text=text))
    return ParsedDocument(format="pdf", name=name, units=tuple(units), outline=tuple(outline))


def _extract_pdf_pypdfium2(data: bytes, name: str) -> ParsedDocument:
    """Extract PDF text and bookmarks using ``pypdfium2`` as a fallback when ``pypdf`` is absent.

    Args:
        data: Raw PDF file bytes.
        name: Display filename included in error messages and metadata.

    Returns:
        ``ParsedDocument`` with one ``DocumentUnit`` per page.

    Raises:
        ValueError: If the PDF is unreadable or password-encrypted.
    """
    import pypdfium2 as pdfium

    try:
        doc = pdfium.PdfDocument(data)
    except Exception as error:
        msg = str(error).lower()
        if "password" in msg or "encrypt" in msg:
            raise ValueError(f"PDF {name!r} is encrypted and cannot be read") from error
        raise ValueError(f"failed to read PDF {name!r}: {error}") from error

    try:
        outline: list[str] = []
        try:
            for item in doc.get_toc():
                title = getattr(item, "title", "").strip()
                if not title:
                    continue
                level = max(0, int(getattr(item, "level", 0) or 0))
                page_idx = getattr(item, "page_index", None)
                page_str = f" (p. {page_idx + 1})" if isinstance(page_idx, int) and page_idx >= 0 else ""
                outline.append(f"{'  ' * level}- {title}{page_str}")
        except Exception:
            pass

        units: list[DocumentUnit] = []
        for idx in range(len(doc)):
            page = doc[idx]
            try:
                textpage = page.get_textpage()
                try:
                    text = (textpage.get_text_range() or "").strip()
                finally:
                    textpage.close()
            finally:
                page.close()
            units.append(DocumentUnit(index=idx + 1, label=f"Page {idx + 1}", text=text))
        return ParsedDocument(format="pdf", name=name, units=tuple(units), outline=tuple(outline))
    finally:
        doc.close()


def _extract_pdf(data: bytes, name: str) -> ParsedDocument:
    """Extract PDF text/outline using ``pypdf`` primarily, or ``pypdfium2`` if present.

    Args:
        data: Raw PDF file bytes.
        name: Display filename for diagnostics and metadata.

    Returns:
        Parsed PDF document with per-page ``DocumentUnit`` entries.

    Raises:
        RuntimeError: If neither ``pypdf`` nor ``pypdfium2`` is installed.
        ValueError: If the PDF is malformed or encrypted.
    """
    try:
        import pypdf  # noqa: F401

        return _extract_pdf_pypdf(data, name)
    except ImportError:
        pass
    try:
        import pypdfium2  # noqa: F401

        return _extract_pdf_pypdfium2(data, name)
    except ImportError as error:
        raise RuntimeError(
            f"PDF text extraction requires 'pypdf' or 'pypdfium2'. {_DOCS_HINT}"
        ) from error


def render_pdf_pages(
    data: bytes,
    pages: Sequence[int],
    *,
    dpi: int = 150,
    max_edge: int = 2048,
) -> list[tuple[int, bytes, str, tuple[int, int]]]:
    """Render 1-based PDF page numbers to PNG/JPEG images using ``pypdfium2``.

    Args:
        data: Raw PDF bytes.
        pages: Ordered 1-based page numbers to render.
        dpi: Render DPI (clamped between 72 and 300).
        max_edge: Longest-side pixel cap applied to each rendered page.

    Returns:
        List of ``(page_number, image_bytes, mime, (width, height))`` tuples.

    Raises:
        RuntimeError: If ``pypdfium2`` or ``Pillow`` is not installed.
        ValueError: If parameters or page numbers are invalid or the PDF cannot
            be opened.
    """
    try:
        import pypdfium2 as pdfium
    except ImportError as error:
        raise RuntimeError(
            f"Rendering PDF pages as images requires 'pypdfium2'. {_DOCS_HINT}"
        ) from error
    try:
        from PIL import Image
    except ImportError as error:
        raise RuntimeError(
            "Rendering PDF pages as images requires 'Pillow'. Install with: pip install 'agert[media]'"
        ) from error

    if not data:
        raise ValueError("PDF data is empty")
    if isinstance(dpi, bool) or not isinstance(dpi, int) or dpi < 72 or dpi > 300:
        raise ValueError(f"dpi must be between 72 and 300, got {dpi}")
    if isinstance(max_edge, bool) or not isinstance(max_edge, int) or max_edge < 1:
        raise ValueError(f"max_edge must be >= 1, got {max_edge}")
    if not pages:
        raise ValueError("pages must not be empty")
    try:
        doc = pdfium.PdfDocument(data)
    except Exception as error:
        msg = str(error).lower()
        if "password" in msg or "encrypt" in msg:
            raise ValueError("PDF is encrypted and cannot be rendered") from error
        raise ValueError(f"failed to open PDF for rendering: {error}") from error

    try:
        total = len(doc)
        if total == 0:
            raise ValueError("PDF has 0 pages")
        scale = dpi / 72.0
        rendered: list[tuple[int, bytes, str, tuple[int, int]]] = []
        for page_no in pages:
            if isinstance(page_no, bool) or not isinstance(page_no, int) or page_no < 1 or page_no > total:
                raise ValueError(f"page {page_no} is out of range (1..{total})")
            page = doc[page_no - 1]
            try:
                bitmap = page.render(scale=scale)
                try:
                    pil_img = bitmap.to_pil()
                finally:
                    bitmap.close()
            finally:
                page.close()
            w, h = pil_img.size
            longest = max(w, h)
            if longest > max_edge:
                factor = max_edge / float(longest)
                pil_img = pil_img.resize(
                    (max(1, round(w * factor)), max(1, round(h * factor))),
                    Image.Resampling.LANCZOS,
                )
                w, h = pil_img.size
            preferred = "image/png" if w * h <= 1_000_000 else "image/jpeg"
            img_bytes, out_mime = _encode_pil(pil_img, preferred_mime=preferred)
            rendered.append((page_no, img_bytes, out_mime, (w, h)))
        return rendered
    finally:
        doc.close()


def _extract_docx(data: bytes, name: str) -> ParsedDocument:
    """Extract headings, paragraphs, and tables in reading order from a ``.docx`` file.

    Args:
        data: Raw ``.docx`` file bytes.
        name: Display filename for diagnostics and metadata.

    Returns:
        ``ParsedDocument`` chunked into virtual sections of roughly
        ``_DOCX_PAGE_CHARS`` characters.

    Raises:
        RuntimeError: If ``python-docx`` is not installed.
        ValueError: If the archive cannot be parsed as a valid DOCX document.
    """
    try:
        import docx
        from docx.oxml.table import CT_Tbl
        from docx.oxml.text.paragraph import CT_P
        from docx.table import Table
        from docx.text.paragraph import Paragraph
    except ImportError as error:
        raise RuntimeError(
            f"Reading .docx files requires 'python-docx'. {_DOCS_HINT}"
        ) from error

    try:
        doc = docx.Document(io.BytesIO(data))
    except Exception as error:
        raise ValueError(f"failed to read DOCX {name!r}: {error}") from error

    def _walk_body(elem: Any) -> Iterator[Any]:
        """Yield top-level paragraphs and tables in XML document order."""
        for child in elem.iterchildren():
            if isinstance(child, (CT_P, CT_Tbl)):
                yield child
            elif hasattr(child, "iterchildren"):
                # Descend into content controls (<w:sdt>) while keeping CT_P/CT_Tbl intact.
                yield from _walk_body(child)

    blocks: list[str] = []
    outline: list[str] = []
    for child in _walk_body(doc.element.body):
        if isinstance(child, CT_P):
            para = Paragraph(child, doc)
            text = para.text.strip()
            if not text:
                continue
            style_name = (para.style.name or "") if para.style is not None else ""
            low = style_name.lower()
            if low.startswith("heading"):
                rest = low[len("heading") :].strip()
                level = int(rest) if rest.isdigit() else 1
                level = max(1, min(6, level))
                blocks.append(f"{'#' * level} {text}")
                outline.append(f"{'  ' * (level - 1)}- {text}")
            else:
                blocks.append(text)
        elif isinstance(child, CT_Tbl):
            table = Table(child, doc)
            rows = []
            for row in table.rows:
                row_vals: list[str] = []
                prev_tc = None
                for cell in row.cells:
                    # Horizontally merged cells share the same underlying _tc XML element;
                    # blank duplicates so Markdown columns stay aligned without repeating text.
                    tc = getattr(cell, "_tc", None)
                    if tc is not None and tc is prev_tc:
                        row_vals.append("")
                    else:
                        row_vals.append(cell.text.strip())
                    prev_tc = tc
                rows.append(row_vals)
            md = markdown_table(rows)
            if md:
                blocks.append(md)

    # Group blocks into virtual pages of roughly _DOCX_PAGE_CHARS for uniform pagination.
    units: list[DocumentUnit] = []
    current: list[str] = []
    current_len = 0
    for block in blocks:
        if current and current_len + len(block) + 2 > _DOCX_PAGE_CHARS:
            idx = len(units) + 1
            units.append(DocumentUnit(index=idx, label=f"Section {idx}", text="\n\n".join(current)))
            current = [block]
            current_len = len(block)
        else:
            current.append(block)
            current_len += len(block) + 2
    if current:
        idx = len(units) + 1
        units.append(DocumentUnit(index=idx, label=f"Section {idx}", text="\n\n".join(current)))
    return ParsedDocument(format="docx", name=name, units=tuple(units), outline=tuple(outline))


def _extract_pptx(data: bytes, name: str) -> ParsedDocument:
    """Extract slide text, tables, and speaker notes from a ``.pptx`` file.

    Args:
        data: Raw ``.pptx`` file bytes.
        name: Display filename for diagnostics and metadata.

    Returns:
        ``ParsedDocument`` with one ``DocumentUnit`` per slide.

    Raises:
        RuntimeError: If ``python-pptx`` is not installed.
        ValueError: If the archive cannot be parsed as a valid presentation.
    """
    try:
        from pptx import Presentation
    except ImportError as error:
        raise RuntimeError(
            f"Reading .pptx files requires 'python-pptx'. {_DOCS_HINT}"
        ) from error

    try:
        prs = Presentation(io.BytesIO(data))
    except Exception as error:
        raise ValueError(f"failed to read PPTX {name!r}: {error}") from error

    def _iter_shapes(shapes: Any) -> Iterator[Any]:
        """Recursively yield leaf shapes, flattening nested group shapes."""
        for shape in shapes:
            if hasattr(shape, "shapes"):
                yield from _iter_shapes(shape.shapes)
            else:
                yield shape

    units: list[DocumentUnit] = []
    outline: list[str] = []
    for idx, slide in enumerate(prs.slides, start=1):
        title = ""
        if slide.shapes.title is not None and slide.shapes.title.has_text_frame:
            title = slide.shapes.title.text_frame.text.strip().replace("\n", " ")
        outline.append(f"- Slide {idx}: {title}" if title else f"- Slide {idx}")

        parts: list[str] = []
        for shape in _iter_shapes(slide.shapes):
            if getattr(shape, "has_text_frame", False):
                # PowerPoint encodes soft line breaks as vertical tabs (\x0b).
                lines = [
                    p.text.replace("\x0b", "\n").strip()
                    for p in shape.text_frame.paragraphs
                    if p.text.replace("\x0b", "\n").strip()
                ]
                if lines:
                    parts.append("\n".join(lines))
            if getattr(shape, "has_table", False):
                rows = [
                    [cell.text.replace("\x0b", "\n").strip() for cell in row.cells]
                    for row in shape.table.rows
                ]
                md = markdown_table(rows)
                if md:
                    parts.append(md)
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
            notes = slide.notes_slide.notes_text_frame.text.replace("\x0b", "\n").strip()
            if notes:
                parts.append(f"[Speaker notes]\n{notes}")

        label = f"Slide {idx}: {title}" if title else f"Slide {idx}"
        units.append(DocumentUnit(index=idx, label=label, text="\n\n".join(parts)))
    return ParsedDocument(format="pptx", name=name, units=tuple(units), outline=tuple(outline))


def _extract_xlsx(
    data: bytes,
    name: str,
    *,
    sheet: str | None = None,
    rows_per_page: int = _XLSX_PAGE_ROWS,
) -> ParsedDocument:
    """Extract worksheets and row chunks from an ``.xlsx`` workbook.

    Args:
        data: Raw ``.xlsx`` file bytes.
        name: Display filename for diagnostics and metadata.
        sheet: Optional single worksheet name to extract; ``None`` reads all
            worksheets in order.
        rows_per_page: Maximum non-empty rows packed into each Markdown table
            ``DocumentUnit``.

    Returns:
        ``ParsedDocument`` containing Markdown row-chunk units and a worksheet
        dimension outline.

    Raises:
        RuntimeError: If ``openpyxl`` is not installed.
        ValueError: If the workbook cannot be opened or ``sheet`` does not exist.
    """
    try:
        import openpyxl
    except ImportError as error:
        raise RuntimeError(
            f"Reading .xlsx files requires 'openpyxl'. {_DOCS_HINT}"
        ) from error

    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as error:
        raise ValueError(f"failed to read XLSX {name!r}: {error}") from error

    try:
        sheet_names = list(wb.sheetnames)
        if sheet is not None:
            if sheet not in wb.sheetnames:
                raise ValueError(
                    f"sheet {sheet!r} not found in {name!r}; available sheets: {', '.join(sheet_names)}"
                )
            selected = [sheet]
        else:
            selected = sheet_names

        sheet_dims: dict[str, tuple[int, int]] = {}
        units: list[DocumentUnit] = []
        for sname in selected:
            ws = wb[sname]
            raw_rows: list[tuple[int, list[str]]] = []
            max_cols = 0
            for row_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
                vals = ["" if v is None else str(v) for v in row]
                while vals and vals[-1] == "":
                    vals.pop()
                if vals:
                    raw_rows.append((row_idx, vals))
                    if len(vals) > max_cols:
                        max_cols = len(vals)
            # In openpyxl read_only=True, ws.max_row/max_column can be None when the
            # worksheet XML omits <dimension/>; prefer observed non-empty bounds.
            sheet_dims[sname] = (
                raw_rows[-1][0] if raw_rows else int(ws.max_row or 0),
                max_cols or int(ws.max_column or 0),
            )
            if not raw_rows:
                idx = len(units) + 1
                units.append(DocumentUnit(index=idx, label=f"Sheet '{sname}' (empty)", text=""))
                continue
            step = max(1, rows_per_page)
            for offset in range(0, len(raw_rows), step):
                chunk = raw_rows[offset : offset + step]
                r_start, r_end = chunk[0][0], chunk[-1][0]
                table_rows = [[str(r_no), *vals] for r_no, vals in chunk]
                # Prepend a Row header so Markdown rendering keeps column alignment clear.
                width = max(len(r) for r in table_rows)
                header = ["Row", *(f"Col {i}" for i in range(1, width))]
                md = markdown_table([header, *table_rows])
                idx = len(units) + 1
                units.append(
                    DocumentUnit(
                        index=idx,
                        label=f"Sheet '{sname}' (rows {r_start}-{r_end})",
                        text=md,
                    )
                )

        outline: list[str] = []
        for sname in sheet_names:
            if sname in sheet_dims:
                rows_n, cols_n = sheet_dims[sname]
            else:
                ws = wb[sname]
                rows_n, cols_n = int(ws.max_row or 0), int(ws.max_column or 0)
            outline.append(f"- Sheet '{sname}' ({rows_n} rows x {cols_n} cols)")
        return ParsedDocument(format="xlsx", name=name, units=tuple(units), outline=tuple(outline))
    finally:
        wb.close()


def _extract_plain_text(data: bytes, name: str, encoding: str = "utf-8") -> ParsedDocument:
    """Decode a plain-text file and paginate it into fixed line-count units.

    Args:
        data: Raw text bytes decoded with ``errors="replace"``.
        name: Display filename for metadata.
        encoding: Character encoding used to decode ``data``.

    Returns:
        ``ParsedDocument`` paginated into ``_TEXT_PAGE_LINES``-line units with
        up to 50 Markdown ``#`` heading lines collected as its outline.
    """
    try:
        text = data.decode(encoding, errors="replace")
    except LookupError as error:
        raise ValueError(f"unknown text encoding: {encoding!r}") from error
    lines = text.splitlines()
    units: list[DocumentUnit] = []
    outline: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("#"):
            outline.append(stripped)
    for offset in range(0, max(1, len(lines)), _TEXT_PAGE_LINES):
        chunk = lines[offset : offset + _TEXT_PAGE_LINES]
        if not chunk and units:
            break
        start_ln = offset + 1
        end_ln = offset + len(chunk)
        idx = len(units) + 1
        units.append(
            DocumentUnit(
                index=idx,
                label=f"Lines {start_ln}-{end_ln}",
                text="\n".join(chunk),
            )
        )
    return ParsedDocument(format="text", name=name, units=tuple(units), outline=tuple(outline[:50]))


def extract_document(
    data: bytes,
    *,
    mime: str = "",
    name: str = "",
    sheet: str | None = None,
    encoding: str = "utf-8",
) -> ParsedDocument:
    """Parse PDF, Office (``.docx``/``.pptx``/``.xlsx``), or plain-text bytes.

    Args:
        data: Raw file bytes.
        mime: Optional MIME type hint.
        name: Optional display filename or path.
        sheet: Optional worksheet name when reading ``.xlsx`` workbooks.
        encoding: Fallback character encoding for plain-text documents.

    Returns:
        ``ParsedDocument`` containing structured units and outline entries.

    Raises:
        ValueError: If ``data`` is empty, represents non-document media, or
            fails format parsing.
        RuntimeError: If the required optional parser package is not installed.
    """
    if not data:
        raise ValueError(f"document {name!r} is empty")
    detected = detect_mime(data, name=name, hint=mime)
    suffix = Path(name).suffix.lower() if name else ""
    label = Path(name).name if name else "document"

    if detected == "application/pdf":
        return _extract_pdf(data, label)
    if detected == EXT_TO_MIME[".docx"]:
        return _extract_docx(data, label)
    if detected == EXT_TO_MIME[".pptx"]:
        return _extract_pptx(data, label)
    if detected == EXT_TO_MIME[".xlsx"]:
        return _extract_xlsx(data, label, sheet=sheet)
    if detected.startswith("image/") and detected != "image/svg+xml":
        raise ValueError(f"{label!r} is {detected}, not a document; use read_image instead")
    if detected.startswith("video/"):
        raise ValueError(f"{label!r} is {detected}, not a document; use read_video instead")
    if detected.startswith("audio/"):
        raise ValueError(f"{label!r} is {detected}, not a supported text document")
    if suffix == ".pdf":
        return _extract_pdf(data, label)
    if suffix == ".docx":
        return _extract_docx(data, label)
    if suffix == ".pptx":
        return _extract_pptx(data, label)
    if suffix == ".xlsx":
        return _extract_xlsx(data, label, sheet=sheet)
    return _extract_plain_text(data, label, encoding=encoding)


def extract_document_text(path: Path, encoding: str = "utf-8") -> list[tuple[str, str]]:
    """Extract ``(unit_label, text)`` pairs from a document path for indexing.

    Shared by ``LocalSearch`` when document suffixes (``.pdf``, ``.docx``,
    ``.pptx``, ``.xlsx``) are indexed.

    Args:
        path: Filesystem path to a rich document or plain-text file.
        encoding: Text encoding used for plain-text fallback decoding.

    Returns:
        List of ``(unit_label, text)`` tuples for non-empty extracted sections.
    """
    if not is_document_suffix(path.suffix):
        return [("", path.read_text(encoding=encoding))]
    parsed = extract_document(path.read_bytes(), name=path.name, encoding=encoding)
    return [(unit.label, unit.text) for unit in parsed.units if unit.text.strip()]
