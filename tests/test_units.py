import pytest

from backend.audit.units import normalize_sku, to_base_unit


def test_sku_spellings_equal():
    assert normalize_sku("38PM08228STO") == normalize_sku("38pm-08228-sto") == normalize_sku(" 38PM 08228STO ")


def test_inch_spellings_equal_mm():
    assert to_base_unit(8, "in") == to_base_unit(8, '"') == to_base_unit(8, "inch") == (203.2, "mm")


def test_mm_cm_passthrough():
    assert to_base_unit(203.2, "mm") == (203.2, "mm")
    assert to_base_unit(20.32, "cm") == (203.2, "mm")


def test_lb_to_kg():
    assert to_base_unit(600, "lb")[0] == pytest.approx(272.155, rel=1e-3)
    assert to_base_unit(600, "lbs") == to_base_unit(600, "lb")


def test_kg_passthrough():
    assert to_base_unit(5, "kg") == (5, "kg")


def test_unknown_unit_raises():
    with pytest.raises(ValueError):
        to_base_unit(1, "furlong")


def test_unicode_dash_and_nbsp_sku():
    assert normalize_sku("38PM–08228–STO") == normalize_sku("38PM 08228STO") == "38PM08228STO"


@pytest.mark.parametrize("unit", ["”", "″", "in.", "inches"])
def test_inch_aliases(unit):
    assert to_base_unit(8, unit) == (203.2, "mm")


def test_kgs_alias():
    assert to_base_unit(5, "kgs") == (5, "kg")
