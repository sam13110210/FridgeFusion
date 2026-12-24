"""Tests for the pantry: storage, shelf life, the countdown, and dates off a pack.

Run from the repo root:  python3 -m unittest tests.test_pantry -v

Everything here is offline. The pack reader is tested with a stubbed Groq
client, so the request shape, the reply parsing and every failure path are
checked without asking Groq anything. One test builds a pack label with a
printed date, the way a photo of a packet arrives, and runs it end to end into
the pantry.
"""
import base64
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import expiry_reader  # noqa: E402
import pantry  # noqa: E402
import utils  # noqa: E402

TODAY = date(2026, 12, 25)


# ---------------------------------------------------------------------------
# Stub Groq client
# ---------------------------------------------------------------------------
class StubCompletions:
    def __init__(self, reply=None, error=None):
        self.reply = reply
        self.error = error
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self.reply))]
        )


def stub_client(reply=None, error=None):
    completions = StubCompletions(reply=reply, error=error)
    return SimpleNamespace(chat=SimpleNamespace(completions=completions)), completions


def pack_reply(name="Amul Toned Milk", printed="12/03/27", kind="best_before", confidence=0.9):
    return json.dumps(
        {
            "item_name": name,
            "printed_date": printed,
            "date_kind": kind,
            "confidence": confidence,
        }
    )


FAKE_IMAGE = "A" * 400


# ---------------------------------------------------------------------------
# 1. Reading a printed date
# ---------------------------------------------------------------------------
class PrintedDates(unittest.TestCase):
    def check(self, text, expected):
        with self.subTest(printed=text):
            result = expiry_reader.parse_printed_date(text, today=TODAY)
            self.assertEqual(result["iso"], expected, result)

    def test_day_month_year(self):
        for text in (
            "12/03/27",
            "12-03-27",
            "12.03.27",
            "12/03/2027",
            "12-03-2027",
            "12.03.2027",
        ):
            self.check(text, "2027-03-12")

    def test_best_before_and_use_by_labels_are_stripped(self):
        for text in (
            "BEST BEFORE 12/03/27",
            "Best Before: 12-03-2027",
            "BEST BEFORE END 12.03.27",
            "USE BY 12/03/27",
            "Use Before 12/03/27",
            "EXP 12/03/27",
            "EXPIRY DATE 12/03/27",
            "Consume before 12/03/27",
        ):
            self.check(text, "2027-03-12")

    def test_month_and_year_only_is_the_last_day_of_that_month(self):
        self.check("05/2027", "2027-05-31")
        self.check("BEST BEFORE 05/2027", "2027-05-31")
        self.check("02/2028", "2028-02-29")  # leap year, not 30 February

    def test_month_names(self):
        self.check("12 JAN 2027", "2027-01-12")
        self.check("12-Jan-27", "2027-01-12")
        self.check("12 MARCH 2027", "2027-03-12")
        self.check("JAN 2027", "2027-01-31")
        self.check("MAR 2027", "2027-03-31")
        self.check("SEPT 2027", "2027-09-30")

    def test_year_month_day(self):
        self.check("2027-03-12", "2027-03-12")

    def test_month_first_when_the_day_cannot_be_a_month(self):
        result = expiry_reader.parse_printed_date("03/25/2027", today=TODAY)
        self.assertEqual(result["iso"], "2027-03-25")
        self.assertFalse(result["ambiguous"])

    def test_packed_and_expiry_together_is_read_at_the_expiry_end(self):
        self.check("MFG 01/12/26 EXP 12/06/27", "2027-06-12")
        self.check("PKD 01/12/26 BEST BEFORE 12/06/27", "2027-06-12")

    def test_two_digit_month_year(self):
        self.check("12/26", "2026-12-31")
        self.check("EXP 12/26", "2026-12-31")

    def test_no_year_gets_the_year_that_puts_it_next(self):
        result = expiry_reader.parse_printed_date("26/12", today=TODAY)
        self.assertEqual(result["iso"], "2026-12-26")
        self.assertTrue(result["ambiguous"])
        self.assertIn("No year", result["note"])

    def test_ambiguous_order_is_marked_and_explained(self):
        result = expiry_reader.parse_printed_date("03/04/27", today=TODAY)
        self.assertEqual(result["iso"], "2027-04-03")  # day first, as Indian packs print
        self.assertTrue(result["ambiguous"])
        self.assertIn("month first", result["note"])

    def test_a_day_over_twelve_is_not_ambiguous(self):
        result = expiry_reader.parse_printed_date("25/12/26", today=TODAY)
        self.assertEqual(result["iso"], "2026-12-25")
        self.assertFalse(result["ambiguous"])

    def test_wrong_format_and_impossible_dates_are_refused(self):
        for text in (
            "31/02/2027",  # not a real day in February
            "13/13/2027",  # no thirteenth month
            "32/01/2027",  # no thirty-second day
            "see pack",
            "use soon",
            "LOT 2A5",
            "",
            None,
        ):
            with self.subTest(printed=text):
                result = expiry_reader.parse_printed_date(text, today=TODAY)
                self.assertIsNone(result["iso"], result)

    def test_a_date_far_in_the_past_is_refused_rather_than_guessed(self):
        result = expiry_reader.parse_printed_date("12/03/1998", today=TODAY)
        self.assertIsNone(result["iso"])
        self.assertIn("too far from today", result["note"])

    def test_noise_around_the_date_does_not_stop_it(self):
        self.check("BATCH 2A5 12/03/27", "2027-03-12")
        self.check("12/03/27 23:59", "2027-03-12")
        self.check("Net wt 500 g  12/03/27", "2027-03-12")


