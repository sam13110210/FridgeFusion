# Fallback Recipe Database - Used when the API is unavailable
# This ensures the app never crashes, and still cooks from what the user has.

import re

# ---------------------------------------------------------------------------
# Ingredient vocabulary
# ---------------------------------------------------------------------------

# Things a kitchen is assumed to have, so they never count as "missing"
STAPLES = {"oil", "salt", "water", "spices", "herbs", "sugar", "pepper", "broth"}

# Any of these counts when a recipe asks for "vegetables"
VEGETABLES = {
    "tomato", "onion", "garlic", "potato", "carrot", "peas", "bell pepper",
    "greens", "cucumber", "cabbage", "cauliflower", "beans", "brinjal", "okra",
    "pumpkin", "spinach", "mushroom", "corn",
}

# Loose words people and models use, mapped onto one canonical token
SYNONYMS = {
    "tomato": ["tomato", "tomatoes", "tamatar"],
    "onion": ["onion", "onions", "pyaz", "pyaj"],
    "garlic": ["garlic", "lehsun", "lasan", "garlic cloves"],
    "rice": ["rice", "basmati", "basmati rice", "chawal", "cooked rice", "leftover rice"],
    "lentils": ["lentils", "lentil", "dal", "daal", "toor dal", "moong dal", "masoor", "chana dal"],
    "egg": ["egg", "eggs", "anda", "egg whites", "egg white"],
    "milk": ["milk", "doodh", "whole milk"],
    "yogurt": ["yogurt", "yoghurt", "curd", "dahi", "greek yogurt"],
    "paneer": ["paneer", "cottage cheese"],
    "chicken": ["chicken", "chicken breast", "chicken/tofu"],
    "tofu": ["tofu"],
    "fish": ["fish", "salmon", "tuna", "prawns", "shrimp"],
    "bread": ["bread", "toast", "pav", "bun", "sandwich bread"],
    "cheese": ["cheese", "cheddar", "mozzarella", "parmesan", "feta"],
    "butter": ["butter", "makhan"],
    "banana": ["banana", "bananas", "kela"],
    "lemon": ["lemon", "lemons", "lime", "nimbu"],
    "olive oil": ["olive oil", "extra virgin olive oil"],
    "greens": ["lettuce", "leafy greens", "greens", "spinach", "palak", "salad leaves", "arugula"],
    "cucumber": ["cucumber", "kheera"],
    "potato": ["potato", "potatoes", "aloo"],
    "peas": ["peas", "matar", "green peas"],
    "bell pepper": ["bell pepper", "capsicum", "green pepper", "red pepper", "shimla mirch"],
    "carrot": ["carrot", "carrots", "gajar"],
    "oats": ["oats", "oatmeal", "rolled oats"],
    "honey": ["honey", "shahad"],
    "peanut butter": ["peanut butter", "peanut"],
    "pasta": ["pasta", "penne", "spaghetti", "macaroni"],
    "flour": ["flour", "atta", "maida", "wheat flour"],
    "pickle": ["pickle", "achaar", "achar"],
    "soup base": ["broth", "stock", "soup"],
    "corn": ["corn", "sweetcorn", "sweet corn"],
    "mushroom": ["mushroom", "mushrooms"],
    "cabbage": ["cabbage", "patta gobi"],
    "cauliflower": ["cauliflower", "gobi"],
    "beans": ["beans", "green beans", "french beans"],
    "soy sauce": ["soy sauce", "soya sauce"],
    "ketchup": ["ketchup", "tomato ketchup", "tomato sauce"],
    "mayonnaise": ["mayonnaise", "mayo"],
    "mustard": ["mustard", "mustard sauce"],
    "jam": ["jam", "jelly", "marmalade"],
    "vegetables": ["vegetables", "veggies", "mixed vegetables", "vegetable"],
    "oil": ["oil", "cooking oil", "sunflower oil"],
    "salt": ["salt"],
    "water": ["water"],
    "spices": ["spices", "masala", "turmeric", "chilli powder", "chili powder", "cumin", "garam masala"],
    "herbs": ["herbs", "coriander", "cilantro", "mint", "parsley", "basil"],
    "sugar": ["sugar", "cheeni"],
    "pepper": ["pepper", "black pepper"],
    "broth": ["broth", "stock", "vegetable stock"],
}

