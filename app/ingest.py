"""Turn any uploaded file into plain text so it can be embedded and searched."""
import base64
import csv
import shutil
from pathlib import Path

from . import config, llm, store

TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".json", ".yaml", ".yml", ".py", ".js", ".ts", ".html", ".css", ".sql", ".log"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
AUDIO_SUFFIXES = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac"}

IMAGE_PROMPT = (
    "Describe this image in detail: subjects, layout, colors, style, and any text you can read. "
    "If it is a chart or diagram, report the data and labels."
)


class UnsupportedFile(RuntimeError):
    pass


def kind_of(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return "pdf"
    if suffix in {".xlsx", ".xlsm"}:
        return "spreadsheet"
    if suffix == ".csv":
        return "spreadsheet"
    if suffix == ".pptx":
        return "slides"
    if suffix == ".docx":
        return "document"
    if suffix in IMAGE_SUFFIXES:
        return "image"
    if suffix in AUDIO_SUFFIXES:
        return "audio"
    if suffix in TEXT_SUFFIXES:
        return "text"
    raise UnsupportedFile(f"unsupported file type: {suffix or path.name}")


def _read_pdf(path: Path) -> str:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    pages = []
    for number, page in enumerate(reader.pages, start=1):
        body = (page.extract_text() or "").strip()
        pages.append(f"[page {number}]\n{body}" if body else f"[page {number}] (no extractable text)")
    return "\n\n".join(pages)


def _read_xlsx(path: Path) -> str:
    from openpyxl import load_workbook

    workbook = load_workbook(str(path), data_only=True, read_only=True)
    parts = []
    for sheet in workbook.worksheets:
        rows = []
        for row in sheet.iter_rows(values_only=True):
            if row is None or all(cell is None for cell in row):
                continue
            rows.append(" | ".join("" if cell is None else str(cell) for cell in row))
        parts.append(f"[sheet: {sheet.title}]\n" + "\n".join(rows))
    workbook.close()
    return "\n\n".join(parts)


def _read_csv(path: Path) -> str:
    with path.open(newline="", encoding="utf-8", errors="replace") as handle:
        return "\n".join(" | ".join(row) for row in csv.reader(handle))


def _read_pptx(path: Path) -> str:
    from pptx import Presentation

    presentation = Presentation(str(path))
    slides = []
    for number, slide in enumerate(presentation.slides, start=1):
        lines = [
            shape.text_frame.text.strip()
            for shape in slide.shapes
            if shape.has_text_frame and shape.text_frame.text.strip()
        ]
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame.text.strip():
            lines.append(f"(notes) {slide.notes_slide.notes_text_frame.text.strip()}")
        slides.append(f"[slide {number}]\n" + "\n".join(lines))
    return "\n\n".join(slides)


def _read_docx(path: Path) -> str:
    import docx

    document = docx.Document(str(path))
    parts = [p.text.strip() for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text.strip() for cell in row.cells))
    return "\n".join(parts)


async def _read_image(path: Path) -> str:
    encoded = base64.b64encode(path.read_bytes()).decode()
    description = await llm.describe_image(encoded, IMAGE_PROMPT)
    return f"[image: {path.name}]\n{description}"


def _read_audio(path: Path) -> str:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise UnsupportedFile(
            "audio transcription needs faster-whisper: pip install -r requirements-generative.txt"
        ) from exc
    if not shutil.which("ffmpeg"):
        raise UnsupportedFile("audio transcription needs ffmpeg on PATH")
    model = WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8")
    segments, info = model.transcribe(str(path))
    lines = [f"[audio: {path.name}, language={info.language}]"]
    lines += [f"[{seg.start:.1f}s] {seg.text.strip()}" for seg in segments]
    return "\n".join(lines)


async def extract_text(path: Path) -> tuple[str, str]:
    kind = kind_of(path)
    suffix = path.suffix.lower()
    if kind == "pdf":
        return kind, _read_pdf(path)
    if kind == "spreadsheet":
        return kind, _read_csv(path) if suffix == ".csv" else _read_xlsx(path)
    if kind == "slides":
        return kind, _read_pptx(path)
    if kind == "document":
        return kind, _read_docx(path)
    if kind == "image":
        return kind, await _read_image(path)
    if kind == "audio":
        return kind, _read_audio(path)
    return kind, path.read_text(encoding="utf-8", errors="replace")


async def ingest_file(path: Path, original_name: str | None = None) -> dict:
    name = original_name or path.name
    kind, text = await extract_text(path)
    if not text.strip():
        raise UnsupportedFile(f"no text could be extracted from {name}")
    return await store.add_document(
        name=name,
        path=str(path),
        kind=kind,
        text=text,
        meta={"chars": len(text)},
    )