# ---------------------------------------------------------------------------
# 2. Default shelf life
# ---------------------------------------------------------------------------
class ShelfLife(unittest.TestCase):
    def test_the_numbers_asked_for(self):
        expected = {
            "milk": 3,
            "paneer": 4,
            "curd": 5,
            "bread": 4,
            "eggs": 21,
            "onions": 14,
            "tomatoes": 5,
            "leafy_greens": 3,
        }
        for key, days in expected.items():
            with self.subTest(item=key):
                self.assertEqual(pantry.DEFAULT_SHELF_LIFE[key], days)

    def test_a_general_default_exists(self):
        self.assertGreater(pantry.GENERAL_SHELF_LIFE_DAYS, 0)
        self.assertEqual(pantry.shelf_life_days("Soy sauce")[0], pantry.GENERAL_SHELF_LIFE_DAYS)

    def test_names_people_actually_write(self):
        cases = {
            "Milk": "milk",
            "Amul Toned Milk 500 ml": "milk",
            "Doodh": "milk",
            "Paneer": "paneer",
            "Malai paneer": "paneer",
            "Curd": "curd",
            "Dahi": "curd",
            "Greek yogurt": "curd",
            "Brown bread": "bread",
            "Pav": "bread",
            "Eggs": "eggs",
            "6 anda": "eggs",
            "Onions": "onions",
            "Pyaz": "onions",
            "Tomatoes": "tomatoes",
            "Tamatar": "tomatoes",
            "Spinach": "leafy_greens",
            "Palak": "leafy_greens",
            "Coriander": "leafy_greens",
            "Spring onion": "leafy_greens",
        }
        for name, key in cases.items():
            with self.subTest(item=name):
                self.assertEqual(pantry.shelf_life_key(name), key)

    def test_something_unknown_uses_the_general_default(self):
        self.assertIsNone(pantry.shelf_life_key("Chicken"))
        self.assertEqual(
            pantry.shelf_life_days("Chicken")[0], pantry.GENERAL_SHELF_LIFE_DAYS
        )

    def test_default_expiry_counts_from_the_day_it_went_in(self):
        self.assertEqual(pantry.default_expiry("milk", date(2026, 12, 25)), "2026-12-28")
        self.assertEqual(pantry.default_expiry("eggs", date(2026, 12, 25)), "2027-01-15")

    def test_a_saved_default_wins(self):
        overrides = {"milk": 10, "general": 2}
        self.assertEqual(pantry.shelf_life_days("milk", overrides)[0], 10)
        self.assertEqual(pantry.shelf_life_days("Chicken", overrides)[0], 2)
        # A saved value for one item must not leak to another
        self.assertEqual(pantry.shelf_life_days("bread", overrides)[0], 4)

    def test_the_editable_table_covers_every_row(self):
        rows = pantry.shelf_life_table({"milk": 9})
        keys = [row["key"] for row in rows]
        self.assertEqual(
            keys,
            [
                "milk",
                "paneer",
                "curd",
                "bread",
                "eggs",
                "onions",
                "tomatoes",
                "leafy_greens",
                "general",
            ],
        )
        milk = next(row for row in rows if row["key"] == "milk")
        self.assertEqual(milk["days"], 9)
        self.assertEqual(milk["default_days"], 3)
        for row in rows:
            self.assertTrue(row["label"])