_LOOKUP = {}
for _canonical, _variants in SYNONYMS.items():
    for _variant in _variants:
        _LOOKUP[_variant] = _canonical


# ---------------------------------------------------------------------------
# Recipe database
# ---------------------------------------------------------------------------
# "uses" lists what the recipe actually needs from the user's kitchen.
# Anything in STAPLES is assumed to be at home already.

RECIPES = [
    {
        "name": "Tomato Rice",
        "uses": ["rice", "tomato", "onion", "garlic"],
        "budget": "under_100",
        "diets": ["vegetarian"],
        "time": "25 min",
        "difficulty": "Easy",
        "health_score": 7,
        "steps": [
            "Cook the rice and keep it aside",
            "Fry chopped onion and garlic in oil until soft",
            "Add chopped tomato and cook until it breaks down",
            "Mix in the rice, season with salt and pepper",
        ],
        "tip": "Day-old rice works better than fresh rice here.",
    },
    {
        "name": "Garlic Fried Rice",
        "uses": ["rice", "garlic", "onion", "egg"],
        "budget": "under_100",
        "diets": ["vegetarian"],
        "time": "15 min",
        "difficulty": "Easy",
        "health_score": 7,
        "steps": [
            "Heat oil and fry sliced garlic until golden",
            "Add onion and cook until soft",
            "Add rice and toss on high heat",
            "Push aside, scramble the egg, then mix through",
        ],
        "tip": "Skip the egg if you do not have one, it still works.",
    },
    {
        "name": "Dal Rice",
        "uses": ["lentils", "rice", "onion", "tomato"],
        "budget": "under_100",
        "diets": ["vegetarian"],
        "time": "35 min",
        "difficulty": "Easy",
        "health_score": 8,
        "steps": [
            "Boil lentils with salt until soft",
            "Fry onion and tomato with spices",
            "Stir the fried mix into the lentils",
            "Serve over cooked rice",
        ],
        "tip": "A squeeze of lemon at the end lifts the whole bowl.",
    },
    {
        "name": "Simple Lentil Soup",
        "uses": ["lentils", "onion", "garlic", "carrot"],
        "budget": "under_100",
        "diets": ["vegetarian", "weight_loss", "diabetic_friendly"],
        "time": "30 min",
        "difficulty": "Easy",
        "health_score": 9,
        "steps": [
            "Soften onion, garlic and carrot in oil",
            "Add lentils and water or broth",
            "Simmer until the lentils fall apart",
            "Season and blend if you like it smooth",
        ],
        "tip": "No broth is fine, water and salt do the job.",
    },
    {
        "name": "Vegetable Curry",
        "uses": ["onion", "tomato", "garlic", "vegetables"],
        "budget": "under_100",
        "diets": ["vegetarian"],
        "time": "30 min",
        "difficulty": "Medium",
        "health_score": 8,
        "steps": [
            "Fry onion, garlic and tomato into a base",
            "Add chopped vegetables and a splash of water",
            "Cover and cook until tender",
            "Finish with salt and any spice you have",
        ],
        "tip": "Any three vegetables work, it does not need a fixed list.",
    },
    {
        "name": "Chapati with Pickle",
        "uses": ["flour", "pickle"],
        "budget": "under_100",
        "diets": ["vegetarian"],
        "time": "25 min",
        "difficulty": "Medium",
        "health_score": 6,
        "steps": [
            "Knead flour with water and a pinch of salt",
            "Rest the dough, then roll thin rounds",
            "Cook on a hot pan until both sides puff",
            "Serve with pickle",
        ],
        "tip": "Resting the dough 15 minutes makes rolling much easier.",
    },
    {
        "name": "Masala Omelette",
        "uses": ["egg", "onion", "tomato"],
        "budget": "under_100",
        "diets": ["gym_diet", "weight_loss", "diabetic_friendly"],
        "time": "10 min",
        "difficulty": "Easy",
        "health_score": 8,
        "steps": [
            "Beat the eggs with salt",
            "Stir in chopped onion and tomato",
            "Pour into a hot oiled pan",
            "Fold when set and serve",
        ],
        "tip": "Two eggs per person is a fair portion.",
    },
    {
        "name": "Curd Rice",
        "uses": ["rice", "yogurt", "onion"],
        "budget": "under_100",
        "diets": ["vegetarian"],
        "time": "15 min",
        "difficulty": "Easy",
        "health_score": 7,
        "steps": [
            "Cook rice and let it cool a little",
            "Mix in yogurt and salt",
            "Stir through chopped onion",
            "Top with a little oil tempered with spices",
        ],
        "tip": "Cool the rice first, otherwise the curd splits.",
    },
    {
        "name": "Banana Oats Porridge",
        "uses": ["oats", "banana", "milk", "honey"],
        "budget": "under_100",
        "diets": ["gym_diet", "weight_loss", "vegetarian"],
        "time": "10 min",
        "difficulty": "Easy",
        "health_score": 9,
        "steps": [
            "Simmer oats in milk until thick",
            "Slice the banana over the top",
            "Drizzle with honey",
        ],
        "tip": "Water instead of milk works if you are out of milk.",
    },
    {
        "name": "Egg on Toast",
        "uses": ["bread", "egg", "butter"],
        "budget": "under_100",
        "diets": ["gym_diet", "vegetarian"],
        "time": "10 min",
        "difficulty": "Easy",
        "health_score": 7,
        "steps": [
            "Toast the bread",
            "Fry or scramble the egg in a little butter",
            "Put the egg on the toast and season",
        ],
        "tip": "A pinch of pepper and salt is all this needs.",
    },
    {
        "name": "Cheese Toast",
        "uses": ["bread", "cheese", "tomato"],
        "budget": "under_100",
        "diets": ["vegetarian"],
        "time": "10 min",
        "difficulty": "Easy",
        "health_score": 6,
        "steps": [
            "Slice the tomato and lay it on the bread",
            "Top with cheese",
            "Toast or grill until the cheese melts",
        ],
        "tip": "A little butter under the cheese stops it sticking.",
    },
    {
        "name": "Peanut Butter Banana Toast",
        "uses": ["bread", "banana", "peanut butter"],
        "budget": "under_100",
        "diets": ["gym_diet", "vegetarian"],
        "time": "5 min",
        "difficulty": "Easy",
        "health_score": 7,
        "steps": [
            "Toast the bread",
            "Spread peanut butter",
            "Add banana slices",
        ],
        "tip": "Good before a workout, heavy after one.",
    },
    {
        "name": "Egg Fried Rice",
        "uses": ["egg", "rice", "onion"],
        "budget": "100_200",
        "diets": ["gym_diet"],
        "time": "15 min",
        "difficulty": "Easy",
        "health_score": 7,
        "steps": [
            "Scramble the eggs in a hot pan and set aside",
            "Fry onion, then add rice",
            "Return the egg, season and toss",
        ],
        "tip": "High heat and quick tossing keeps it from going soggy.",
    },
    {
        "name": "Paneer Bhurji",
        "uses": ["paneer", "onion", "tomato"],
        "budget": "100_200",
        "diets": ["gym_diet", "diabetic_friendly", "vegetarian"],
        "time": "20 min",
        "difficulty": "Easy",
        "health_score": 8,
        "steps": [
            "Fry onion and tomato until soft",
            "Crumble in the paneer",
            "Cook for a few minutes and season",
        ],
        "tip": "Do not overcook the paneer or it turns rubbery.",
    },
    {
        "name": "Vegetable Pulao",
        "uses": ["rice", "vegetables", "onion"],
        "budget": "100_200",
        "diets": ["vegetarian"],
        "time": "30 min",
        "difficulty": "Medium",
        "health_score": 7,
        "steps": [
            "Fry onion with spices",
            "Add chopped vegetables and rice",
            "Add water, cover and cook until the rice is done",
        ],
        "tip": "One part rice to two parts water is the safe ratio.",
    },
    {
        "name": "Pasta with Tomato Sauce",
        "uses": ["pasta", "tomato", "garlic", "olive oil"],
        "budget": "100_200",
        "diets": ["vegetarian"],
        "time": "20 min",
        "difficulty": "Easy",
        "health_score": 6,
        "steps": [
            "Boil the pasta in salted water",
            "Soften garlic in olive oil, add tomato",
            "Simmer into a sauce and toss with the pasta",
        ],
        "tip": "Keep a cup of pasta water to loosen the sauce.",
    },
    {
        "name": "Chicken Fried Rice",
        "uses": ["chicken", "rice", "onion", "egg"],
        "budget": "100_200",
        "diets": ["gym_diet"],
        "time": "25 min",
        "difficulty": "Medium",
        "health_score": 8,
        "steps": [
            "Cook the chicken pieces and set aside",
            "Fry onion, add rice and toss",
            "Add chicken and a scrambled egg, season well",
        ],
        "tip": "Cut the chicken small so it cooks fast.",
    },
    {
        "name": "Fish Curry",
        "uses": ["fish", "onion", "tomato", "garlic"],
        "budget": "100_200",
        "diets": ["gym_diet", "diabetic_friendly"],
        "time": "30 min",
        "difficulty": "Medium",
        "health_score": 8,
        "steps": [
            "Fry onion, garlic and tomato into a thick base",
            "Add water and simmer",
            "Slide in the fish and cook gently until done",
        ],
        "tip": "Do not stir hard once the fish is in, it breaks.",
    },
    {
        "name": "Low Carb Salad",
        "uses": ["greens", "cucumber", "tomato", "olive oil"],
        "budget": "under_100",
        "diets": ["diabetic_friendly", "weight_loss", "vegetarian"],
        "time": "10 min",
        "difficulty": "Easy",
        "health_score": 9,
        "steps": [
            "Chop the greens, cucumber and tomato",
            "Dress with olive oil, salt and lemon",
            "Toss and serve",
        ],
        "tip": "Add paneer or egg to make it a full meal.",
    },
    {
        "name": "Vegetable Soup",
        "uses": ["vegetables", "onion", "garlic", "broth"],
        "budget": "under_100",
        "diets": ["diabetic_friendly", "weight_loss", "vegetarian"],
        "time": "25 min",
        "difficulty": "Easy",
        "health_score": 9,
        "steps": [
            "Soften onion and garlic",
            "Add chopped vegetables and broth",
            "Simmer until everything is tender",
            "Season and serve hot",
        ],
        "tip": "Water plus salt works if there is no broth.",
    },
    {
        "name": "Grilled Chicken Salad",
        "uses": ["chicken", "greens", "cucumber", "olive oil"],
        "budget": "200_plus",
        "diets": ["gym_diet", "weight_loss"],
        "time": "25 min",
        "difficulty": "Medium",
        "health_score": 9,
        "steps": [
            "Season and grill the chicken",
            "Toss greens and cucumber with olive oil",
            "Slice the chicken over the top",
        ],
        "tip": "Let the chicken rest a few minutes before slicing.",
    },
    {
        "name": "Paneer Curry",
        "uses": ["paneer", "onion", "tomato", "garlic"],
        "budget": "200_plus",
        "diets": ["gym_diet", "vegetarian"],
        "time": "30 min",
        "difficulty": "Medium",
        "health_score": 8,
        "steps": [
            "Fry onion, garlic and tomato into a gravy",
            "Add a splash of water or milk and simmer",
            "Add paneer cubes and cook a few minutes",
        ],
        "tip": "A spoon of yogurt stirred in at the end makes it richer.",
    },
]

