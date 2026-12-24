"""Look up a packaged food's barcode in Open Food Facts, and remember the answer.

Open Food Facts is free and needs no key. It asks for a custom User-Agent that
names the app, and it rate-limits reads to 15 a minute per IP, so every lookup
is cached: in memory for this session, and on disk so a restart keeps it.

Nothing here imports Streamlit, so it can be tested on its own.
"""

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

API_BASE = "https://world.openfoodfacts.org/api/v3/product/{code}.json"
FIELDS = ",".join([
    "code",
    "product_name",
    "product_name_en",
    "brands",
    "quantity",
    "serving_size",
    "nutriments",
    "image_front_small_url",
])
USER_AGENT = "FridgeFusion/1.0 (home kitchen app; +https://github.com/sam13110210/FridgeFusion)"
TIMEOUT_SECONDS = 8

# How long a cached answer is reused. A found product rarely changes; a
# "not found" is retried sooner in case someone added it.
FOUND_TTL_SECONDS = 30 * 24 * 3600
MISS_TTL_SECONDS = 24 * 3600

_DEFAULT_CACHE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "barcode_cache.json")

_MEMORY_CACHE = {}

_NUTRIENT_FIELDS = (
    ("kcal", "energy-kcal_100g"),
    ("protein", "proteins_100g"),
    ("carbs", "carbohydrates_100g"),
    ("fat", "fat_100g"),
    ("fibre", "fiber_100g"),
)


def normalise_barcode(raw):
    """Turn what the user typed into a barcode, or explain why it is not one.

    Returns ``(code, None)`` or ``(None, message)``.
    """
    text = str(raw or "").strip()
    if not text:
        return None, "Type or paste a barcode first."
    cleaned = text.replace(" ", "").replace("-", "").replace("_", "")
    if not cleaned.isdigit():
        return None, "A barcode is only digits. Check the number and try again."
    if not 8 <= len(cleaned) <= 14:
        return None, "That does not look like a barcode. Food barcodes are 8 to 14 digits long."
    return cleaned, None


def _nutriment_value(nutriments, key):
    value = (nutriments or {}).get(key)
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def per_100g_from_nutriments(nutriments):
    """The five values the app shows, per 100 g, or None when none are listed."""
    values = {name: _nutriment_value(nutriments, field) for name, field in _NUTRIENT_FIELDS}
    if values["kcal"] is None:
        # Some products only carry energy in kilojoules.
        kilojoules = _nutriment_value(nutriments, "energy_100g")
        if kilojoules is not None:
            values["kcal"] = kilojoules / 4.184
    if all(value is None for value in values.values()):
        return None
    rounded = {}
    for name, value in values.items():
        rounded[name] = None if value is None else round(value, 1)
    return rounded


def _cache_path(cache_path=None):
    return cache_path or _DEFAULT_CACHE_PATH


