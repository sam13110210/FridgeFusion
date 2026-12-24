"""Reading the printed best-before or expiry date off a photo of a pack.

The photo goes to the same Groq vision model the ingredient detection uses, and
comes back as JSON: the item's name and the date exactly as it is printed. The
printed text is then read here, because packs write dates in many ways and a
model that guesses the month order is worse than one that hands back the
characters and lets this module decide. Whatever it decides, the user sees it
and can correct it before it is saved.

Indian packs are the common case, so an ambiguous "12/03/27" is read day first.
That reading is marked ambiguous and the user is told, because a month-first
pack would mean 3 December instead of 12 March.
"""

import json
import logging
import os
import re
from datetime import date, datetime, timedelta

from pantry import ISO_DATE, to_date

logger = logging.getLogger(__name__)

EXPIRY_TIMEOUT_SECONDS = 30
MAX_ITEM_NAME = 60

EXPIRY_PROMPT = """You are reading the date printed on a food packet for someone
who wants to know when to use it up.

Reply with JSON only, in exactly this shape:
{"item_name": "Amul Toned Milk", "printed_date": "12/03/27", "date_kind": "best_before", "confidence": 0.9}

Rules:
- "item_name": the product's name in English, short (at most 6 words), such as
  "Amul Toned Milk", "Paneer", "Britannia Brown Bread". Never a category like "Dairy".
- "printed_date": the date exactly as printed on the pack, keeping its own
  punctuation and order, such as "12/03/27", "05/2027", "12 JAN 2027",
  "BEST BEFORE 12/03/2027". Copy the characters you can see. Never work out,
  convert or reorder a date, and never invent one.
- "date_kind": the words printed next to it - one of "best_before", "use_by",
  "expiry", "packed_on", or "none" when no date is readable.
- "confidence": a number from 0 to 1 for how sure you are of the characters.
  If the date is blurred, angled, partly hidden or cut off, give the part you can
  read and a confidence below 0.4.
- Ignore the MRP, net weight, batch or lot codes, FSSAI licence numbers, phone
  numbers and any other digits that are not a date.
- If there is no readable date on the pack, reply
  {"item_name": "...", "printed_date": "", "date_kind": "none", "confidence": 0.0}.
- JSON only, no markdown, no explanation."""


# ---------------------------------------------------------------------------
# The model call
# ---------------------------------------------------------------------------
def _vision_model():
    """The vision model the ingredient detection uses, so both stay in step."""
    try:
        from utils import VISION_MODEL

        return VISION_MODEL
    except Exception:  # utils pulls in the Groq SDK; never fail just for a name
        return os.getenv("GROQ_VISION_MODEL", "qwen/qwen3.8-27b")


def _as_data_url(base64_image):
    value = (base64_image or "").strip()
    if not value:
        return ""
    if value.startswith("data:"):
        return value
    return "data:image/jpeg;base64," + value


def build_expiry_messages(base64_image):
    """The multimodal message Groq expects for a pack photo."""
    return [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": EXPIRY_PROMPT},
                {"type": "image_url", "image_url": {"url": _as_data_url(base64_image)}},
            ],
        }
    ]


def _failure(kind, message, detail=None):
    logger.warning("Pack date read failed (%s): %s", kind, detail or message)
    return {
        "ok": False,
        "error": kind,
        "message": message,
        "detail": str(detail)[:300] if detail else None,
        "item_name": "",
        "printed_date": "",
        "date_kind": "none",
        "confidence": 0.0,
        "date": None,
        "packed_on": None,
        "ambiguous": False,
        "note": "",
        "model": _vision_model(),
    }


