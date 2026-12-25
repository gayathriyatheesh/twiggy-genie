"""Safety rules as plain code. REST, MCP and the agent must all go through these."""
ALLERGENS = {"dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"}
HIGH_VALUE = 2000  # rupees


def normalize_allergen(value: str) -> str:
    a = value.strip().lower().replace(" ", "_").replace("-", "_").removesuffix("s")
    if a not in ALLERGENS:  # fail loudly: ignoring an allergy is dangerous
        raise ValueError(f"unknown allergen: {value}")
    return a


def dish_violations(user: dict, dish: dict) -> list[str]:
    """Why this user must not get this dish. An empty list means it is safe."""
    problems = []
    hit = set(user["allergens"]) & set(dish["allergens"])
    if hit:
        problems.append(f"contains allergen: {', '.join(sorted(hit))}")
    diet, veg_type = user["diet"], dish["veg_type"]
    if diet == "veg" and veg_type != "veg":
        problems.append("not vegetarian")
    if diet == "jain" and not (veg_type == "veg" and dish["jain_friendly"]):
        problems.append("not Jain-friendly")
    if diet == "eggetarian" and veg_type == "nonveg":
        problems.append("not eggetarian")
    return problems


def needs_second_confirmation(total: int) -> bool:
    return total > HIGH_VALUE