# ---------------------------------------------------------------------------
# 3. The countdown
# ---------------------------------------------------------------------------
class Countdown(unittest.TestCase):
    def test_days_left(self):
        self.assertEqual(pantry.days_left("2026-12-28", today=TODAY), 3)
        self.assertEqual(pantry.days_left("2026-12-25", today=TODAY), 0)
        self.assertEqual(pantry.days_left("2026-12-23", today=TODAY), -2)
        self.assertIsNone(pantry.days_left(None, today=TODAY))

    def test_wording_for_each_day(self):
        cases = {
            "2026-12-25": "goes off today, check it",
            "2026-12-26": "goes off tomorrow, check it",
            "2026-12-27": "2 days left, check it",
            "2026-12-28": "3 days left",
            "2026-12-24": "date passed yesterday, check it",
            "2026-12-22": "date passed 3 days ago, check it",
        }
        for expiry, label in cases.items():
            with self.subTest(expiry=expiry):
                self.assertEqual(pantry.countdown(expiry, today=TODAY)["label"], label)

    def test_two_days_is_the_flag_line(self):
        self.assertTrue(pantry.countdown("2026-12-27", today=TODAY)["flag"])
        self.assertTrue(pantry.countdown("2026-12-26", today=TODAY)["flag"])
        self.assertTrue(pantry.countdown("2026-12-20", today=TODAY)["flag"])
        self.assertFalse(pantry.countdown("2026-12-28", today=TODAY)["flag"])

    def test_an_item_without_a_date_is_not_flagged(self):
        row = pantry.countdown(None, today=TODAY)
        self.assertEqual(row["bucket"], "no_date")
        self.assertFalse(row["flag"])

    def test_the_wording_never_says_the_food_is_bad(self):
        wordings = []
        for offset in range(-30, 31):
            expiry = (TODAY + timedelta(days=offset)).isoformat()
            wordings.append(pantry.countdown(expiry, today=TODAY)["label"].lower())
        wordings.append(pantry.countdown(None, today=TODAY)["label"].lower())
        for wording in wordings:
            for word in pantry.SPOILAGE_WORDS:
                with self.subTest(wording=wording, word=word):
                    self.assertNotIn(word, wording)
            self.assertNotIn("expired", wording)
            self.assertNotIn("bad", wording)

    def test_describe_adds_the_countdown_to_an_item(self):
        row = pantry.describe({"name": "Milk", "expiry_on": "2026-12-26"}, today=TODAY)
        self.assertEqual(row["name"], "Milk")
        self.assertEqual(row["days_left"], 1)
        self.assertTrue(row["flag"])


