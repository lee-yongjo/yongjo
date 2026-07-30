from pathlib import Path

import pytest

from app import ingest, store


def test_chunk_text_overlaps():
    text = "a" * 2500
    chunks = store.chunk_text(text, size=1000, overlap=100)
    assert [len(c) for c in chunks] == [1000, 1000, 700]


def test_chunk_text_empty():
    assert store.chunk_text("   ") == []


def test_kind_of():
    assert ingest.kind_of(Path("a.pdf")) == "pdf"
    assert ingest.kind_of(Path("a.xlsx")) == "spreadsheet"
    assert ingest.kind_of(Path("a.csv")) == "spreadsheet"
    assert ingest.kind_of(Path("a.pptx")) == "slides"
    assert ingest.kind_of(Path("a.docx")) == "document"
    assert ingest.kind_of(Path("a.PNG")) == "image"
    assert ingest.kind_of(Path("a.mp3")) == "audio"
    assert ingest.kind_of(Path("a.md")) == "text"
    with pytest.raises(ingest.UnsupportedFile):
        ingest.kind_of(Path("a.xyz"))


@pytest.mark.asyncio
async def test_extract_xlsx(tmp_path):
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "매출"
    sheet.append(["월", "금액"])
    sheet.append(["1월", 1000])
    path = tmp_path / "sales.xlsx"
    workbook.save(path)

    kind, text = await ingest.extract_text(path)
    assert kind == "spreadsheet"
    assert "매출" in text and "1월 | 1000" in text


@pytest.mark.asyncio
async def test_extract_pptx(tmp_path):
    from pptx import Presentation

    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[1])
    slide.shapes.title.text = "분기 보고"
    slide.placeholders[1].text = "성장률 12%"
    path = tmp_path / "deck.pptx"
    presentation.save(path)

    kind, text = await ingest.extract_text(path)
    assert kind == "slides"
    assert "분기 보고" in text and "성장률 12%" in text
