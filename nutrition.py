"""Turn a recipe's ingredient lines into a rough nutrition estimate, offline.

The estimate is built by matching each ingredient against the local table in
``nutrition_data``, working out how many grams that line means, and adding up
the per-100 g values. Anything it cannot match is listed, never guessed at.

Nothing here imports Streamlit or touches the network, so it can be tested on
its own.
"""

import re

from nutrition_data import (
    ALIASES,
    COUNT_UNITS,
    DEFAULT_PORTION_G,
    DEFAULT_PORTION_G_FALLBACK,
    NUTRITION_PER_100G,
    UNIT_GRAMS,
)

# "2", "2.5", "1/2", "½", "2-3", "1 to 2"
_NUMBER = r"(?:\d+\s*/\s*\d+|\d+(?:\.\d+)?|[½¼¾⅓⅔])"
_QUANTITY_RE = re.compile(
    r"^\s*(?P<qty>" + _NUMBER + r")(?:\s*(?:-|to|–)\s*(?P<qty2>" + _NUMBER + r"))?\s*"
    r"(?P<unit>[A-Za-z]+)?\.?\s*(?P<rest>.*)$"
)
_FRACTIONS = {"½": 0.5, "¼": 0.25, "¾": 0.75, "⅓": 1 / 3, "⅔": 2 / 3}

# Words that describe how an ingredient is cut or prepared, not what it is.
_DESCRIPTORS = {
    "chopped", "finely", "roughly", "sliced", "diced", "grated", "minced",
    "crushed", "ground", "powdered", "fresh", "freshly", "dried", "frozen",
    "boiled", "cooked", "steamed", "roasted", "toasted", "fried", "melted",
    "softened", "peeled", "washed", "drained", "rinsed", "ripe", "large",
    "medium", "small", "big", "thin", "thick", "cut", "into", "cubes",
    "pieces", "strips", "wedges", "rounds", "optional", "as", "needed",
    "required", "taste", "for", "garnish", "to", "a", "an", "of", "the",
    "some", "few", "little", "about", "approx", "approximately", "plus",
    "more", "or", "and", "with", "without", "your", "own", "choice",
    "heaped", "level", "packed", "loosely", "tightly", "cleaned", "trimmed",
    "halved", "quartered", "beaten", "whisked", "sifted", "warm", "hot",
    "cold", "room", "temperature", "leftover", "store", "bought", "homemade",
}

# Longest names first so "peanut butter" wins over "peanut" and
# "olive oil" over "oil".
_CANONICAL = sorted(NUTRITION_PER_100G, key=len, reverse=True)
_ALIAS_TO_KEY = {}
for _key, _names in ALIASES.items():
    for _name in _names:
        _ALIAS_TO_KEY.setdefault(_name.lower(), _key)
_ALIASES_SORTED = sorted(_ALIAS_TO_KEY, key=len, reverse=True)


def _clean(text):
    """Lower-case words with punctuation flattened to single spaces."""
    text = str(text or "").lower()
    text = text.replace("&", " and ")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _words(text):
    return [word for word in _clean(text).split(" ") if word]


def match_ingredient(name):
    """Return the table key this ingredient line refers to, or None.

    Tries the exact name first, then known other names, then the longest
    phrase that appears in the line as whole words.
    """
    text = _clean(name)
    if not text:
        return None
    if text in NUTRITION_PER_100G:
        return text
    if text in _ALIAS_TO_KEY:
        return _ALIAS_TO_KEY[text]

    # Drop words that only describe preparation, then try again.
    kept = [word for word in text.split(" ") if word not in _DESCRIPTORS]
    trimmed = " ".join(kept)
    if trimmed:
        if trimmed in NUTRITION_PER_100G:
            return trimmed
        if trimmed in _ALIAS_TO_KEY:
            return _ALIAS_TO_KEY[trimmed]

    for candidate in (trimmed, text):
        if not candidate:
            continue
        padded = f" {candidate} "
        for key in _CANONICAL:
            if f" {key} " in padded:
                return key
        for alias in _ALIASES_SORTED:
            if f" {alias} " in padded:
                return _ALIAS_TO_KEY[alias]
    return None


def _as_number(token):
    if token is None:
        return None
    token = token.strip()
    if token in _FRACTIONS:
        return _FRACTIONS[token]
    if "/" in token:
        parts = token.split("/")
        try:
            return float(parts[0]) / float(parts[1])
        except (ValueError, ZeroDivisionError):
            return None
    try:
        return float(token)
    except ValueError:
        return None


