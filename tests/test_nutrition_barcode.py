"""Tests for the nutrition estimate and the barcode lookup.

Run from the repo root:  python3 -m unittest tests.test_nutrition_barcode -v

The nutrition table is local and offline, so these tests never touch the
network. The barcode tests replace the HTTP call with a fake, so they check
parsing, error handling and caching without asking Open Food Facts anything.
"""
import json
import os
import sys
import tempfile
import unittest
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import barcode  # noqa: E402
import fallback_recipes  # noqa: E402
import nutrition  # noqa: E402
import nutrition_data  # noqa: E402


class NutritionTable(unittest.TestCase):
    def test_every_row_has_five_sane_numbers(self):
        for name, row in nutrition_data.NUTRITION_PER_100G.items():
            with self.subTest(ingredient=name):
                self.assertEqual(len(row), 5)
                for value in row:
                    self.assertGreaterEqual(value, 0)
                    self.assertLess(value, 1000)

    def test_calories_roughly_match_the_macros(self):
        # 4 kcal per gram of protein and carbs, 9 per gram of fat. A row that
        # drifts far from that is a typo, not a food.
        for name, (kcal, protein, carbs, fat, _fibre) in nutrition_data.NUTRITION_PER_100G.items():
            if name in {"salt", "water"}:
                continue
            expected = 4 * protein + 4 * (carbs - _fibre) + 9 * fat
            with self.subTest(ingredient=name):
                self.assertLess(abs(expected - kcal), max(90, 0.35 * kcal))

    def test_every_table_entry_has_a_portion(self):
        for name in nutrition_data.NUTRITION_PER_100G:
            self.assertIn(name, nutrition_data.DEFAULT_PORTION_G, name)

    def test_every_alias_points_at_a_real_ingredient(self):
        for key in nutrition_data.ALIASES:
            self.assertIn(key, nutrition_data.NUTRITION_PER_100G, key)


class IngredientMatching(unittest.TestCase):
    def test_common_indian_names_resolve(self):
        cases = {
            "aloo": "potato",
            "pyaz": "onion",
            "dahi": "curd",
            "jeera": "cumin",
            "haldi": "turmeric",
            "atta": "wheat flour",
            "chawal": "rice",
            "paneer cubes": "paneer",
            "basmati rice": "rice",
        }
        for name, expected in cases.items():
            with self.subTest(name=name):
                self.assertEqual(nutrition.match_ingredient(name), expected)

    def test_longer_names_win_over_shorter_ones(self):
        self.assertEqual(nutrition.match_ingredient("peanut butter"), "peanut butter")
        self.assertEqual(nutrition.match_ingredient("extra virgin olive oil"), "olive oil")
        self.assertEqual(nutrition.match_ingredient("coconut milk"), "coconut milk")

    def test_preparation_words_are_ignored(self):
        self.assertEqual(nutrition.match_ingredient("finely chopped onion"), "onion")
        self.assertEqual(nutrition.match_ingredient("boiled potatoes"), "potato")

    def test_unknown_ingredient_is_not_guessed(self):
        self.assertIsNone(nutrition.match_ingredient("kasuri methi"))
        self.assertIsNone(nutrition.match_ingredient(""))