# ---------------------------------------------------------------------------
# Preference normalisation
# ---------------------------------------------------------------------------

BUDGET_ORDER = ["under_100", "100_200", "200_plus"]

_BUDGET_LABELS = {
    "under_100": "under Rs 100",
    "100_200": "Rs 100-200",
    "200_plus": "Rs 200 and above",
}

_DIET_LABELS = {
    "weight_loss": "weight loss",
    "gym_diet": "gym diet",
    "diabetic_friendly": "diabetic friendly",
    "vegetarian": "vegetarian",
}


def normalise_ingredient(name):
    """Map a written ingredient onto one canonical token, or None."""
    if not name:
        return None
    text = str(name).strip().lower()
    if not text:
        return None
    text = text.replace("_", " ")
    text = " ".join(text.split())
    if text in _LOOKUP:
        return _LOOKUP[text]

    # try without a trailing plural, then word by word
    if text.endswith("es") and text[:-2] in _LOOKUP:
        return _LOOKUP[text[:-2]]
    if text.endswith("s") and text[:-1] in _LOOKUP:
        return _LOOKUP[text[:-1]]

    # "ripe tomatoes from the market" -> look for a known word inside
    for variant, canonical in sorted(_LOOKUP.items(), key=lambda kv: -len(kv[0])):
        if variant in text:
            return canonical
    return None