# ---------------------------------------------------------------------------
# 4. Use these tonight
# ---------------------------------------------------------------------------
class UseTonight(unittest.TestCase):
    def items(self):
        return [
            {"name": "Milk", "expiry_on": "2026-12-26"},
            {"name": "Paneer", "expiry_on": "2026-12-25"},
            {"name": "Bread", "expiry_on": "2027-01-10"},
            {"name": "Onions", "expiry_on": None},
        ]

    def test_the_urgent_ones_come_first(self):
        rows = pantry.use_tonight(self.items(), today=TODAY)
        self.assertEqual([row["name"] for row in rows], ["Paneer", "Milk"])

    def test_when_nothing_is_urgent_the_soonest_few_are_offered(self):
        rows = pantry.use_tonight(
            [
                {"name": "Bread", "expiry_on": "2026-12-29"},
                {"name": "Curd", "expiry_on": "2026-12-30"},
            ],
            today=TODAY,
        )
        self.assertEqual([row["name"] for row in rows], ["Bread", "Curd"])

    def test_nothing_worth_using_up_gives_an_empty_list(self):
        self.assertEqual(
            pantry.use_tonight([{"name": "Bread", "expiry_on": "2027-06-01"}], today=TODAY),
            [],
        )
        self.assertEqual(pantry.use_tonight([], today=TODAY), [])

    def test_recipe_ingredients_put_the_expiring_ones_first(self):
        names = pantry.recipe_ingredients(self.items(), today=TODAY)
        self.assertEqual(names[:2], ["Paneer", "Milk"])
        self.assertIn("Bread", names)
        self.assertIn("Onions", names)

    def test_recipe_ingredients_stop_at_eight(self):
        many = [
            {"name": f"Item {index}", "expiry_on": (TODAY + timedelta(days=index)).isoformat()}
            for index in range(20)
        ]
        self.assertEqual(len(pantry.recipe_ingredients(many, today=TODAY)), 8)