class QuantityParsing(unittest.TestCase):
    def test_weights_and_volumes(self):
        cases = {
            "200 g paneer": 200.0,
            "200g paneer": 200.0,
            "1 kg rice": 1000.0,
            "500ml milk": 500.0,
            "1 tbsp oil": 15.0,
            "2 tsp sugar": 10.0,
            "1/2 cup curd": 120.0,
        }
        for line, grams in cases.items():
            with self.subTest(line=line):
                parsed = nutrition.parse_ingredient_line(line)
                self.assertAlmostEqual(parsed["grams"], grams, places=3)
                self.assertTrue(parsed["amount_given"])

    def test_counted_items_use_a_typical_portion(self):
        eggs = nutrition.parse_ingredient_line("3 eggs")
        self.assertEqual(eggs["key"], "egg")
        self.assertEqual(eggs["grams"], 150.0)
        self.assertFalse(eggs["amount_given"])

    def test_a_portion_word_is_part_of_the_name(self):
        parsed = nutrition.parse_ingredient_line("2 medium onions, chopped")
        self.assertEqual(parsed["key"], "onion")
        self.assertEqual(parsed["grams"], 200.0)

    def test_ranges_use_the_middle(self):
        parsed = nutrition.parse_ingredient_line("2-3 green chillies")
        self.assertEqual(parsed["key"], "green chilli")
        self.assertAlmostEqual(parsed["grams"], 12.5, places=2)

    def test_bracketed_offline_marker_still_matches(self):
        parsed = nutrition.parse_ingredient_line("(salt)")
        self.assertEqual(parsed["key"], "salt")

    def test_bullet_and_numbering_are_stripped(self):
        self.assertEqual(nutrition.parse_ingredient_line("- 2 tomatoes")["key"], "tomato")
        self.assertEqual(nutrition.parse_ingredient_line("1. 200g paneer")["key"], "paneer")

    def test_measure_word_without_a_number(self):
        parsed = nutrition.parse_ingredient_line("handful of coriander leaves")
        self.assertEqual(parsed["key"], "coriander leaves")
        self.assertEqual(parsed["grams"], 30.0)


class Estimate(unittest.TestCase):
    def test_total_is_the_sum_of_the_ingredients(self):
        result = nutrition.estimate(["100 g rice", "100 g paneer"], servings=2)
        rice = nutrition_data.NUTRITION_PER_100G["rice"]
        paneer = nutrition_data.NUTRITION_PER_100G["paneer"]
        self.assertTrue(result["ok"])
        self.assertEqual(result["total"]["kcal"], round(rice[0] + paneer[0]))
        self.assertEqual(result["per_serving"]["kcal"], round((rice[0] + paneer[0]) / 2))

    def test_unmatched_ingredients_are_reported_not_counted(self):
        result = nutrition.estimate(["100 g rice", "1 tbsp kasuri methi"], servings=1)
        self.assertEqual(len(result["matched"]), 1)
        self.assertEqual(result["unmatched"], ["kasuri methi"])
        self.assertIn("kasuri methi", result["note"])
        self.assertIn("1 of 2", result["note"])

    def test_nothing_matched_says_so(self):
        result = nutrition.estimate(["kasuri methi", "magic powder"])
        self.assertFalse(result["ok"])
        self.assertIn("no estimate", result["note"].lower())

    def test_servings_default_to_two_and_never_zero(self):
        self.assertEqual(nutrition.estimate(["100 g rice"])["servings"], 2)
        self.assertEqual(nutrition.estimate(["100 g rice"], servings=0)["servings"], 1)
        self.assertEqual(nutrition.estimate(["100 g rice"], servings="many")["servings"], 2)

    def test_empty_recipe_is_handled(self):
        result = nutrition.estimate([])
        self.assertFalse(result["ok"])
        self.assertEqual(result["total"]["kcal"], 0)


class RecipeIngredients(unittest.TestCase):
    def test_offline_recipe_dict_is_read(self):
        recipe = fallback_recipes.get_fallback_recipe(["rice", "yogurt", "onion"])
        lines = nutrition.ingredients_from_recipe(recipe)
        self.assertTrue(lines)
        result = nutrition.estimate_recipe(recipe)
        self.assertTrue(result["ok"])
        self.assertEqual(result["unmatched"], [])

    def test_model_text_is_read(self):
        recipe = {
            "recipe": (
                "RECIPE_NAME: Quick rice\n"
                "PREP_TIME: 15 min\n"
                "INGREDIENTS: 1 cup rice, 2 eggs, salt to taste\n"
                "STEPS: 1. Cook it"
            )
        }
        self.assertEqual(
            nutrition.ingredients_from_recipe(recipe),
            ["1 cup rice", "2 eggs", "salt to taste"],
        )
        result = nutrition.estimate_recipe(recipe)
        self.assertTrue(result["ok"])
        self.assertGreater(result["total"]["kcal"], 0)

    def test_markdown_heading_and_bullets_are_read(self):
        text = "**Ingredients:**\n- 200g paneer\n- 2 tomatoes\n\n**Steps:**\n1. mix"
        self.assertEqual(nutrition.ingredients_from_text(text), ["200g paneer", "2 tomatoes"])

    def test_stated_servings_are_used(self):
        self.assertEqual(nutrition.detect_servings("Serves 4 people"), 4)
        self.assertEqual(nutrition.detect_servings("2 servings"), 2)
        self.assertIsNone(nutrition.detect_servings("no serving words here"))
        recipe = {"recipe": "INGREDIENTS: 200 g rice\nServes 4"}
        self.assertEqual(nutrition.estimate_recipe(recipe)["servings"], 4)