def _failure_from_exception(exc):
    name = type(exc).__name__
    detail = f"{name}: {exc}"
    text = str(exc).lower()
    if "timeout" in name.lower() or "timed out" in text:
        return _failure(
            "timeout",
            "Reading the pack took too long. Try again, or type the date yourself.",
            detail,
        )
    if "authentication" in name.lower() or "permission" in name.lower():
        return _failure(
            "auth",
            "Groq rejected the API key, so the pack could not be read. Check GROQ_API_KEY, or type the date yourself.",
            detail,
        )
    if "ratelimit" in name.lower() or "rate_limit" in name.lower() or "429" in text:
        return _failure(
            "rate_limit",
            "Groq's free-tier limit is reached right now. Wait a minute, or type the date yourself.",
            detail,
        )
    if "connection" in name.lower():
        return _failure(
            "connection",
            "Could not reach Groq to read the pack. Check the internet connection, or type the date yourself.",
            detail,
        )
    return _failure(
        "unexpected",
        "Something went wrong while reading the pack. Try again, or type the date yourself.",
        detail,
    )


def parse_expiry_response(content):
    """Pull the JSON object out of a model reply, defensively.

    Handles plain JSON, JSON in markdown fences and JSON with chatter around it.
    Returns None when nothing usable is in there, so "unreadable reply" and
    "no date on the pack" stay different answers.
    """
    if not content or not str(content).strip():
        return None
    text = str(content).strip()
    decoder = json.JSONDecoder()
    payload = None
    for index, char in enumerate(text):
        if char != "{":
            continue
        try:
            candidate, _ = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(candidate, dict) and any(
            key in candidate
            for key in ("item_name", "printed_date", "date_kind", "item", "date")
        ):
            payload = candidate
            break
    if payload is None:
        return None

    name = (
        payload.get("item_name")
        or payload.get("item")
        or payload.get("product")
        or payload.get("name")
        or ""
    )
    printed = (
        payload.get("printed_date")
        or payload.get("date_text")
        or payload.get("date")
        or ""
    )
    kind = str(payload.get("date_kind") or payload.get("kind") or "none").strip().lower()
    confidence = payload.get("confidence")
    try:
        confidence = float(str(confidence).replace("%", ""))
        if confidence > 1:
            confidence = confidence / 100.0
    except (TypeError, ValueError):
        confidence = 0.5 if printed else 0.0

    return {
        "item_name": _clean_item_name(name),
        "printed_date": str(printed).strip(),
        "date_kind": kind,
        "confidence": max(0.0, min(1.0, confidence)),
    }


def _clean_item_name(value):
    name = re.sub(r"\s+", " ", str(value or "")).strip().strip("\"'`")
    name = name.rstrip(".,;:")
    if len(name) > MAX_ITEM_NAME:
        name = name[:MAX_ITEM_NAME].rstrip()
    return name