def normalise_ingredients(ingredients):
    """
    Turn a list of written ingredients into {canonical: [original spellings]}.
    Unknown items are kept under a cleaned name so nothing is silently dropped.
    """
    pantry = {}
    if not ingredients:
        return pantry
    if isinstance(ingredients, str):
        ingredients = [part for part in ingredients.replace(",", "\n").split("\n")]
    for item in ingredients:
        canonical = normalise_ingredient(item)
        if canonical is None:
            cleaned = str(item).strip().lower()
            if not cleaned:
                continue
            canonical = cleaned
        pantry.setdefault(canonical, [])
        label = str(item).strip()
        if label and label not in pantry[canonical]:
            pantry[canonical].append(label)
    return pantry


def normalise_budget(budget):
    """'Under ₹100', 'under_100', '₹100-₹200', '₹200+' -> a budget tier or None."""
    if not budget:
        return None
    text = str(budget).strip().lower()
    if text in ("", "no preference", "none", "any", "no_preference"):
        return None
    cleaned = (
        text.replace("₹", "")
        .replace("rs.", "")
        .replace("rs", "")
        .replace("inr", "")
        .replace("rupees", "")
        .replace("_", " ")
        .strip()
    )
    cleaned = " ".join(cleaned.split())

    numbers = [int(part) for part in re.findall(r"\d+", cleaned)]
    has_plus = "+" in cleaned or "above" in cleaned or "over" in cleaned or "more" in cleaned

    if "under" in cleaned or "below" in cleaned or "less" in cleaned:
        return "under_100"
    if len(numbers) >= 2:
        return "100_200"
    if numbers and has_plus:
        return "200_plus"
    if numbers:
        return "under_100" if numbers[0] <= 100 else ("100_200" if numbers[0] <= 200 else "200_plus")
    return None


