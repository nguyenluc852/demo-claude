"""Reading an amount aloud in Vietnamese, for the "Bằng chữ" line of a contract."""

from collections.abc import Iterator

import pytest

from app.common.money import group_thousands, to_words_vi


@pytest.fixture(autouse=True)
def clean_database() -> Iterator[None]:
    """Overrides the suite-wide fixture: nothing here touches the database."""
    yield


@pytest.mark.parametrize(
    ("amount", "words"),
    [
        (0, "Không"),
        (5, "Năm"),
        (10, "Mười"),
        (15, "Mười lăm"),
        (21, "Hai mươi mốt"),
        (24, "Hai mươi bốn"),
        (25, "Hai mươi lăm"),
        (101, "Một trăm lẻ một"),
        (110, "Một trăm mười"),
        (1_005, "Một nghìn không trăm lẻ năm"),
        (1_000_000, "Một triệu"),
        (3_500_000, "Ba triệu năm trăm nghìn"),
        (2_050_000, "Hai triệu không trăm năm mươi nghìn"),
        (1_000_000_000, "Một tỷ"),
        (1_000_001, "Một triệu không trăm lẻ một"),
        (12_000_000, "Mười hai triệu"),
    ],
)
def test_to_words_vi(amount: int, words: str) -> None:
    assert to_words_vi(amount) == words


def test_to_words_vi_rejects_negative() -> None:
    with pytest.raises(ValueError):
        to_words_vi(-1)


@pytest.mark.parametrize(
    ("amount", "text"),
    [(0, "0"), (500, "500"), (6_000_000, "6.000.000"), (1_234_567.4, "1.234.567")],
)
def test_group_thousands(amount: float, text: str) -> None:
    assert group_thousands(amount) == text