def read_pack_date(client, base64_image):
    """Read a pack photo.

    Returns a dict with:
      ok            the model answered and the reply could be read
      item_name     the product's name, as the model read it ("" when unknown)
      printed_date  the date exactly as printed ("" when none was readable)
      date          the printed date worked out as an ISO date, or None
      ambiguous     True when the printed order could mean another date
      note          a plain sentence about how the date was read
      message       what to tell the user
      error         the failure kind, when ok is False
    """
    if not client:
        return _failure(
            "no_client",
            "Reading a pack needs the Groq API key. Add GROQ_API_KEY, or type the date yourself.",
        )
    if not base64_image or len(str(base64_image).strip()) < 100:
        return _failure(
            "bad_image",
            "That photo could not be read. Try a different one, or type the date yourself.",
        )

    model = _vision_model()
    try:
        response = client.chat.completions.create(
            model=model,
            messages=build_expiry_messages(base64_image),
            temperature=0.1,
            max_completion_tokens=600,
            response_format={"type": "json_object"},
            timeout=EXPIRY_TIMEOUT_SECONDS,
        )
    except Exception as exc:  # the SDK's error classes differ across versions
        return _failure_from_exception(exc)

    try:
        content = response.choices[0].message.content
    except (AttributeError, IndexError, KeyError) as exc:
        return _failure(
            "empty_reply",
            "Groq sent back an empty reply. Try again, or type the date yourself.",
            exc,
        )
    if not content or not str(content).strip():
        return _failure(
            "empty_reply",
            "Groq sent back an empty reply. Try again, or type the date yourself.",
        )

    parsed = parse_expiry_response(content)
    if parsed is None:
        logger.warning("Unreadable pack reply: %s", str(content)[:300])
        return _failure(
            "unparsable",
            "The model's reply could not be read. Try again, or type the date yourself.",
            str(content)[:300],
        )

    name = parsed["item_name"]
    printed = parsed["printed_date"]
    read = parse_printed_date(printed) if printed else None
    iso = read["iso"] if read else None
    kind = parsed["date_kind"]

    # A packing date is not a best-before date: counting the shelf life from it
    # is the honest reading, so it is handed back separately.
    packed_on = iso if kind in ("packed_on", "mfg", "manufactured", "packed") else None

    result = {
        "ok": True,
        "error": None,
        "item_name": name,
        "printed_date": printed,
        "date_kind": kind,
        "confidence": parsed["confidence"],
        "date": None if packed_on else iso,
        "packed_on": packed_on,
        "ambiguous": bool(read["ambiguous"]) if read else False,
        "note": read["note"] if read else "",
        "model": model,
        "detail": None,
    }

    if packed_on:
        result["message"] = (
            f"{printed} is the date the pack was made ({_pretty_date(packed_on)}), not the date it "
            "goes off. The shelf life is counted from there, so check the date below."
        )
    elif iso:
        label = _pretty_date(iso)
        result["message"] = f"Read {printed} as {label}."
        if result["ambiguous"]:
            result["message"] += " That order could also mean another date, so check it."
    elif printed:
        result["message"] = (
            f'The pack says "{printed}", but that is not a date this app can read. '
            "Use the default shelf life, or type the date yourself."
        )
    else:
        result["message"] = (
            "No printed date could be read on that pack. "
            "Use the default shelf life for this item, or type the date yourself."
        )
    return result


# ---------------------------------------------------------------------------
# Reading a printed date
# ---------------------------------------------------------------------------
MONTHS = {
    "JAN": 1,
    "JANUARY": 1,
    "FEB": 2,
    "FEBRUARY": 2,
    "MAR": 3,
    "MARCH": 3,
    "APR": 4,
    "APRIL": 4,
    "MAY": 5,
    "JUN": 6,
    "JUNE": 6,
    "JUL": 7,
    "JULY": 7,
    "AUG": 8,
    "AUGUST": 8,
    "SEP": 9,
    "SEPT": 9,
    "SEPTEMBER": 9,
    "OCT": 10,
    "OCTOBER": 10,
    "NOV": 11,
    "NOVEMBER": 11,
    "DEC": 12,
    "DECEMBER": 12,
}

# The words a pack puts in front of the date. Removed before reading, so
# "BEST BEFORE 12/03/27" is just "12/03/27".
_LABEL_RE = re.compile(
    r"\b("
    r"best\s*before(?:\s*end)?|best\s*by|bbe|bb|"
    r"use\s*by|use\s*before|use\s*till|use\s*on|consume\s*before|consume\s*by|"
    r"expiry\s*date|expiry|expires?(?:\s*on)?|exp(?:\s*date)?|"
    r"mfg(?:\s*date)?|pkd|packed\s*on|mfd"
    r")\b[\s:.\-]*",
    re.IGNORECASE,
)