# ---------------------------------------------------------------------------
# 5. Storage
# ---------------------------------------------------------------------------
class Storage(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.folder.name, "pantry.db")
        self.store = pantry.PantryStore(self.path)

    def tearDown(self):
        self.folder.cleanup()

    def test_add_and_read_back_every_field(self):
        item = self.store.add(
            "Paneer",
            quantity="200 g",
            added_on=date(2026, 12, 25),
            expiry=date(2026, 12, 29),
            expiry_source="printed",
            note="read from the pack",
        )
        self.assertEqual(item["name"], "Paneer")
        self.assertEqual(item["quantity"], "200 g")
        self.assertEqual(item["added_on"], "2026-12-25")
        self.assertEqual(item["expiry_on"], "2026-12-29")
        self.assertEqual(item["expiry_source"], "printed")
        self.assertEqual(item["note"], "read from the pack")
        self.assertEqual(self.store.get(item["id"])["name"], "Paneer")

    def test_a_name_is_required(self):
        with self.assertRaises(ValueError):
            self.store.add("   ")

    def test_it_survives_a_new_page_and_a_refresh(self):
        self.store.add("Milk", expiry="2026-12-28")
        # A refresh or a page change builds the store again from the same file
        reopened = pantry.PantryStore(self.path)
        self.assertEqual([item["name"] for item in reopened.items()], ["Milk"])

    def test_items_are_ordered_by_date_and_undated_last(self):
        self.store.add("No date", expiry=None)
        self.store.add("Later", expiry="2027-01-05")
        self.store.add("Soon", expiry="2026-12-26")
        self.assertEqual(
            [item["name"] for item in self.store.items()],
            ["Soon", "Later", "No date"],
        )

    def test_update_and_remove(self):
        item = self.store.add("Curd", expiry="2026-12-30")
        self.store.update(item["id"], quantity="400 g", expiry_on="2027-01-02")
        changed = self.store.get(item["id"])
        self.assertEqual(changed["quantity"], "400 g")
        self.assertEqual(changed["expiry_on"], "2027-01-02")
        self.assertTrue(self.store.remove(item["id"]))
        self.assertIsNone(self.store.get(item["id"]))
        self.assertFalse(self.store.remove(9999))

    def test_an_unknown_field_cannot_be_written(self):
        item = self.store.add("Milk")
        with self.assertRaises(ValueError):
            self.store.update(item["id"], nonsense="x")

    def test_a_blank_expiry_clears_the_date(self):
        item = self.store.add("Milk", expiry="2026-12-28")
        self.store.update(item["id"], expiry_on=None)
        self.assertIsNone(self.store.get(item["id"])["expiry_on"])

    def test_shelf_life_overrides_are_saved_and_read(self):
        self.store.set_shelf_life_overrides({"milk": 9, "general": 2})
        self.assertEqual(self.store.shelf_life_overrides(), {"milk": 9, "general": 2})
        # A blank number resets that row to the built-in value
        self.store.set_shelf_life_overrides({"milk": None})
        self.assertEqual(self.store.shelf_life_overrides(), {"general": 2})
        self.assertEqual(pantry.shelf_life_days("milk", self.store.shelf_life_overrides())[0], 3)

    def test_export_then_import_gives_the_same_pantry(self):
        self.store.add("Milk", quantity="500 ml", expiry="2026-12-28", expiry_source="printed")
        self.store.add("Onions", expiry="2027-01-08")
        self.store.set_shelf_life_overrides({"bread": 6})
        exported = self.store.export_json()
        payload = json.loads(exported)
        self.assertEqual(payload["kind"], "pantry")
        self.assertEqual(len(payload["items"]), 2)
        self.assertEqual(payload["shelf_life"], {"bread": 6})

        other_path = os.path.join(self.folder.name, "restored.db")
        restored = pantry.PantryStore(other_path)
        report = restored.import_json(exported)
        self.assertEqual(report["imported"], 2)
        self.assertEqual(report["skipped"], 0)
        self.assertEqual(restored.shelf_life_overrides(), {"bread": 6})
        self.assertEqual(
            [(item["name"], item["quantity"], item["expiry_on"]) for item in restored.items()],
            [("Milk", "500 ml", "2026-12-28"), ("Onions", None, "2027-01-08")],
        )

    def test_import_merges_or_replaces(self):
        self.store.add("Milk", expiry="2026-12-28")
        incoming = json.dumps({"items": [{"name": "Bread", "expiry_on": "2026-12-29"}]})
        self.store.import_json(incoming, mode="merge")
        self.assertEqual(self.store.count(), 2)
        self.store.import_json(incoming, mode="replace")
        self.assertEqual([item["name"] for item in self.store.items()], ["Bread"])

    def test_a_file_that_is_not_a_pantry_is_reported_not_crashed(self):
        self.assertEqual(self.store.import_json("not json at all")["error"], "That file is not readable as JSON.")
        self.assertEqual(
            self.store.import_json('{"hello": "world"}')["error"],
            "The file has no list of pantry items in it.",
        )
        self.assertEqual(self.store.count(), 0)

    def test_one_bad_row_does_not_throw_away_the_file(self):
        incoming = json.dumps(
            {
                "items": [
                    {"name": "Milk", "expiry_on": "2026-12-28"},
                    {"quantity": "no name"},
                    "not an item",
                    {"name": "Bread", "expiry_on": "next tuesday"},
                ]
            }
        )
        report = self.store.import_json(incoming)
        self.assertEqual(report["imported"], 2)
        self.assertEqual(report["skipped"], 2)
        self.assertEqual(len(report["problems"]), 3)
        bread = [item for item in self.store.items() if item["name"] == "Bread"][0]
        self.assertIsNone(bread["expiry_on"])

    def test_bytes_from_a_downloaded_file_are_accepted(self):
        incoming = json.dumps({"items": [{"name": "Eggs", "expiry_on": "2027-01-15"}]}).encode()
        self.assertEqual(self.store.import_json(incoming)["imported"], 1)