def normalise_diet(health_mode):
    """'Weight Loss', 'weight_loss', 'Gym Diet', 'None' -> a diet key or None."""
    if not health_mode:
        return None
    text = str(health_mode).strip().lower().replace("-", " ").replace("_", " ")
    text = " ".join(text.split())
    if text in ("", "none", "no preference", "any"):
        return None
    if "weight" in text or "loss" in text:
        return "weight_loss"
    if "gym" in text or "muscle" in text or "protein" in text:
        return "gym_diet"
    if "diabet" in text or "sugar" in text:
        return "diabetic_friendly"
    return None


def _allowed_budgets(budget_tier):
    if not budget_tier:
        return set(BUDGET_ORDER)
    index = BUDGET_ORDER.index(budget_tier)
    return set(BUDGET_ORDER[: index + 1])


def _recipe_matches(recipe, pantry):
    """
    Work out what the pantry covers for one recipe.

    A recipe asking for "vegetables" is satisfied by any vegetable in the pantry,
    but that generic hit is worth less than a named ingredient, so a recipe that
    uses his rice still beats one that only uses his onion and tomato.
    """
    explicit_needed = [token for token in recipe["uses"] if token not in STAPLES and token != "vegetables"]
    explicit_matched = [token for token in explicit_needed if token in pantry]
    missing = [token for token in explicit_needed if token not in pantry]

    generic_needed = "vegetables" in recipe["uses"]
    pantry_vegetables = [token for token in pantry if token in VEGETABLES]
    generic_ok = generic_needed and bool(pantry_vegetables)
    if generic_needed and not generic_ok:
        missing.append("vegetables")

    return {
        "explicit_matched": explicit_matched,
        "missing": missing,
        "generic_ok": generic_ok,
        "generic_vegetables": [token for token in pantry_vegetables if token not in explicit_matched],
    }


