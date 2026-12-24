"""Tests for the six core fixes, plus the pinned requirements.

Run from the repo root:  python3 -m unittest tests.test_core_fixes -v

Each test class pins one reported bug so it cannot come back:
1. a new photo must reset the edited ingredient list
2. the recipe API is called only when the request actually changes
3. the non-food filter matches whole words only
4. freshness is never claimed without a date to base it on
5. budget and cuisine are not sent when the user has not chosen
6. ingredient names are escaped before they go into unsafe_allow_html
"""
import os
import re
import sys
import unittest
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app_logic  # noqa: E402
import utils  # noqa: E402

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TODAY = date(2026, 12, 24)


# ---------------------------------------------------------------------------
# 1. A new photo resets the edited ingredient list
# ---------------------------------------------------------------------------
class NewPhotoResetsEditedList(unittest.TestCase):
    def _state(self):
        return {
            "edited_ingredients": ["Old tomato", "Old onion"],
            "ingredients_text": "Old tomato\nOld onion",
            "detected_ingredients": ["Old tomato"],
        }

    def test_second_photo_replaces_the_first_list(self):
        state = self._state()
        app_logic.apply_detection_result(
            state,
            {
                "items": ["Fish", "Lemon"],
                "confidence": 0.9,
                "valid": True,
                "message": "2 items found",
                "item_details": [{"name": "Fish", "confidence": 0.9}],
            },
            "second-photo.jpg",
        )

        self.assertEqual(state["detected_ingredients"], ["Fish", "Lemon"])
        self.assertEqual(state["edited_ingredients"], [])
        # What the editor loads on the next run
        self.assertEqual(state["ingredients_text"], "Fish\nLemon")
        loaded = state["edited_ingredients"] or state["detected_ingredients"]
        self.assertEqual(loaded, ["Fish", "Lemon"])

    def test_new_photo_also_resets_after_the_user_edited_the_list(self):
        state = self._state()
        # the user typed their own list for the first photo
        state["edited_ingredients"] = ["Paneer", "Capsicum"]
        state["ingredients_text"] = "Paneer\nCapsicum"

        app_logic.apply_detection_result(
            state, {"items": ["Egg", "Bread"], "valid": True}, "photo2.jpg"
        )

        self.assertEqual(state["edited_ingredients"], [])
        self.assertEqual(state["ingredients_text"], "Egg\nBread")

    def test_a_failed_photo_does_not_wipe_what_the_user_had(self):
        state = self._state()
        app_logic.apply_detection_result(
            state,
            {"items": [], "valid": False, "message": "No food recognised", "error": "no_items"},
            "blurry.jpg",
        )

        self.assertEqual(state["edited_ingredients"], ["Old tomato", "Old onion"])
        self.assertEqual(state["ingredients_text"], "Old tomato\nOld onion")
        self.assertFalse(state["detection_ok"])

    def test_detection_details_are_stored(self):
        state = {}
        app_logic.apply_detection_result(
            state,
            {
                "items": ["Milk"],
                "confidence": 0.8,
                "valid": True,
                "message": "ok",
                "item_details": [{"name": "Milk", "confidence": 0.8}],
            },
            "fridge.jpg",
        )

        self.assertEqual(state["detection_confidence"], 0.8)
        self.assertEqual(state["detection_file"], "fridge.jpg")
        self.assertEqual(state["item_details"], [{"name": "Milk", "confidence": 0.8}])


# ---------------------------------------------------------------------------
# 2. Generate only when the request actually changes
# ---------------------------------------------------------------------------
class GenerateOnlyOnRealChange(unittest.TestCase):
    def test_first_request_generates(self):
        sig = app_logic.recipe_request_signature(["Tomato"], None, "Any", "No Preference")
        self.assertTrue(app_logic.should_generate(None, sig))

    def test_an_unchanged_request_does_not_generate_again(self):
        sig = app_logic.recipe_request_signature(["Tomato", "Onion"], None, "Any", "No Preference")
        self.assertFalse(app_logic.should_generate(sig, sig))

    def test_whitespace_and_case_do_not_count_as_a_change(self):
        first = app_logic.recipe_request_signature(["Tomato"], "weight_loss", "Any", "No Preference")
        again = app_logic.recipe_request_signature(
            [" Tomato "], "Weight_Loss", "any", "no preference"
        )
        self.assertFalse(app_logic.should_generate(first, again))

    def test_a_new_ingredient_generates(self):
        first = app_logic.recipe_request_signature(["Tomato"], None, "Any", "No Preference")
        second = app_logic.recipe_request_signature(["Tomato", "Egg"], None, "Any", "No Preference")
        self.assertTrue(app_logic.should_generate(first, second))

    def test_a_new_cuisine_or_budget_generates(self):
        base = app_logic.recipe_request_signature(["Tomato"], None, "Any", "No Preference")
        with_cuisine = app_logic.recipe_request_signature(["Tomato"], None, "Indian", "No Preference")
        with_budget = app_logic.recipe_request_signature(["Tomato"], None, "Any", "Under ₹100")

        self.assertTrue(app_logic.should_generate(base, with_cuisine))
        self.assertTrue(app_logic.should_generate(base, with_budget))

    def test_generate_another_forces_a_new_recipe(self):
        sig = app_logic.recipe_request_signature(["Tomato"], None, "Any", "No Preference")
        self.assertTrue(app_logic.should_generate(sig, sig, force=True))

    def test_the_generate_page_uses_the_signature(self):
        source = open(os.path.join(REPO_ROOT, "app_upgraded.py"), encoding="utf-8").read()
        self.assertIn("recipe_request_signature(", source)
        self.assertIn("should_generate(", source)
        self.assertIn('st.session_state.pop("regenerate_requested", False)', source)
        # the counter must sit inside the guarded block, not run on every rerun
        self.assertEqual(source.count("st.session_state.total_recipes += 1"), 1)