# ---------------------------------------------------------------------------
# 6. Reading a pack photo
# ---------------------------------------------------------------------------
class PackReader(unittest.TestCase):
    def test_a_readable_date_comes_back_as_a_date(self):
        client, completions = stub_client(pack_reply())
        result = expiry_reader.read_pack_date(client, FAKE_IMAGE)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["item_name"], "Amul Toned Milk")
        self.assertEqual(result["printed_date"], "12/03/27")
        self.assertEqual(result["date"], "2027-03-12")
        self.assertTrue(result["ambiguous"])
        self.assertIn("12 March 2027", result["message"])
        self.assertEqual(result["date_kind"], "best_before")

    def test_the_request_is_the_one_the_vision_model_expects(self):
        client, completions = stub_client(pack_reply())
        expiry_reader.read_pack_date(client, FAKE_IMAGE)
        call = completions.calls[0]
        self.assertEqual(call["model"], utils.VISION_MODEL)
        self.assertEqual(call["response_format"], {"type": "json_object"})
        parts = call["messages"][0]["content"]
        self.assertEqual(parts[0]["type"], "text")
        self.assertIn("printed", parts[0]["text"])
        self.assertEqual(parts[1]["type"], "image_url")
        self.assertTrue(parts[1]["image_url"]["url"].startswith("data:image/jpeg;base64,"))

    def test_a_reply_wrapped_in_markdown_is_still_read(self):
        client, _ = stub_client("```json\n" + pack_reply(printed="05/2027") + "\n```")
        result = expiry_reader.read_pack_date(client, FAKE_IMAGE)
        self.assertTrue(result["ok"])
        self.assertEqual(result["date"], "2027-05-31")

    def test_no_readable_date_says_so_and_leaves_the_date_empty(self):
        client, _ = stub_client(
            json.dumps(
                {
                    "item_name": "Britannia Bread",
                    "printed_date": "",
                    "date_kind": "none",
                    "confidence": 0.0,
                }
            )
        )
        result = expiry_reader.read_pack_date(client, FAKE_IMAGE)
        self.assertTrue(result["ok"])
        self.assertIsNone(result["date"])
        self.assertIn("No printed date", result["message"])
        self.assertIn("default shelf life", result["message"])

    def test_a_date_in_a_shape_it_cannot_read_says_so(self):
        client, _ = stub_client(pack_reply(printed="see the flap"))
        result = expiry_reader.read_pack_date(client, FAKE_IMAGE)
        self.assertTrue(result["ok"])
        self.assertIsNone(result["date"])
        self.assertIn("not a date this app can read", result["message"])

    def test_a_packing_date_is_not_taken_as_an_expiry_date(self):
        client, _ = stub_client(
            json.dumps(
                {
                    "item_name": "Britannia Brown Bread",
                    "printed_date": "01/12/26",
                    "date_kind": "packed_on",
                    "confidence": 0.8,
                }
            )
        )
        result = expiry_reader.read_pack_date(client, FAKE_IMAGE)
        self.assertTrue(result["ok"])
        self.assertIsNone(result["date"])
        self.assertEqual(result["packed_on"], "2026-12-01")
        self.assertIn("the pack was made", result["message"])

    def test_a_wrong_format_is_named_rather_than_silently_dropped(self):
        client, _ = stub_client(pack_reply(printed="31/02/2027"))
        result = expiry_reader.read_pack_date(client, FAKE_IMAGE)
        self.assertTrue(result["ok"])
        self.assertIsNone(result["date"])
        self.assertIn("31/02/2027", result["message"])

    def test_an_unreadable_reply_is_a_failure_not_a_date(self):
        client, _ = stub_client("I could not see the packet clearly.")
        result = expiry_reader.read_pack_date(client, FAKE_IMAGE)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "unparsable")
        self.assertIsNone(result["date"])

    def test_an_empty_reply_is_a_failure(self):
        client, _ = stub_client("")
        result = expiry_reader.read_pack_date(client, FAKE_IMAGE)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "empty_reply")

    def test_a_rate_limit_is_reported_in_plain_words(self):
        client, _ = stub_client(error=RuntimeError("429 rate limit reached"))
        result = expiry_reader.read_pack_date(client, FAKE_IMAGE)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "rate_limit")
        self.assertIn("type the date", result["message"])

    def test_a_timeout_is_reported_in_plain_words(self):
        client, _ = stub_client(error=RuntimeError("Request timed out"))
        result = expiry_reader.read_pack_date(client, FAKE_IMAGE)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "timeout")

    def test_no_api_key_is_a_failure_with_an_alternative(self):
        result = expiry_reader.read_pack_date(None, FAKE_IMAGE)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "no_client")
        self.assertIn("type the date", result["message"])

    def test_an_unusable_photo_is_refused_before_calling_groq(self):
        client, completions = stub_client(pack_reply())
        result = expiry_reader.read_pack_date(client, "short")
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "bad_image")
        self.assertEqual(completions.calls, [])


