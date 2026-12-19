from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase.pdfmetrics import stringWidth

from app.reports.builder import _cell
from app.reports.pdf import _column_widths, _inline


def test_short_columns_keep_their_words_whole_next_to_long_ones() -> None:
    cell = ParagraphStyle("cell", fontName="Helvetica", fontSize=8)
    rows = [
        ["Name", "IP", "Type", "OS", "Network", "Status", "Findings"],
        ["a-long-host-name.local", "192.168.1.101", "other", "Debian " * 12, "Home", "down", "no"],
    ]
    widths = _column_widths(rows, cell, 510)
    assert sum(widths) <= 510.01
    for i in (1, 2, 4, 5, 6):
        longest = max(stringWidth(r[i], "Helvetica", 8) for r in rows)
        assert widths[i] >= longest + 12, rows[0][i]


def test_characters_the_font_lacks_are_replaced() -> None:
    assert _inline("brute\u2011force \u2192 5\u202fGB") == "brute-force -&gt; 5\u00a0GB"


def test_a_line_break_in_a_detail_does_not_end_the_table() -> None:
    assert _cell("Logins:\n\nroot | 10.0.0.5\r\n") == "Logins: root / 10.0.0.5"