def _read_cache(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_cache(path, data):
    try:
        folder = os.path.dirname(path)
        if folder and not os.path.isdir(folder):
            os.makedirs(folder, exist_ok=True)
        temp = f"{path}.tmp"
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        os.replace(temp, path)
        return True
    except OSError:
        # A read-only filesystem must never break a lookup.
        return False


def _cache_ttl(entry):
    return FOUND_TTL_SECONDS if entry.get("ok") else MISS_TTL_SECONDS


def cached_lookup(code, cache_path=None, now=None):
    """The cached result for ``code``, or None when there is none or it is old."""
    now = time.time() if now is None else now
    entry = _MEMORY_CACHE.get(code)
    if entry is None:
        entry = _read_cache(_cache_path(cache_path)).get(code)
        if entry is not None:
            _MEMORY_CACHE[code] = entry
    if not isinstance(entry, dict):
        return None
    saved_at = entry.get("saved_at") or 0
    try:
        saved_at = float(saved_at)
    except (TypeError, ValueError):
        return None
    if now - saved_at > _cache_ttl(entry):
        return None
    result = entry.get("result")
    if not isinstance(result, dict):
        return None
    result = dict(result)
    result["cached"] = True
    return result


def store_lookup(code, result, cache_path=None, now=None):
    """Remember one lookup, in memory and on disk."""
    now = time.time() if now is None else now
    entry = {"saved_at": now, "ok": bool(result.get("ok")), "result": result}
    _MEMORY_CACHE[code] = entry
    data = _read_cache(_cache_path(cache_path))
    data[code] = entry
    _write_cache(_cache_path(cache_path), data)
    return entry


def clear_memory_cache():
    """Forget this session's lookups (the on-disk cache is left alone)."""
    _MEMORY_CACHE.clear()


def fetch_product(code, timeout=TIMEOUT_SECONDS):
    """Ask Open Food Facts for one product. Raises on network trouble."""
    url = API_BASE.format(code=urllib.parse.quote(str(code)))
    request = urllib.request.Request(
        f"{url}?fields={FIELDS}",
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = response.read().decode("utf-8", "replace")
    return json.loads(body)


def _clean_quantity(text):
    """'100.0 g' reads better as '100 g'."""
    value = str(text or "").strip()
    return re.sub(r"(\d+)\.0\b", r"\1", value)


def _result_from_payload(code, payload):
    """Shape one API payload into the app's result dict."""
    product = (payload or {}).get("product") or {}
    status = str((payload or {}).get("status") or "").lower()
    if status and status != "success" and not product.get("product_name"):
        return {
            "ok": False,
            "code": code,
            "reason": "unknown",
            "message": (
                f"Barcode {code} is not in the Open Food Facts database. "
                "Nothing was added."
            ),
        }

    name = (product.get("product_name") or product.get("product_name_en") or "").strip()
    if not name:
        return {
            "ok": False,
            "code": code,
            "reason": "unknown",
            "message": (
                f"Open Food Facts has barcode {code} but no product name for it. "
                "Nothing was added."
            ),
        }

    brand = (product.get("brands") or "").split(",")[0].strip()
    quantity = _clean_quantity(product.get("quantity"))
    per_100g = per_100g_from_nutriments(product.get("nutriments"))
    result = {
        "ok": True,
        "code": code,
        "name": name,
        "brand": brand,
        "quantity": quantity,
        "serving_size": (product.get("serving_size") or "").strip(),
        "per_100g": per_100g,
        "image": product.get("image_front_small_url") or "",
        "cached": False,
        "message": f"Found {name}" + (f" by {brand}" if brand else "") + ".",
    }
    if not per_100g:
        result["message"] += " Its nutrition values are not listed, so there is nothing to show."
    return result


def lookup_barcode(raw, cache_path=None, fetcher=None, now=None, use_cache=True):
    """Look one barcode up, from the cache when possible.

    Args:
        raw: what the user typed or pasted.
        cache_path: where the on-disk cache lives (default: data/barcode_cache.json).
        fetcher: optional replacement for the network call, for tests.
        now: optional clock override, for tests.
        use_cache: set False to force a fresh network read.

    Returns:
        A dict with ``ok`` and either the product (name, brand, per 100 g
        nutrition) or a plain ``message`` saying why it was not found.
    """
    code, problem = normalise_barcode(raw)
    if problem:
        return {"ok": False, "code": None, "reason": "invalid", "message": problem}

    if use_cache:
        cached = cached_lookup(code, cache_path=cache_path, now=now)
        if cached is not None:
            return cached

    fetch = fetcher or fetch_product
    try:
        payload = fetch(code)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            result = {
                "ok": False,
                "code": code,
                "reason": "unknown",
                "message": (
                    f"Barcode {code} is not in the Open Food Facts database. "
                    "Nothing was added."
                ),
            }
        else:
            result = {
                "ok": False,
                "code": code,
                "reason": "network",
                "message": (
                    f"Open Food Facts could not be reached (error {exc.code}). "
                    "Nothing was added, try again in a moment."
                ),
            }
        store_lookup(code, result, cache_path=cache_path, now=now)
        return result
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        # A network failure is not the product's fault, so it is not cached for
        # long: the next try should go back to the network.
        return {
            "ok": False,
            "code": code,
            "reason": "network",
            "message": (
                "Open Food Facts could not be reached just now, so nothing was added. "
                f"Try again in a moment. ({type(exc).__name__})"
            ),
        }

    result = _result_from_payload(code, payload)
    store_lookup(code, result, cache_path=cache_path, now=now)
    return result


def ingredient_label(result):
    """The words to add to the ingredient list for a found product."""
    if not result or not result.get("ok"):
        return ""
    name = (result.get("name") or "").strip()
    brand = (result.get("brand") or "").strip()
    # Skip a brand that only repeats the name, and the long all-caps company
    # names Open Food Facts often carries ("COCA-COLA SERVICES SA/NV").
    if not brand or brand.lower() in name.lower():
        return name
    if len(brand) > 24 or "/" in brand or (brand.isupper() and len(brand) > 12):
        return name
    return f"{name} ({brand})"