_ISO_RE = re.compile(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b")
_DAY_MONTH_NAME_RE = re.compile(
    r"\b(\d{1,2})[\s\-.]+([A-Z]{3,9})\.?[\s,\-.]+(\d{2,4})\b"
)
_MONTH_NAME_YEAR_RE = re.compile(r"\b([A-Z]{3,9})\.?[\s,\-.]+(\d{4})\b")
_DMY_RE = re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})\b")
_MONTH_YEAR_RE = re.compile(r"\b(\d{1,2})[-/.](\d{4})\b")
_SHORT_RE = re.compile(r"\b(\d{1,2})[-/.](\d{2})\b")
_THREE_PART_RE = re.compile(r"\b\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}\b")

# A pack that prints both when it was packed and when it goes off is read at
# the expiry end, which is the date the user needs.
_EXPIRY_LABEL_RE = re.compile(
    r"(best\s*before|use\s*by|use\s*before|use\s*till|expiry|expires?|\bexp\b|consume\s*before)",
    re.IGNORECASE,
)


def _pretty_date(iso):
    day = to_date(iso)
    return day.strftime("%d %B %Y").lstrip("0") if day else str(iso)


def _year(value):
    """A printed year as a real year: 27 -> 2027, 2027 -> 2027."""
    number = int(value)
    if number >= 100:
        return number
    return 2000 + number


def _result(day, printed, kind, note, ambiguous=False):
    return {
        "date": day,
        "iso": day.strftime(ISO_DATE) if day else None,
        "format": kind,
        "note": note,
        "ambiguous": bool(ambiguous),
        "raw": printed,
    }


def _invalid(printed, note):
    return {
        "date": None,
        "iso": None,
        "format": "invalid",
        "note": note,
        "ambiguous": False,
        "raw": printed,
    }


def _safe_date(year, month, day):
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _month_end(year, month):
    if not 1 <= month <= 12:
        return None
    first = _safe_date(year, month, 1)
    if not first:
        return None
    next_month = date(year + (month == 12), month % 12 + 1, 1)
    return next_month - timedelta(days=1)


def _out_of_range(printed, day):
    return _invalid(
        printed,
        f"The year {day.year} is too far from today to be a date on a pack.",
    )


def _plausible(day, today):
    """Food dates are near the present; a 1998 or a 2090 is a misread."""
    if day is None:
        return False
    return today.year - 2 <= day.year <= today.year + 12