# ---------------------------------------------------------------------------
# 3. The non-food filter matches whole words only
# ---------------------------------------------------------------------------
class NonFoodFilterWholeWords(unittest.TestCase):
    def test_vegetable_is_kept(self):
        is_valid, message, cleaned = utils.validate_ingredients_list(["Vegetable", "Tomato"])

        self.assertTrue(is_valid)
        self.assertEqual(cleaned, ["Vegetable", "Tomato"])
        self.assertNotIn("Filtered", message)

    def test_other_words_containing_a_non_food_word_are_kept(self):
        for name in ("Vegetables", "Meatballs", "Cameraman cheese", "Flash-fried tofu"):
            with self.subTest(name=name):
                self.assertFalse(utils.is_non_food_item(name))

    def test_real_non_food_items_are_removed(self):
        is_valid, message, cleaned = utils.validate_ingredients_list(
            ["Plate", "Table", "Hand", "Tomato"]
        )

        self.assertTrue(is_valid)
        self.assertEqual(cleaned, ["Tomato"])
        self.assertIn("Filtered", message)

    def test_plurals_are_removed(self):
        is_valid, message, cleaned = utils.validate_ingredients_list(["plates", "camera", "Rice"])

        self.assertTrue(is_valid)
        self.assertEqual(cleaned, ["Rice"])

    def test_only_non_food_means_no_ingredients(self):
        is_valid, message, cleaned = utils.validate_ingredients_list(["Table", "Flash"])

        self.assertFalse(is_valid)
        self.assertEqual(cleaned, [])
        self.assertIn("No valid food items", message)


# ---------------------------------------------------------------------------
# 4. Freshness is never claimed without data
# ---------------------------------------------------------------------------
class HonestFreshness(unittest.TestCase):
    def test_expired_fish_is_not_called_fresh(self):
        result = utils.estimate_freshness("expired fish")

        self.assertNotIn("Fresh", result)
        self.assertIn("Unknown", result)

    def test_no_dates_means_unknown(self):
        for name in ("Fish", "Milk", "Rice", "something odd"):
            with self.subTest(name=name):
                result = utils.estimate_freshness(name)
                self.assertNotIn("Fresh", result)
                self.assertEqual(result, utils.UNKNOWN_FRESHNESS)

    def test_expiry_date_in_the_future_is_fresh(self):
        result = utils.estimate_freshness(
            "fish", expiry_date=TODAY + timedelta(days=3), today=TODAY
        )
        self.assertTrue(result.startswith("🟢"))
        self.assertIn("Fresh", result)

    def test_expiry_date_today_is_use_today(self):
        result = utils.estimate_freshness("milk", expiry_date=TODAY, today=TODAY)

        self.assertTrue(result.startswith("🟡"))
        self.assertNotIn("Fresh", result)

    def test_past_expiry_date_is_expired(self):
        result = utils.estimate_freshness(
            "fish", expiry_date=TODAY - timedelta(days=2), today=TODAY
        )

        self.assertTrue(result.startswith("🔴"))
        self.assertIn("Expired", result)
        self.assertNotIn("Fresh", result)

    def test_near_expiry_is_use_soon(self):
        result = utils.estimate_freshness(
            "milk", expiry_date=TODAY + timedelta(days=1), today=TODAY
        )
        self.assertTrue(result.startswith("🟡"))
        self.assertIn("Use Soon", result)

    def test_purchase_date_is_enough_to_estimate(self):
        fresh = utils.estimate_freshness(
            "milk", purchase_date=TODAY - timedelta(days=1), today=TODAY
        )
        old = utils.estimate_freshness(
            "milk", purchase_date=TODAY - timedelta(days=30), today=TODAY
        )

        self.assertTrue(fresh.startswith("🟢"))
        self.assertFalse(old.startswith("🟢"))
        self.assertNotIn("Fresh", old)

    def test_iso_date_strings_are_accepted(self):
        result = utils.estimate_freshness("milk", expiry_date="2026-12-30", today=TODAY)
        self.assertTrue(result.startswith("🟢"))

    def test_rubbish_dates_fall_back_to_unknown(self):
        self.assertEqual(utils.estimate_freshness("fish", expiry_date="soon"), utils.UNKNOWN_FRESHNESS)


