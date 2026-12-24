"""Rules the Streamlit app needs, kept out of the page code so they can be tested.

app_upgraded.py holds the screens; this module holds the decisions behind them:
what a new photo does to the edited list, when a recipe request really changed,
and how ingredient names are put into HTML. Nothing here imports Streamlit.
"""

import html

# What the selectboxes use to mean "the user has not chosen"
NO_CHOICE_VALUES = {"", "any", "none", "no preference", "no_preference", "no-preference"}


def normalise_choice(value):
    """Return the chosen value, or None when the user left it alone."""
    if value is None:
        return None
    text = str(value).strip()
    if text.lower().replace("_", " ").replace("-", " ") in NO_CHOICE_VALUES:
        return None
    return text


def apply_detection_result(state, detection, filename=None):
    """Store one photo's detection result and drop the previous photo's edits.

    A new photo is a new ingredient list, so anything the user typed for the
    last photo must not carry over. The editor is cleared through
    ``ingredients_text`` (its widget key) so it reloads from the new detection.
    """
    detection = detection or {}
    state["detected_ingredients"] = list(detection.get("items") or [])
    state["detection_confidence"] = detection.get("confidence", 0.0)
    state["detection_message"] = detection.get("message", "")
    state["detection_ok"] = bool(detection.get("valid"))
    state["detection_error"] = detection.get("error")
    state["item_details"] = list(detection.get("item_details") or [])
    state["detection_file"] = filename

    # Only a photo that actually produced a list replaces the old one: a failed
    # photo leaves whatever the user already had alone.
    if state["detection_ok"] and state["detected_ingredients"]:
        state["edited_ingredients"] = []
        state["ingredients_text"] = "\n".join(state["detected_ingredients"])
    return state


def recipe_request_signature(ingredients, health_mode=None, cuisine=None, budget=None):
    """Everything that changes what the recipe API is asked for.

    Two runs with the same signature describe the same request, so the app can
    skip the API call instead of regenerating on every rerun.
    """
    def _key(value):
        choice = normalise_choice(value)
        return choice.lower() if choice else None

    return (
        tuple(str(item).strip().lower() for item in (ingredients or []) if str(item).strip()),
        _key(health_mode),
        _key(cuisine),
        _key(budget),
    )


def should_generate(previous_signature, signature, force=False):
    """Generate on a real change of request, or when the user asked again."""
    return bool(force) or previous_signature != signature


def ingredient_tags_html(ingredients):
    """The tag markup for the ingredient chips, with every name escaped."""
    return "".join(
        f"<span class='ingredient-tag'>{html.escape(str(ingredient))}</span>"
        for ingredient in (ingredients or [])
    )