def parse_printed_date(text, today=None):
    """Work out the date a pack prints, in the ways packs print them.

    Understands 12/03/27, 12-03-2027, 12.03.27, 2027-03-12, 05/2027,
    "12 JAN 2027", "JAN 2027", "12/26", and the same with "BEST BEFORE",
    "USE BY", "EXP" or "MFG" in front. A date with no year gets the year that
    puts it next, and a month with no day gets that month's last day.

    Returns {date, iso, format, note, ambiguous, raw}; date is None when the
    text is not a date this app can read.
    """
    today = to_date(today) or date.today()
    raw = str(text or "").strip()
    if not raw:
        return _invalid(raw, "")

    cleaned = raw.upper().replace("\u2013", "-").replace("\u2014", "-")
    cleaned = cleaned.replace("\uff0f", "/").replace("\u00a0", " ")
    expiry_label = _EXPIRY_LABEL_RE.search(cleaned)
    if expiry_label:
        # "MFG 01/12/26 EXP 12/06/27" is about the second date.
        cleaned = cleaned[expiry_label.start():]
    cleaned = _LABEL_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" :,-")

    # 2027-03-12
    match = _ISO_RE.search(cleaned)
    if match:
        year, month, day = (int(part) for part in match.groups())
        found = _safe_date(year, month, day)
        if found and _plausible(found, today):
            return _result(found, raw, "year-month-day", "Read as year-month-day.")
        if found:
            return _out_of_range(raw, found)
        return _invalid(raw, f"{match.group(0)} is not a date this app can use.")

    # 12 JAN 2027 / 12 JAN 27
    match = _DAY_MONTH_NAME_RE.search(cleaned)
    if match and match.group(2) in MONTHS:
        day = int(match.group(1))
        month = MONTHS[match.group(2)]
        year = _year(match.group(3))
        found = _safe_date(year, month, day)
        if found and _plausible(found, today):
            return _result(found, raw, "day-month-name", "Read from the day and month name.")
        if found:
            return _out_of_range(raw, found)
        return _invalid(raw, f"{match.group(0)} is not a real date.")

    # JAN 2027
    match = _MONTH_NAME_YEAR_RE.search(cleaned)
    if match and match.group(1) in MONTHS:
        month = MONTHS[match.group(1)]
        year = _year(match.group(2))
        found = _month_end(year, month)
        if found and _plausible(found, today):
            return _result(
                found,
                raw,
                "month-name-year",
                "Only a month is printed, so this is the last day of that month.",
            )
        return _invalid(raw, f"{match.group(0)} is not a real month.")

    # 12/03/27 and 12/03/2027
    match = _DMY_RE.search(cleaned)
    if match:
        first, second, year_text = match.group(1), match.group(2), match.group(3)
        first_n, second_n = int(first), int(second)
        year = _year(year_text)
        if first_n <= 31 and second_n <= 12:
            found = _safe_date(year, second_n, first_n)
            if found and _plausible(found, today):
                # Both numbers could be a month, so the order is a choice.
                ambiguous = first_n <= 12
                note = "Read day first, as Indian packs print it."
                if ambiguous:
                    note = (
                        "Read day first, as Indian packs print it. If the pack meant "
                        "month first, the day and month are swapped."
                    )
                return _result(found, raw, "day-month-year", note, ambiguous)
            if found:
                return _out_of_range(raw, found)
            return _invalid(raw, f"{match.group(0)} is not a real date.")
        if second_n <= 31 and first_n <= 12:
            found = _safe_date(year, first_n, second_n)
            if found and _plausible(found, today):
                return _result(
                    found,
                    raw,
                    "month-day-year",
                    "The second number is too big for a month, so this is read month first.",
                )
            if found:
                return _out_of_range(raw, found)
            return _invalid(raw, f"{match.group(0)} is not a real date.")
        return _invalid(raw, f"{match.group(0)} is not a real date.")

    # 05/2027
    match = _MONTH_YEAR_RE.search(cleaned)
    if match:
        month, year = int(match.group(1)), _year(match.group(2))
        found = _month_end(year, month)
        if found and _plausible(found, today):
            return _result(
                found,
                raw,
                "month-year",
                "Only a month and year are printed, so this is the last day of that month.",
            )
        return _invalid(raw, f"{match.group(0)} is not a real month and year.")

    # 12/26 or 26/12: two numbers and no year
    if not _THREE_PART_RE.search(cleaned):
        match = _SHORT_RE.search(cleaned)
        if match:
            first_n, second_n = int(match.group(1)), int(match.group(2))
            if first_n <= 12 and second_n <= 12:
                found = _month_end(_year(second_n), first_n)
                if found and _plausible(found, today):
                    return _result(
                        found,
                        raw,
                        "month-year",
                        "Read as a month and a two-digit year; the last day of that month.",
                        ambiguous=True,
                    )
            elif first_n > 12 and second_n <= 12:
                found = _safe_date(today.year, second_n, first_n)
                if found and found < today - timedelta(days=30):
                    found = _safe_date(today.year + 1, second_n, first_n)
                if found and _plausible(found, today):
                    return _result(
                        found,
                        raw,
                        "day-month",
                        f"No year is printed, so this year ({found.year}) is assumed.",
                        ambiguous=True,
                    )
            elif second_n > 12 and first_n <= 12:
                found = _month_end(_year(second_n), first_n)
                if found and _plausible(found, today):
                    return _result(
                        found,
                        raw,
                        "month-year",
                        "Read as a month and a two-digit year; the last day of that month.",
                        ambiguous=True,
                    )
            return _invalid(raw, f"{match.group(0)} is not a date this app can read.")

    return _invalid(raw, "")