# ---------------------------------------------------------------------------
# 7. A pack label, end to end into the pantry
# ---------------------------------------------------------------------------
def pack_label_image(text="BEST BEFORE 12/03/27"):
    """A picture of a packet label with a printed date on it, as a JPEG."""
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (640, 400), (248, 246, 240))
    draw = ImageDraw.Draw(image)
    draw.rectangle([20, 20, 620, 380], outline=(60, 60, 60), width=3)
    draw.text((50, 60), "AMUL TONED MILK", fill=(20, 20, 20))
    draw.text((50, 110), "Net wt 500 ml   MRP Rs 28.00", fill=(60, 60, 60))
    draw.text((50, 300), text, fill=(20, 20, 20))
    draw.text((50, 340), "FSSAI 10012011000123", fill=(90, 90, 90))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=90)
    return buffer.getvalue()


class PackPhotoEndToEnd(unittest.TestCase):
    def test_a_pack_with_a_printed_date_lands_in_the_pantry(self):
        photo = pack_label_image()
        self.assertGreater(len(photo), 2000)
        encoded = base64.b64encode(photo).decode()

        # What the vision model returns for that label
        client, completions = stub_client(pack_reply())
        result = expiry_reader.read_pack_date(client, encoded)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["date"], "2027-03-12")
        self.assertTrue(completions.calls[0]["messages"][0]["content"][1]["image_url"]["url"])

        with tempfile.TemporaryDirectory() as folder:
            store = pantry.PantryStore(os.path.join(folder, "pantry.db"))
            store.add(
                name=result["item_name"],
                added_on=date(2026, 12, 25),
                expiry=result["date"],
                expiry_source="printed",
            )
            item = store.items()[0]
            self.assertEqual(item["name"], "Amul Toned Milk")
            self.assertEqual(item["expiry_on"], "2027-03-12")
            self.assertEqual(item["expiry_source"], "printed")
            self.assertEqual(pantry.days_left(item["expiry_on"], today=TODAY), 77)

    def test_a_pack_with_no_readable_date_falls_back_to_the_default(self):
        client, _ = stub_client(
            json.dumps(
                {"item_name": "Paneer", "printed_date": "", "date_kind": "none", "confidence": 0.0}
            )
        )
        result = expiry_reader.read_pack_date(client, base64.b64encode(pack_label_image()).decode())
        self.assertIsNone(result["date"])

        with tempfile.TemporaryDirectory() as folder:
            store = pantry.PantryStore(os.path.join(folder, "pantry.db"))
            fallback = pantry.default_expiry(result["item_name"], date(2026, 12, 25))
            self.assertEqual(fallback, "2026-12-29")  # paneer, 4 days
            store.add(name=result["item_name"], added_on="2026-12-25", expiry=fallback)
            item = store.items()[0]
            self.assertEqual(item["expiry_source"], "default")
            self.assertEqual(pantry.countdown(item["expiry_on"], today=TODAY)["label"], "4 days left")


if __name__ == "__main__":
    unittest.main()