def parse_ingredient_line(line):
    """Split one written ingredient into a name and an amount in grams.

    ``grams`` is None when the line gave no amount at all, so the caller can
    fall back to a typical portion. ``amount_given`` says whether the grams
    came from the recipe or from that fallback.
    """
    raw = str(line or "").strip()
    text = raw.strip("*-•· \t")
    text = re.sub(r"^\d+[.)]\s+", "", text)          # "1. rice"
    text = text.replace("**", "")

    # An ingredient written in brackets, like the offline recipes' "(salt)",
    # means the recipe wants it but the kitchen may not have it.
    bracketed = re.fullmatch(r"\(([^()]*)\)", text.strip())
    if bracketed:
        text = bracketed.group(1)

    # Keep a bracketed note out of the name: "paneer (optional)" -> "paneer".
    text = re.sub(r"\([^()]*\)", " ", text)

    grams = None
    count = None
    rest = text
    match = _QUANTITY_RE.match(text)
    if match:
        qty = _as_number(match.group("qty"))
        if match.group("qty2"):
            second = _as_number(match.group("qty2"))
            if qty is not None and second is not None:
                qty = (qty + second) / 2.0            # "2-3" -> 2.5
        unit = (match.group("unit") or "").lower().strip(".")
        candidate = (match.group("rest") or "").strip()
        # A leading number only counts when something follows it, otherwise
        # "2 eggs" would lose its ingredient to the quantity.
        if qty is not None and (candidate or unit):
            if unit in UNIT_GRAMS:
                grams = qty * UNIT_GRAMS[unit]
                rest = candidate
            else:
                # Either "2 eggs" (a count) or "2 medium onion", where the
                # word after the number is part of the ingredient's name.
                count = qty
                rest = candidate if unit in COUNT_UNITS else f"{unit} {candidate}".strip()

    if grams is None and not (match and _as_number(match.group("qty")) is not None):
        measure = _MEASURE_WORD.match(rest)
        if measure:
            unit = measure.group("unit").lower()
            amount = 0.5 if measure.group("half") == "half" else 1.0
            if unit in UNIT_GRAMS:
                grams = amount * UNIT_GRAMS[unit]
                rest = measure.group("rest").strip()

    name = rest.strip(" ,.;:-")
    key = match_ingredient(name)
    if grams is None and key:
        portion = DEFAULT_PORTION_G.get(key, DEFAULT_PORTION_G_FALLBACK)
        grams = portion * (count if count else 1)

    return {
        "raw": raw,
        "name": name,
        "key": key,
        "grams": grams,
        "amount_given": _amount_was_written(line),
    }


def _amount_was_written(line):
    """True when the line itself carried a number and a weight or measure."""
    text = str(line or "").lower()
    match = _QUANTITY_RE.match(re.sub(r"^[\s*\-•·]+", "", text))
    if not match:
        return False
    unit = (match.group("unit") or "").lower().strip(".")
    return unit in UNIT_GRAMS


def nutrition_for(key, grams):
    """The table's per-100 g values scaled to ``grams``."""
    kcal, protein, carbs, fat, fibre = NUTRITION_PER_100G[key]
    factor = (grams or 0) / 100.0
    return {
        "kcal": kcal * factor,
        "protein": protein * factor,
        "carbs": carbs * factor,
        "fat": fat * factor,
        "fibre": fibre * factor,
    }


def _round_block(block):
    return {
        "kcal": int(round(block["kcal"])),
        "protein": round(block["protein"], 1),
        "carbs": round(block["carbs"], 1),
        "fat": round(block["fat"], 1),
        "fibre": round(block["fibre"], 1),
    }


def _empty_totals():
    return {"kcal": 0.0, "protein": 0.0, "carbs": 0.0, "fat": 0.0, "fibre": 0.0}


def estimate(ingredient_lines, servings=None):
    """Add up a recipe's ingredients and split the total by serving.

    Args:
        ingredient_lines: the recipe's ingredient lines, in the user's words.
        servings: how many people it serves; 2 is assumed when unknown.

    Returns:
        A dict with ``total`` and ``per_serving`` nutrition, the ingredients it
        matched (with the grams it assumed), the ones it could not match, and a
        plain sentence explaining both. ``ok`` is False when nothing matched.
    """
    lines = [line for line in (ingredient_lines or []) if str(line).strip()]
    totals = _empty_totals()
    matched = []
    unmatched = []

    for line in lines:
        parsed = parse_ingredient_line(line)
        if not parsed["key"]:
            unmatched.append(parsed["name"] or parsed["raw"])
            continue
        block = nutrition_for(parsed["key"], parsed["grams"])
        for field in totals:
            totals[field] += block[field]
        matched.append({
            "line": parsed["raw"],
            "ingredient": parsed["key"],
            "grams": int(round(parsed["grams"] or 0)),
            "kcal": int(round(block["kcal"])),
            "amount_given": parsed["amount_given"],
        })

    if servings is None or servings == "":
        portions = 2
    else:
        try:
            portions = max(1, int(servings))
        except (TypeError, ValueError):
            portions = 2

    result = {
        "ok": bool(matched),
        "servings": portions,
        "total": _round_block(totals),
        "per_serving": _round_block({k: v / portions for k, v in totals.items()}),
        "matched": matched,
        "unmatched": unmatched,
        "ingredient_count": len(lines),
    }
    result["note"] = explain(result)
    return result


