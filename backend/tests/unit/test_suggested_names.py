import pytest

from app.domain.suggested_names import suggest_name


@pytest.mark.parametrize(
    ("titles", "vendor", "role", "expected"),
    [
        (["SW8-25G-MG"], "Some Maker Co.,Ltd", "Web appliance", "SW8-25G-MG"),
        (["Login", "401 Unauthorized", "Omada"], None, "Network controller", "Omada"),
        (["Login", ""], "TP-Link Systems Inc", "Web appliance", "TP-Link Web appliance 9"),
        ([], "Apple, Inc.", "Unclassified", "Apple device 9"),
        ([], "Check Point Software Technologies", "SSH host", "Check Point SSH host 9"),
        (["GAiA"], None, "SSH host", "GAiA 9"),
        (["Login"], None, "SSH host", None),
    ],
)
def test_suggest_name(titles: list[str], vendor: str | None, role: str, expected: str | None) -> None:
    assert suggest_name(titles, vendor, role, "10.0.0.9", taken={"gaia"}) == expected
