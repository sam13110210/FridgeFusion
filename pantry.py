"""The pantry: what is in the kitchen, when it goes off, and what to cook first.

This module holds the rules, not the screens, so they can be tested without a
browser. Items are stored in a local SQLite file.

Where that file lives matters, so it is worth being plain about it: it sits
inside the app's own folder, which means it survives moving between pages and a
browser refresh, and it is wiped whenever Streamlit Community Cloud rebuilds
the app (a redeploy, or the container restarting). It is a file, not an
account. That is why the pantry can be exported to JSON and imported again.

Nothing here ever says food has spoiled. A date passing is a fact; whether the
food is still good is not something this app can know, so the wording stays on
the date and asks the user to check.
"""

import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta

ISO_DATE = "%Y-%m-%d"

DEFAULT_DB_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "data", "pantry.db"
)

# Days a fridge or shelf usually keeps each thing. These are used only when a
# pack carries no readable date, and every one of them can be changed in the
# app: the saved overrides win over the numbers below.
DEFAULT_SHELF_LIFE = {
    "milk": 3,
    "paneer": 4,
    "curd": 5,
    "bread": 4,
    "eggs": 21,
    "onions": 14,
    "tomatoes": 5,
    "leafy_greens": 3,
}

# Anything the table above does not recognise.
GENERAL_SHELF_LIFE_DAYS = 5

SHELF_LIFE_LABELS = {
    "milk": "Milk",
    "paneer": "Paneer",
    "curd": "Curd / yogurt",
    "bread": "Bread",
    "eggs": "Eggs",
    "onions": "Onions",
    "tomatoes": "Tomatoes",
    "leafy_greens": "Leafy greens",
    "general": "Anything else",
}

# Words that point at a row in the table. Indian kitchen names are included
# because that is what the labels and the users say.
SHELF_LIFE_ALIASES = {
    "milk": ("milk", "doodh", "buttermilk", "chaas", "lassi"),
    "paneer": ("paneer", "cottage cheese"),
    "curd": ("curd", "curds", "yogurt", "yoghurt", "dahi", "raita"),
    "bread": ("bread", "breads", "pav", "bun", "buns", "loaf", "toast"),
    "eggs": ("egg", "eggs", "anda", "ande", "omelette"),
    "onions": ("onion", "onions", "pyaz", "pyaaz", "shallot", "shallots"),
    "tomatoes": ("tomato", "tomatoes", "tamatar", "cherry tomato"),
    "leafy_greens": (
        "spinach",
        "palak",
        "lettuce",
        "coriander",
        "dhaniya",
        "methi",
        "fenugreek",
        "mint",
        "pudina",
        "kale",
        "arugula",
        "rocket",
        "greens",
        "leafy greens",
        "spring onion",
        "spring onions",
        "cabbage",
        "amaranth",
        "chaulai",
        "sarson",
        "mustard greens",
    ),
}

# Longest alias first, so "spring onion" is a leafy green and not an onion.
_ALIAS_INDEX = sorted(
    (
        (alias, key)
        for key, aliases in SHELF_LIFE_ALIASES.items()
        for alias in aliases
    ),
    key=lambda pair: len(pair[0]),
    reverse=True,
)

# Within this many days an item is flagged on screen and leads "use these tonight".
FLAG_WITHIN_DAYS = 2

# Words that would claim something about the food itself rather than its date.
# Kept here so a test can hold the wording to it.
SPOILAGE_WORDS = ("spoiled", "spoilt", "rotten", "gone bad", "unsafe", "mouldy", "moldy")

SCHEMA = """
CREATE TABLE IF NOT EXISTS pantry_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    quantity TEXT,
    added_on TEXT NOT NULL,
    expiry_on TEXT,
    expiry_source TEXT NOT NULL DEFAULT 'default',
    shelf_life_days INTEGER,
    note TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pantry_settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""

ITEM_FIELDS = (
    "name",
    "quantity",
    "added_on",
    "expiry_on",
    "expiry_source",
    "shelf_life_days",
    "note",
)


# ---------------------------------------------------------------------------
# Dates
# ---------------------------------------------------------------------------
def to_date(value):
    """A date from a date, a datetime or an ISO date string; None otherwise."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value).strip()[:10], ISO_DATE).date()
    except ValueError:
        return None