def explain(result):
    """One plain sentence on how the estimate was worked out."""
    if not result.get("ok"):
        return (
            "No ingredient could be matched to the nutrition table, so there is "
            "no estimate for this recipe."
        )
    matched_count = len(result["matched"])
    total_count = result.get("ingredient_count", matched_count)
    sentence = (
        f"Worked out by adding up the {matched_count} of {total_count} ingredients "
        "it could match against a local nutrition table"
    )
    if result["unmatched"]:
        sentence += ", and leaving out " + ", ".join(result["unmatched"])
    sentence += f". Split into {result['servings']} servings."
    return sentence


def detect_servings(*texts):
    """Find a stated serving count ("Serves 4", "2 servings") in the recipe."""
    pattern = re.compile(
        r"(?:serves|servings?|serves\s*:?)\s*[:\-]?\s*(\d{1,2})"
        r"|(\d{1,2})\s*(?:people|persons|portions|servings)",
        re.IGNORECASE,
    )
    for text in texts:
        if not text:
            continue
        for match in pattern.finditer(str(text)):
            value = match.group(1) or match.group(2)
            try:
                number = int(value)
            except (TypeError, ValueError):
                continue
            if 1 <= number <= 20:
                return number
    return None


_HEADING = re.compile(r"^(?P<name>[A-Za-z][A-Za-z _]{2,24})\s*:\s*(?P<rest>.*)$")
_MARKDOWN_HEADING = re.compile(r"^#{1,6}\s*(?P<name>[A-Za-z][A-Za-z _]{2,24})\s*$")
_MEASURE_WORD = re.compile(
    r"^(?:(?P<half>half|a|an)\s+)?(?P<unit>handful|handfuls|pinch|cups?|tbsp|tsp|"
    r"tablespoons?|teaspoons?|katori|bowls?|glasses?|packets?|sachets?|cans?|bottles?|"
    r"slices?|litres?|liters?|ml|kg|g)\b\s*(?:of\s+)?(?P<rest>.*)$"
)
_STOP_WORDS = ("steps", "method", "instructions", "directions", "tips", "notes",
               "prep", "cook", "time", "difficulty", "recipe_name", "serves")


def ingredients_from_text(text):
    """Pull ingredient lines out of a recipe written as plain text.

    Handles both shapes the app produces: the model's ``INGREDIENTS:`` line and
    a markdown "Ingredients" heading followed by bullets.
    """
    if not text:
        return []
    lines = str(text).replace("**", "").splitlines()
    collected = []
    inside = False
    for line in lines:
        stripped = line.strip()
        if not stripped:
            if inside and collected:
                break
            continue
        heading = _HEADING.match(stripped)
        markdown = None if heading else _MARKDOWN_HEADING.match(stripped)
        if markdown:
            heading = markdown
        label = (heading.group("name") or "").strip().lower() if heading else ""
        if label in _STOP_WORDS:
            if inside:
                break
            continue
        if label.startswith("ingredient"):
            inside = True
            rest = (heading.groupdict().get("rest") or "").strip(" :")
            if rest:
                collected.extend(_split_list(rest))
            continue
        if inside:
            if re.match(r"^[-*•·]|^\d+[.)]", stripped) or stripped[0].islower():
                collected.extend(_split_list(stripped.lstrip("-*•· ")))
            else:
                break
    return [item for item in collected if item]


def _split_list(text):
    parts = re.split(r"[,;]", text)
    return [part.strip(" .") for part in parts if part.strip(" .")]


def ingredients_from_recipe(recipe):
    """Every ingredient line a recipe dict carries, whichever shape it has."""
    recipe = recipe or {}
    content = recipe.get("recipe")
    if isinstance(content, dict):
        lines = [str(item) for item in (content.get("ingredients") or []) if str(item).strip()]
        if lines:
            return lines
    for key in ("recipe_text", "recipe"):
        value = recipe.get(key)
        if isinstance(value, str) and value.strip():
            lines = ingredients_from_text(value)
            if lines:
                return lines
    return []


def estimate_recipe(recipe):
    """The nutrition estimate for a recipe dict, using its own serving count."""
    recipe = recipe or {}
    lines = ingredients_from_recipe(recipe)
    content = recipe.get("recipe")
    servings = None
    if isinstance(content, dict):
        servings = content.get("servings") or content.get("serves")
    if not servings:
        texts = [recipe.get("recipe_text"), content if isinstance(content, str) else ""]
        servings = detect_servings(*texts)
    return estimate(lines, servings)
