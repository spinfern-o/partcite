import itertools
import time
import pytest
from backend.audit.pdf import read_pdf, PDF_CHARS
from tests.pdf_maker import make_pdf


def test_reads_lines_and_title():
    data = make_pdf([["Series 20 Caster", "SKU | 20-500 | 5 in"]], title="E Series")
    assert read_pdf(data, "https://x.com/e.pdf") == {"title": "E Series",
                                                     "lines": ["Series 20 Caster", "SKU | 20-500 | 5 in"]}


def test_title_falls_back_to_file_name():
    data = make_pdf([["Series 20 Caster", "SKU | 20-500 | 5 in"]])
    assert read_pdf(data, "https://x.com/pdfs/E-SERIES_SPEC_SHEET.pdf")["title"] == "E-SERIES_SPEC_SHEET.pdf"


def test_only_first_ten_pages():
    lines = read_pdf(make_pdf([[f"page {n}", "Swivel caster spec sheet"] for n in range(1, 13)]), "https://x.com/a.pdf")["lines"]
    assert "page 10" in lines and "page 11" not in lines


def test_char_cap_cuts_at_line():
    src = [f"Line {n:03d} " + "x" * 40 for n in range(200)]
    assert all(len(l) == 49 for l in src)
    lines = read_pdf(make_pdf([src[i:i + 40] for i in range(0, 200, 40)]), "https://x.com/a.pdf")["lines"]
    assert sum(len(l) for l in lines) <= PDF_CHARS
    assert lines == src[:len(lines)] and len(lines) == PDF_CHARS // 49


def test_no_text_layer():
    for data in (make_pdf([[]]), make_pdf([["   "]])):
        with pytest.raises(ValueError, match=r"^pdf \(no text\)$"):
            read_pdf(data, "https://x.com/scan.pdf")


def test_broken_pdf():
    with pytest.raises(ValueError, match=r"^pdf \(unreadable\)$"):
        read_pdf(b"%PDF-1.4 not really", "https://x.com/bad.pdf")


def test_deadline_before_a_page_is_unreadable():
    with pytest.raises(ValueError, match=r"^pdf \(unreadable\)$"):
        read_pdf(make_pdf([["Series 20 Caster", "SKU | 20-500 | 5 in"]]), "https://x.com/a.pdf", end=0, clock=lambda: 1)


def test_deadline_checked_inside_a_page():  # one page; page-level checks alone call the clock <= 2 times
    ticks = itertools.count()
    with pytest.raises(ValueError, match=r"^pdf \(unreadable\)$"):
        read_pdf(make_pdf([[f"SKU | 20-{n:03d} | 5 in" for n in range(20)]]), "https://x.com/a.pdf", end=5, clock=lambda: next(ticks))


def test_oversized_first_line_is_unreadable():
    for page in (["SKU 20-500 " + "x" * PDF_CHARS], ["Spec", "SKU 20-500 " + "x" * PDF_CHARS]):
        with pytest.raises(ValueError, match=r"^pdf \(unreadable\)$"):
            read_pdf(make_pdf([page]), "https://x.com/table.pdf")


def test_file_name_title_is_decoded():
    assert read_pdf(make_pdf([["Series 20 Caster", "SKU | 20-500 | 5 in"]]), "https://x.com/pdfs/My%20Spec%20Sheet.pdf")["title"] == "My Spec Sheet.pdf"
