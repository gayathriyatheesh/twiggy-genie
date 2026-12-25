import pytest

from guardrails import dish_violations, needs_second_confirmation, normalize_allergen

egg_dish = {"veg_type": "egg", "jain_friendly": False, "allergens": ["egg"]}


def user(diet, allergens=()):
    return {"diet": diet, "allergens": list(allergens)}


@pytest.mark.parametrize("diet,safe", [("veg", False), ("jain", False), ("eggetarian", True), ("nonveg", True)])
def test_diet(diet, safe):
    assert (dish_violations(user(diet), egg_dish) == []) is safe


def test_allergen_blocks_even_nonveg():
    assert dish_violations(user("nonveg", ["egg"]), egg_dish)


def test_allergen_names():
    assert normalize_allergen("Peanuts") == "peanut"
    with pytest.raises(ValueError):
        normalize_allergen("mustard")


def test_high_value_limit():
    assert not needs_second_confirmation(2000)
    assert needs_second_confirmation(2001)
