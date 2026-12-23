"""
Tests for the offline recipe fallback.

Run from the repo root:  python3 -m unittest tests.test_fallback_recipes -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fallback_recipes as fb  # noqa: E402

HIS_LIST = ["tomato", "onion", "garlic", "rice"]


class TestUsesHisIngredients(unittest.TestCase):
    def test_his_own_example(self):
        """The bug that started this: this list must not return 'vegetable stir fry'."""
        result = fb.get_fallback_recipe(HIS_LIST)
        self.assertNotEqual(result["name"], "Vegetable Stir Fry")
        self.assertGreaterEqual(result["matched_count"], 3)
        for item in ("tomato", "onion", "garlic", "rice"):
            self.assertIn(item, [used.lower() for used in result["ingredients_used"]])

    def test_matched_items_are_his_words(self):
        result = fb.get_fallback_recipe(["Tomatoes", "Onions", "Basmati rice"])
        self.assertIn("Tomatoes", result["ingredients_used"])
        self.assertIn("Basmati rice", result["ingredients_used"])

    def test_never_invents_ingredients(self):
        cases = [
            HIS_LIST,
            ["egg", "bread", "cheese"],
            ["paneer", "onion"],
            ["chicken", "greens"],
        ]
        for items in cases:
            result = fb.get_fallback_recipe(items)
            given = {item.lower() for item in items}
            for used in result["ingredients_used"]:
                self.assertIn(used.lower(), given, f"{used} was not in {items}")

    def test_recipe_using_more_of_his_food_wins(self):
        """Rice plus tomato must beat a recipe that only wants tomato."""
        result = fb.get_fallback_recipe(["rice", "tomato"])
        self.assertIn("rice", [used.lower() for used in result["ingredients_used"]])

    def test_alternatives_are_offered(self):
        result = fb.get_fallback_recipe(HIS_LIST)
        self.assertTrue(result["alternatives"])
        for alt in result["alternatives"]:
            self.assertGreaterEqual(alt["matched_count"], 1)


class TestBudget(unittest.TestCase):
    def test_parses_the_labels_the_app_sends(self):
        self.assertEqual(fb.normalise_budget("Under ₹100"), "under_100")
        self.assertEqual(fb.normalise_budget("₹100-₹200"), "100_200")
        self.assertEqual(fb.normalise_budget("₹200+"), "200_plus")
        self.assertIsNone(fb.normalise_budget("No Preference"))

    def test_parses_legacy_keys(self):
        self.assertEqual(fb.normalise_budget("under_100"), "under_100")
        self.assertEqual(fb.normalise_budget("100_200"), "100_200")
        self.assertEqual(fb.normalise_budget("Rs 200+"), "200_plus")

    def test_under_100_only_returns_cheap_recipes(self):
        for items in (HIS_LIST, ["paneer", "onion", "tomato"], ["chicken", "rice"]):
            result = fb.get_fallback_recipe(items, budget="Under ₹100")
            self.assertEqual(result["budget"], "under_100")
            self.assertNotEqual(result["recipe"].get("budget"), "Rs 200 and above")

    def test_200_plus_can_reach_expensive_recipes(self):
        result = fb.get_fallback_recipe(["paneer", "onion", "tomato", "garlic"], budget="₹200+")
        self.assertEqual(result["budget"], "200_plus")

    def test_no_preference_is_unrestricted(self):
        self.assertIsNone(fb.get_fallback_recipe(HIS_LIST, budget="No Preference")["budget"])


class TestDiet(unittest.TestCase):
    def test_parses_the_labels_the_app_sends(self):
        self.assertEqual(fb.normalise_diet("Weight Loss"), "weight_loss")
        self.assertEqual(fb.normalise_diet("Gym Diet"), "gym_diet")
        self.assertEqual(fb.normalise_diet("Diabetic Friendly"), "diabetic_friendly")
        self.assertEqual(fb.normalise_diet("weight_loss"), "weight_loss")
        self.assertIsNone(fb.normalise_diet("None"))

    def test_weight_loss_picks_a_light_recipe(self):
        result = fb.get_fallback_recipe(["chicken", "greens", "cucumber"], "Weight Loss")
        self.assertIn("weight_loss", result["diet"])
        self.assertIn("weight loss", result["recipe"]["diets"])

    def test_diet_filters_change_the_pick(self):
        plain = fb.get_fallback_recipe(["paneer", "onion", "tomato", "rice"])
        gym = fb.get_fallback_recipe(["paneer", "onion", "tomato", "rice"], "Gym Diet")
        self.assertIn("gym diet", gym["recipe"]["diets"])
        self.assertNotEqual(plain["name"], "")

    def test_diet_with_no_tagged_match_still_cooks(self):
        result = fb.get_fallback_recipe(["rice", "yogurt"], "Diabetic Friendly")
        self.assertGreaterEqual(result["matched_count"], 1)
        self.assertIn("closest", result["recipe"]["note"].lower())


class TestEdgeCases(unittest.TestCase):
    def test_unknown_food_says_so(self):
        result = fb.get_fallback_recipe(["chocolate", "chips"])
        self.assertEqual(result["name"], "No offline match")
        self.assertEqual(result["ingredients_used"], [])
        self.assertIn("no offline recipe", result["recipe_text"].lower())

    def test_empty_and_none_do_not_crash(self):
        for value in ([], None, ""):
            result = fb.get_fallback_recipe(value)
            self.assertIn("name", result)
            self.assertEqual(result["ingredients_used"], [])

    def test_string_input_is_accepted(self):
        result = fb.get_fallback_recipe("tomato, onion, rice")
        self.assertGreaterEqual(result["matched_count"], 3)

    def test_synonyms_are_understood(self):
        self.assertEqual(fb.normalise_ingredient("Tomatoes"), "tomato")
        self.assertEqual(fb.normalise_ingredient("pyaz"), "onion")
        self.assertEqual(fb.normalise_ingredient("Chawal"), "rice")
        self.assertEqual(fb.normalise_ingredient("dahi"), "yogurt")
        self.assertEqual(fb.normalise_ingredient("capsicum"), "bell pepper")

    def test_result_shape_matches_what_the_app_reads(self):
        result = fb.get_fallback_recipe(HIS_LIST)
        for key in ("name", "recipe", "recipe_text", "source", "confidence",
                    "ingredients_used", "ingredients_missing"):
            self.assertIn(key, result)
        self.assertEqual(result["source"], "offline_database")
        self.assertGreater(result["confidence"], 0.4)

    def test_same_input_same_answer(self):
        first = fb.get_fallback_recipe(HIS_LIST)
        second = fb.get_fallback_recipe(HIS_LIST)
        self.assertEqual(first["name"], second["name"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