def to_iso(value):
    """The ISO date string for a date-like value, or None."""
    day = to_date(value)
    return day.strftime(ISO_DATE) if day else None


def days_left(expiry, today=None):
    """Whole days from today until the date on the pack (negative once past)."""
    expiry_date = to_date(expiry)
    if not expiry_date:
        return None
    return (expiry_date - (to_date(today) or date.today())).days


def countdown(expiry, today=None):
    """The days-left line for one item, and whether it is close enough to flag.

    The wording talks about the date only. It never says the food is bad,
    because the app cannot know that from a date.
    """
    days = days_left(expiry, today)
    if days is None:
        return {
            "days_left": None,
            "bucket": "no_date",
            "label": "no date on it",
            "flag": False,
        }
    if days < 0:
        missed = abs(days)
        when = "yesterday" if missed == 1 else f"{missed} days ago"
        return {
            "days_left": days,
            "bucket": "past",
            "label": f"date passed {when}, check it",
            "flag": True,
        }
    if days == 0:
        return {
            "days_left": 0,
            "bucket": "today",
            "label": "goes off today, check it",
            "flag": True,
        }
    if days == 1:
        return {
            "days_left": 1,
            "bucket": "tomorrow",
            "label": "goes off tomorrow, check it",
            "flag": True,
        }
    if days <= FLAG_WITHIN_DAYS:
        return {
            "days_left": days,
            "bucket": "soon",
            "label": f"{days} days left, check it",
            "flag": True,
        }
    word = "day" if days == 1 else "days"
    return {
        "days_left": days,
        "bucket": "ok",
        "label": f"{days} {word} left",
        "flag": False,
    }


def describe(item, today=None):
    """One stored item with its countdown worked out."""
    row = dict(item or {})
    row.update(countdown(row.get("expiry_on"), today))
    return row