# ---------------------------------------------------------------------------
# 5. Budget and cuisine are not sent when the user has not chosen
# ---------------------------------------------------------------------------
class NoUnchosenPreferences(unittest.TestCase):
    def test_unchosen_budget_and_cuisine_are_left_out(self):
        prompt = utils.build_recipe_prompt(["Tomato", "Onion"], None, "Any", "No Preference")

        self.assertNotIn("cuisine", prompt.lower())
        self.assertNotIn("budget", prompt.lower())
        self.assertNotIn("Make it Any", prompt)

    def test_chosen_budget_and_cuisine_are_sent(self):
        prompt = utils.build_recipe_prompt(["Tomato"], None, "Indian", "Under ₹100")

        self.assertIn("Make it Indian cuisine.", prompt)
        self.assertIn("Keep the ingredients within a tight budget.", prompt)

    def test_health_mode_sentinel_is_ignored(self):
        prompt = utils.build_recipe_prompt(["Tomato"], "None", "Any", "No Preference")
        self.assertNotIn("diet", prompt.lower())

    def test_health_mode_is_sent_when_chosen(self):
        prompt = utils.build_recipe_prompt(["Tomato"], "weight_loss", "Any", "No Preference")
        self.assertIn("weight loss diet", prompt)

    def test_generator_passes_none_for_unchosen_values(self):
        seen = {}

        def recorder(ingredients, health_mode=None, cuisine=None, budget=None):
            seen.update(health_mode=health_mode, cuisine=cuisine, budget=budget)
            return "a recipe prompt"

        with mock.patch.object(utils, "build_recipe_prompt", recorder), mock.patch.object(
            utils, "_request_recipe_text", return_value="RECIPE_NAME: Test\n" + "step " * 20
        ):
            result = utils.generate_recipe_with_fallback(
                object(), ["Tomato"], health_mode="None", cuisine="Any", budget="No Preference"
            )

        self.assertEqual(seen, {"health_mode": None, "cuisine": None, "budget": None})
        self.assertEqual(result["source"], "groq_api")

    def test_offline_recipe_gets_none_for_unchosen_budget(self):
        with mock.patch.object(utils, "get_fallback_recipe", return_value={"recipe": "x"}) as fb:
            utils.generate_recipe_with_fallback(
                None, ["Tomato"], health_mode="None", cuisine="Any", budget="No Preference"
            )

        _, kwargs = fb.call_args
        self.assertIsNone(kwargs.get("budget"))
        self.assertIsNone(kwargs.get("health_mode"))


# ---------------------------------------------------------------------------
# 6. Ingredient names are escaped before they reach unsafe_allow_html
# ---------------------------------------------------------------------------
class IngredientNamesAreEscaped(unittest.TestCase):
    def test_script_tag_is_escaped(self):
        markup = app_logic.ingredient_tags_html(["<script>alert(1)</script>"])

        self.assertNotIn("<script>", markup)
        self.assertIn("&lt;script&gt;", markup)

    def test_attribute_breakout_is_escaped(self):
        markup = app_logic.ingredient_tags_html(['" onmouseover="alert(1)'])

        self.assertNotIn('onmouseover="', markup)
        self.assertIn("&quot;", markup)

    def test_ampersand_and_angle_brackets(self):
        markup = app_logic.ingredient_tags_html(["Tomato & Onion", "5 < 6"])

        self.assertIn("Tomato &amp; Onion", markup)
        self.assertIn("5 &lt; 6", markup)

    def test_plain_names_are_unchanged(self):
        markup = app_logic.ingredient_tags_html(["Tomato"])

        self.assertEqual(markup, "<span class='ingredient-tag'>Tomato</span>")

    def test_the_app_escapes_through_the_helper(self):
        source = open(os.path.join(REPO_ROOT, "app_upgraded.py"), encoding="utf-8").read()
        self.assertIn("ingredient_tags_html(ingredients)", source)
        # the only value interpolated into that HTML block is the escaped markup
        tag_lines = [
            line
            for line in source.splitlines()
            if "ingredient-tag-wrap" in line and "st.markdown" in line
        ]
        self.assertEqual(len(tag_lines), 1)
        self.assertIn("{tags}", tag_lines[0])
        self.assertNotIn("ingredient}", tag_lines[0])


# ---------------------------------------------------------------------------
# Requirements are complete and pinned
# ---------------------------------------------------------------------------
class RequirementsArePinned(unittest.TestCase):
    def test_every_requirement_is_pinned_and_pandas_is_there(self):
        text = open(os.path.join(REPO_ROOT, "requirements.txt"), encoding="utf-8").read()
        lines = [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")]

        self.assertTrue(lines)
        for line in lines:
            with self.subTest(line=line):
                self.assertRegex(line, r"^[A-Za-z0-9._-]+==[0-9][0-9A-Za-z.*+!-]*$")

        names = {line.split("==")[0].lower() for line in lines}
        self.assertIn("pandas", names)
        for needed in ("streamlit", "pillow", "python-dotenv", "groq", "imagehash", "fpdf"):
            with self.subTest(needed=needed):
                self.assertIn(needed, names)


if __name__ == "__main__":
    unittest.main()