class BarcodeInput(unittest.TestCase):
    def test_spaces_and_dashes_are_ignored(self):
        self.assertEqual(barcode.normalise_barcode(" 5449 000 000996 "), ("5449000000996", None))
        self.assertEqual(barcode.normalise_barcode("5449-000-000996"), ("5449000000996", None))

    def test_bad_input_is_explained(self):
        code, message = barcode.normalise_barcode("hello")
        self.assertIsNone(code)
        self.assertIn("digits", message)
        code, message = barcode.normalise_barcode("123")
        self.assertIsNone(code)
        self.assertIn("8 to 14", message)
        code, message = barcode.normalise_barcode("")
        self.assertIsNone(code)
        self.assertTrue(message)


class BarcodeParsing(unittest.TestCase):
    def test_per_100g_values_are_read(self):
        values = barcode.per_100g_from_nutriments({
            "energy-kcal_100g": 539,
            "proteins_100g": 6.3,
            "carbohydrates_100g": 57.5,
            "fat_100g": 30.9,
            "fiber_100g": 0,
        })
        self.assertEqual(values, {"kcal": 539.0, "protein": 6.3, "carbs": 57.5, "fat": 30.9, "fibre": 0.0})

    def test_kilojoules_are_converted_when_kcal_is_missing(self):
        values = barcode.per_100g_from_nutriments({"energy_100g": 418.4})
        self.assertAlmostEqual(values["kcal"], 100.0, places=1)

    def test_missing_nutrition_is_none(self):
        self.assertIsNone(barcode.per_100g_from_nutriments({}))
        self.assertIsNone(barcode.per_100g_from_nutriments(None))

    def test_successful_payload_becomes_a_product(self):
        payload = {
            "status": "success",
            "product": {
                "code": "5449000000996",
                "product_name": "Coca-Cola Original",
                "brands": "Coca-Cola, Other",
                "quantity": "330 ml",
                "nutriments": {"energy-kcal_100g": 44, "carbohydrates_100g": 10.9},
            },
        }
        result = barcode._result_from_payload("5449000000996", payload)
        self.assertTrue(result["ok"])
        self.assertEqual(result["name"], "Coca-Cola Original")
        self.assertEqual(result["brand"], "Coca-Cola")
        self.assertEqual(result["per_100g"]["kcal"], 44.0)

    def test_product_without_a_name_is_not_added(self):
        payload = {"status": "success", "product": {"code": "12345678"}}
        result = barcode._result_from_payload("12345678", payload)
        self.assertFalse(result["ok"])
        self.assertIn("Nothing was added", result["message"])