# ---------------------------------------------------------------------------
# Default shelf life
# ---------------------------------------------------------------------------
def _normalise_name(name):
    text = str(name or "").lower()
    text = text.replace("\u2019", "'").replace("\u2013", "-").replace("\u2014", "-")
    text = re.sub(r"[^a-z0-9' ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def shelf_life_key(name):
    """Which row of the default table this item belongs to, if any."""
    text = _normalise_name(name)
    if not text:
        return None
    words = set(re.findall(r"[a-z]+", text))
    for alias, key in _ALIAS_INDEX:
        if " " in alias:
            if re.search(rf"(?<![a-z]){re.escape(alias)}(?![a-z])", text):
                return key
        elif alias in words:
            return key
    return None


def shelf_life_days(name, overrides=None):
    """(days, key) for this item. The saved override wins over the default."""
    overrides = overrides or {}
    key = shelf_life_key(name)
    if key:
        saved = _positive_int(overrides.get(key))
        if saved:
            return saved, key
        return DEFAULT_SHELF_LIFE[key], key
    saved = _positive_int(overrides.get("general"))
    if saved:
        return saved, None
    return GENERAL_SHELF_LIFE_DAYS, None


def _positive_int(value):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def default_expiry(name, added_on=None, overrides=None):
    """The expiry a default shelf life gives an item added on a date."""
    added = to_date(added_on) or date.today()
    days, _key = shelf_life_days(name, overrides)
    return (added + timedelta(days=days)).strftime(ISO_DATE)


def shelf_life_table(overrides=None):
    """Every row of the default table, with the value actually in use."""
    overrides = overrides or {}
    rows = []
    for key in list(DEFAULT_SHELF_LIFE) + ["general"]:
        days, _ = shelf_life_days(
            "anything at all" if key == "general" else key, overrides
        )
        rows.append(
            {
                "key": key,
                "label": SHELF_LIFE_LABELS.get(key, key.replace("_", " ").title()),
                "days": days,
                "default_days": (
                    GENERAL_SHELF_LIFE_DAYS
                    if key == "general"
                    else DEFAULT_SHELF_LIFE[key]
                ),
            }
        )
    return rows


# ---------------------------------------------------------------------------
# What to cook
# ---------------------------------------------------------------------------
def use_tonight(items, today=None, limit=6):
    """The items to use up first, most urgent first.

    Items within FLAG_WITHIN_DAYS of their date lead. When none are that close,
    the soonest few are offered instead, and when nothing has a date the list is
    empty rather than made up.
    """
    dated = [describe(item, today) for item in items or []]
    dated = [row for row in dated if row["days_left"] is not None]
    dated.sort(key=lambda row: (row["days_left"], str(row.get("name", "")).lower()))
    flagged = [row for row in dated if row["days_left"] <= FLAG_WITHIN_DAYS]
    if flagged:
        return flagged[:limit]
    soon = [row for row in dated if row["days_left"] <= 5]
    return soon[:limit]


def recipe_ingredients(items, today=None, limit=8):
    """Ingredient names for a recipe, the ones closest to their date first."""
    dated = [describe(item, today) for item in items or []]
    dated.sort(
        key=lambda row: (
            row["days_left"] is None,
            row["days_left"] if row["days_left"] is not None else 0,
            str(row.get("name", "")).lower(),
        )
    )
    names = []
    seen = set()
    for row in dated:
        name = str(row.get("name") or "").strip()
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        names.append(name)
        if len(names) >= limit:
            break
    return names


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------
class PantryStore:
    """The pantry and the shelf-life settings, in one SQLite file.

    A connection is opened per call, which keeps it safe across Streamlit's
    reruns and across two tabs. The file survives navigation and a refresh and
    does not survive a redeploy; see the module docstring.
    """

    def __init__(self, path=None):
        self.path = path or os.getenv("PANTRY_DB_PATH") or DEFAULT_DB_PATH
        self.init()

    # -- plumbing ----------------------------------------------------------
    def _connect(self):
        folder = os.path.dirname(os.path.abspath(self.path))
        if folder:
            os.makedirs(folder, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        return connection

    def _read(self, sql, params=()):
        with closing(self._connect()) as connection:
            return connection.execute(sql, params).fetchall()

    def _write(self, sql, params=()):
        with closing(self._connect()) as connection, connection:
            cursor = connection.execute(sql, params)
            return cursor

    def init(self):
        with closing(self._connect()) as connection, connection:
            connection.executescript(SCHEMA)
        return self

    # -- items -------------------------------------------------------------
    def add(
        self,
        name,
        quantity=None,
        added_on=None,
        expiry=None,
        expiry_source="default",
        shelf_life_days=None,
        note=None,
    ):
        """Store one item and return it as stored."""
        clean_name = str(name or "").strip()
        if not clean_name:
            raise ValueError("A pantry item needs a name")
        added = to_iso(added_on) or date.today().strftime(ISO_DATE)
        expiry_iso = to_iso(expiry)
        source = expiry_source or ("printed" if expiry_iso else "default")
        cursor = self._write(
            "INSERT INTO pantry_items"
            " (name, quantity, added_on, expiry_on, expiry_source, shelf_life_days, note, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                clean_name,
                str(quantity).strip() if quantity not in (None, "") else None,
                added,
                expiry_iso,
                source,
                _positive_int(shelf_life_days),
                str(note).strip() if note else None,
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        return self.get(cursor.lastrowid)

    def get(self, item_id):
        rows = self._read("SELECT * FROM pantry_items WHERE id = ?", (item_id,))
        return dict(rows[0]) if rows else None

    def items(self):
        """Everything in the pantry, soonest date first, undated items last."""
        rows = self._read(
            "SELECT * FROM pantry_items"
            " ORDER BY (expiry_on IS NULL), expiry_on, added_on, lower(name)"
        )
        return [dict(row) for row in rows]

    def update(self, item_id, **fields):
        """Change some fields of one item. Unknown fields are refused."""
        updates = {}
        for key, value in fields.items():
            if key not in ITEM_FIELDS:
                raise ValueError(f"Cannot change {key!r} on a pantry item")
            if key in ("added_on", "expiry_on"):
                updates[key] = to_iso(value)
            elif key == "shelf_life_days":
                updates[key] = _positive_int(value)
            elif key == "name":
                clean = str(value or "").strip()
                if not clean:
                    raise ValueError("A pantry item needs a name")
                updates[key] = clean
            else:
                updates[key] = None if value in (None, "") else str(value).strip()
        if not updates:
            return self.get(item_id)
        assignments = ", ".join(f"{key} = ?" for key in updates)
        params = list(updates.values()) + [item_id]
        self._write(f"UPDATE pantry_items SET {assignments} WHERE id = ?", params)
        return self.get(item_id)

    def remove(self, item_id):
        cursor = self._write("DELETE FROM pantry_items WHERE id = ?", (item_id,))
        return cursor.rowcount > 0

    def clear(self):
        cursor = self._write("DELETE FROM pantry_items")
        return cursor.rowcount

    def count(self):
        rows = self._read("SELECT COUNT(*) AS total FROM pantry_items")
        return int(rows[0]["total"]) if rows else 0

    # -- settings ----------------------------------------------------------
    def get_setting(self, key, default=None):
        rows = self._read("SELECT value FROM pantry_settings WHERE key = ?", (key,))
        return rows[0]["value"] if rows else default

    def set_setting(self, key, value):
        self._write(
            "INSERT INTO pantry_settings (key, value) VALUES (?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )

    def shelf_life_overrides(self):
        """The saved shelf-life numbers, as {key: days}."""
        rows = self._read(
            "SELECT key, value FROM pantry_settings WHERE key LIKE 'shelf_life:%'"
        )
        overrides = {}
        for row in rows:
            days = _positive_int(row["value"])
            if days:
                overrides[row["key"].split(":", 1)[1]] = days
        return overrides

    def set_shelf_life_overrides(self, values):
        """Save edited shelf-life numbers; a None or blank value resets a row."""
        saved = 0
        for key, value in (values or {}).items():
            days = _positive_int(value)
            if days:
                self.set_setting(f"shelf_life:{key}", days)
                saved += 1
            else:
                self._write(
                    "DELETE FROM pantry_settings WHERE key = ?", (f"shelf_life:{key}",)
                )
        return saved

    # -- moving the pantry in and out --------------------------------------
    def export_dict(self):
        """Everything needed to rebuild this pantry somewhere else."""
        return {
            "app": "FridgeFusion",
            "kind": "pantry",
            "version": 1,
            "exported_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
            "shelf_life": self.shelf_life_overrides(),
            "items": [
                {
                    "name": item["name"],
                    "quantity": item["quantity"],
                    "added_on": item["added_on"],
                    "expiry_on": item["expiry_on"],
                    "expiry_source": item["expiry_source"],
                    "shelf_life_days": item["shelf_life_days"],
                    "note": item["note"],
                }
                for item in self.items()
            ],
        }

    def export_json(self, indent=2):
        return json.dumps(self.export_dict(), indent=indent, ensure_ascii=False)

    def import_json(self, text, mode="merge"):
        """Read an exported pantry back in.

        ``mode="merge"`` adds to what is already there; ``mode="replace"``
        clears the pantry first. Rows that cannot be read are skipped and
        reported, so one bad line does not throw away a whole file.
        """
        result = {"mode": mode, "imported": 0, "skipped": 0, "problems": []}
        if isinstance(text, bytes):
            text = text.decode("utf-8", errors="replace")
        try:
            payload = json.loads(text)
        except (TypeError, ValueError):
            result["error"] = "That file is not readable as JSON."
            return result

        if isinstance(payload, dict):
            items = payload.get("items")
            overrides = payload.get("shelf_life") or {}
            if isinstance(overrides, dict):
                self.set_shelf_life_overrides(overrides)
        else:
            items = payload

        if not isinstance(items, list):
            result["error"] = "The file has no list of pantry items in it."
            return result

        if mode == "replace":
            self.clear()

        for index, row in enumerate(items, 1):
            if not isinstance(row, dict):
                result["skipped"] += 1
                result["problems"].append(f"row {index}: not an item")
                continue
            name = str(row.get("name") or "").strip()
            if not name:
                result["skipped"] += 1
                result["problems"].append(f"row {index}: no name")
                continue
            added_on = row.get("added_on")
            if added_on and not to_date(added_on):
                result["problems"].append(
                    f"row {index}: the date it went in ({added_on}) is not a date, used today"
                )
                added_on = None
            expiry = row.get("expiry_on") or row.get("expiry")
            if expiry and not to_date(expiry):
                result["problems"].append(
                    f"row {index}: the date on the pack ({expiry}) is not a date, left empty"
                )
                expiry = None
            self.add(
                name=name,
                quantity=row.get("quantity"),
                added_on=added_on,
                expiry=expiry,
                expiry_source=row.get("expiry_source") or "imported",
                shelf_life_days=row.get("shelf_life_days"),
                note=row.get("note"),
            )
            result["imported"] += 1
        return result