def _score(recipe, pantry):
    matched = _recipe_matches(recipe, pantry)
    matched_count = len(matched["explicit_matched"]) + (1 if matched["generic_ok"] else 0)
    needed_count = matched_count + len(matched["missing"])
    coverage = (matched_count / needed_count) if needed_count else 0.0
    return {
        "recipe": recipe,
        "matched": matched,
        "matched_count": matched_count,
        "needed_count": needed_count,
        "coverage": coverage,
        "score": (
            2 * len(matched["explicit_matched"]) + (1 if matched["generic_ok"] else 0),
            coverage,
            -len(matched["missing"]),
            recipe.get("health_score", 5),
        ),
    }


def _labels_for(tokens, pantry):
    """Turn canonical tokens back into the words the user actually used."""
    labels = []
    for token in tokens:
        if token in pantry:
            labels.extend(pantry[token])
        else:
            labels.append(token)
    return labels


def _used_labels(matched, pantry):
    """Everything the recipe takes from his kitchen, in his own words, no repeats."""
    labels = _labels_for(matched["explicit_matched"], pantry)
    if matched["generic_ok"]:
        labels.extend(pantry[token][0] for token in matched["generic_vegetables"])
    seen, unique = set(), []
    for label in labels:
        key = label.lower()
        if key not in seen:
            seen.add(key)
            unique.append(label)
    return unique