class BarcodeLookup(unittest.TestCase):
    def setUp(self):
        barcode.clear_memory_cache()
        self.tmp = tempfile.mkdtemp()
        self.cache_path = os.path.join(self.tmp, "cache.json")
        self.calls = []

    def _fetcher(self, payload):
        def fetch(code):
            self.calls.append(code)
            if isinstance(payload, Exception):
                raise payload
            return payload
        return fetch

    def test_found_product_is_returned(self):
        payload = {
            "status": "success",
            "product": {"product_name": "Amul Butter", "brands": "Amul",
                        "nutriments": {"energy-kcal_100g": 724}},
        }
        result = barcode.lookup_barcode("8901262010016", cache_path=self.cache_path,
                                        fetcher=self._fetcher(payload))
        self.assertTrue(result["ok"])
        self.assertEqual(result["name"], "Amul Butter")
        self.assertEqual(self.calls, ["8901262010016"])

    def test_unknown_barcode_says_so_plainly(self):
        payload = {"status": "failure", "errors": [{"id": "product_not_found"}]}
        result = barcode.lookup_barcode("8901058000994", cache_path=self.cache_path,
                                        fetcher=self._fetcher(payload))
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], "unknown")
        self.assertIn("not in the Open Food Facts database", result["message"])
        self.assertIn("Nothing was added", result["message"])

    def test_http_404_is_unknown(self):
        error = urllib.error.HTTPError("url", 404, "Not Found", {}, None)
        result = barcode.lookup_barcode("8901058000994", cache_path=self.cache_path,
                                        fetcher=self._fetcher(error))
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], "unknown")

    def test_network_failure_is_reported_and_not_cached(self):
        error = urllib.error.URLError("no network")
        result = barcode.lookup_barcode("8901262010016", cache_path=self.cache_path,
                                        fetcher=self._fetcher(error))
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], "network")
        self.assertIn("nothing was added", result["message"].lower())
        self.assertFalse(os.path.exists(self.cache_path) and
                         json.load(open(self.cache_path)).get("8901262010016"))

    def test_repeat_barcode_does_not_hit_the_network(self):
        payload = {"status": "success", "product": {"product_name": "Amul Butter"}}
        first = barcode.lookup_barcode("8901262010016", cache_path=self.cache_path,
                                       fetcher=self._fetcher(payload))
        self.assertFalse(first["cached"])
        second = barcode.lookup_barcode("8901262010016", cache_path=self.cache_path,
                                        fetcher=self._fetcher(payload))
        self.assertTrue(second["cached"])
        self.assertEqual(len(self.calls), 1)

    def test_cache_survives_a_restart(self):
        payload = {"status": "success", "product": {"product_name": "Amul Butter"}}
        barcode.lookup_barcode("8901262010016", cache_path=self.cache_path,
                               fetcher=self._fetcher(payload))
        barcode.clear_memory_cache()          # a fresh process has no memory cache
        result = barcode.lookup_barcode("8901262010016", cache_path=self.cache_path,
                                        fetcher=self._fetcher(payload))
        self.assertTrue(result["cached"])
        self.assertEqual(len(self.calls), 1)

    def test_expired_cache_is_refreshed(self):
        payload = {"status": "success", "product": {"product_name": "Amul Butter"}}
        barcode.lookup_barcode("8901262010016", cache_path=self.cache_path,
                               fetcher=self._fetcher(payload), now=1000.0)
        later = 1000.0 + barcode.FOUND_TTL_SECONDS + 1
        barcode.lookup_barcode("8901262010016", cache_path=self.cache_path,
                               fetcher=self._fetcher(payload), now=later)
        self.assertEqual(len(self.calls), 2)

    def test_use_cache_false_forces_a_fresh_read(self):
        payload = {"status": "success", "product": {"product_name": "Amul Butter"}}
        barcode.lookup_barcode("8901262010016", cache_path=self.cache_path,
                               fetcher=self._fetcher(payload))
        barcode.lookup_barcode("8901262010016", cache_path=self.cache_path,
                               fetcher=self._fetcher(payload), use_cache=False)
        self.assertEqual(len(self.calls), 2)

    def test_unwritable_cache_folder_does_not_break_the_lookup(self):
        payload = {"status": "success", "product": {"product_name": "Amul Butter"}}
        result = barcode.lookup_barcode(
            "8901262010016",
            cache_path="/proc/definitely-not-writable/cache.json",
            fetcher=self._fetcher(payload),
        )
        self.assertTrue(result["ok"])

    def test_ingredient_label_keeps_the_brand_once(self):
        self.assertEqual(
            barcode.ingredient_label({"ok": True, "name": "Lay's Classic", "brand": "PepsiCo"}),
            "Lay's Classic (PepsiCo)",
        )
        self.assertEqual(
            barcode.ingredient_label({"ok": True, "name": "Amul Butter", "brand": "Amul"}),
            "Amul Butter",
        )
        self.assertEqual(
            barcode.ingredient_label(
                {"ok": True, "name": "Coca-Cola Original", "brand": "COCA-COLA SERVICES SA/NV"}
            ),
            "Coca-Cola Original",
        )
        self.assertEqual(
            barcode.ingredient_label({"ok": True, "name": "Amul Butter", "brand": "amul"}),
            "Amul Butter",
        )
        self.assertEqual(barcode.ingredient_label({"ok": False}), "")


if __name__ == "__main__":
    unittest.main()