def _format_recipe(result, pantry, budget_tier, diet, note=None):
    recipe = result["recipe"]
    used = _used_labels(result["matched"], pantry)
    missing = _labels_for(result["matched"]["missing"], pantry)
    matched_count = result["matched_count"]
    needed = result["needed_count"]

    lines = [
        f"**{recipe['name']}**  ·  {recipe['time']}  ·  {recipe['difficulty']}",
        "",
        f"**Uses your:** {', '.join(used) if used else 'nothing from your list'}"
        + (f" ({matched_count} of {needed} it needs)" if needed else ""),
    ]
    lines.append("")
    if missing:
        lines.append(f"**Also needs:** {', '.join(missing)}")
    else:
        lines.append("**Also needs:** nothing else")

    lines.append("")
    for index, step in enumerate(recipe["steps"], 1):
        lines.append(f"{index}. {step}")
    if recipe.get("tip"):
        lines.append("")
        lines.append(f"**Tip:** {recipe['tip']}")

    return {
        "name": recipe["name"],
        "recipe": {
            "ingredients": used + [f"({item})" for item in missing],
            "steps": recipe["steps"],
            "time": recipe["time"],
            "difficulty": recipe["difficulty"],
            "health_score": recipe.get("health_score"),
            "budget": _BUDGET_LABELS.get(recipe.get("budget"), recipe.get("budget")),
            "diets": [_DIET_LABELS.get(tag, tag) for tag in recipe.get("diets", [])],
            "note": note or (
                f"Offline recipe: uses {matched_count} of your items"
                + (f", and asks for {len(missing)} more" if missing else "")
                + "."
            ),
        },
        "recipe_text": "\n".join(lines),
        "source": "offline_database",
        "confidence": round(min(0.85, 0.45 + 0.4 * result["coverage"]), 2),
        "ingredients_used": used,
        "ingredients_missing": missing,
        "matched_count": matched_count,
        "needed_count": needed,
        "budget": budget_tier,
        "diet": diet,
    }


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def get_fallback_recipe(ingredients=None, health_mode=None, budget=None, max_alternatives=2):
    """
    Pick an offline recipe from what the user actually has.

    Args:
        ingredients: the user's ingredient list, in their own words
        health_mode: 'weight_loss', 'gym_diet', 'diabetic_friendly' (any spelling)
        budget: 'Under ₹100', '₹100-₹200', '₹200+' (any spelling)

    Returns:
        Dict shaped like the API result: name, recipe, recipe_text, source,
        confidence, plus ingredients_used and ingredients_missing.
    """
    try:
        pantry = normalise_ingredients(ingredients)
        budget_tier = normalise_budget(budget)
        diet = normalise_diet(health_mode)
        allowed = _allowed_budgets(budget_tier)

        notes = []
        budget_candidates = [recipe for recipe in RECIPES if recipe.get("budget") in allowed]

        def ranked(recipes):
            entries = [_score(recipe, pantry) for recipe in recipes]
            entries = [entry for entry in entries if entry["matched_count"]]
            entries.sort(key=lambda entry: entry["score"], reverse=True)
            return entries

        scored = []
        if diet:
            scored = ranked([r for r in budget_candidates if diet in r.get("diets", [])])
            if not scored:
                notes.append(
                    f"No offline recipe is tagged {_DIET_LABELS.get(diet, diet)}, so this is the closest match."
                )
        if not scored:
            scored = ranked(budget_candidates)

        if not scored:
            return _nothing_matched(pantry, budget_tier, diet)

        best = scored[0]

        result = _format_recipe(best, pantry, budget_tier, diet, note=" ".join(notes) or None)

        alternatives = []
        for entry in scored[1 : 1 + max_alternatives]:
            alternatives.append(
                {
                    "name": entry["recipe"]["name"],
                    "matched_count": entry["matched_count"],
                    "uses": _used_labels(entry["matched"], pantry),
                }
            )
        result["alternatives"] = alternatives
        result["pantry_understood"] = sorted(pantry.keys())
        return result

    except Exception as exc:  # never crash the app on a fallback
        return {
            "name": "Basic Meal",
            "recipe": {"note": "Use available ingredients to prepare a meal"},
            "source": "offline_database",
            "confidence": 0.3,
            "ingredients_used": [],
            "ingredients_missing": [],
            "error": str(exc),
        }


def _nothing_matched(pantry, budget_tier, diet):
    """No offline recipe shares an ingredient with the user: say so plainly."""
    known = sorted(pantry.keys())
    budget_text = _BUDGET_LABELS.get(budget_tier, "any budget") if budget_tier else "any budget"
    return {
        "name": "No offline match",
        "recipe": {
            "note": (
                "None of the offline recipes use the items you listed, so nothing was invented. "
                f"Your list was: {', '.join(known) if known else 'empty'}. "
                "Add a staple like rice, lentils, egg, bread or pasta, or try again when the AI is back."
            )
        },
        "recipe_text": (
            "**No offline recipe matches your list**\n\n"
            f"Your items: {', '.join(known) if known else 'none'}\n\n"
            f"Offline recipes cover {budget_text} dishes built around rice, lentils, egg, bread, pasta, "
            "paneer, chicken, oats or vegetables. Add one of those and try again."
        ),
        "source": "offline_database",
        "confidence": 0.2,
        "ingredients_used": [],
        "ingredients_missing": [],
        "matched_count": 0,
        "needed_count": 0,
        "budget": budget_tier,
        "diet": diet,
        "alternatives": [],
        "pantry_understood": known,
    }
