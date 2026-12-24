# Utility functions for ingredient detection, API calls, and edge case handling
import json
import logging
import os
import re
import time
from datetime import date, datetime, timedelta

from groq import Groq

from app_logic import normalise_choice
from fallback_recipes import get_fallback_recipe

# Groq error classes (names differ slightly across SDK versions, so guard them)
try:
    from groq import (
        APIConnectionError,
        APIStatusError,
        APITimeoutError,
        AuthenticationError,
        BadRequestError,
        PermissionDeniedError,
        RateLimitError,
    )
except ImportError:  # pragma: no cover - very old SDK
    class _GroqErrorAlias(Exception):
        pass

    APIConnectionError = APIStatusError = APITimeoutError = _GroqErrorAlias
    AuthenticationError = BadRequestError = PermissionDeniedError = _GroqErrorAlias
    RateLimitError = _GroqErrorAlias

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize Groq client
def get_groq_client():
    """Initialize and return Groq client"""
    try:
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            logger.warning("Groq API key not found")
            return None
        return Groq(api_key=api_key)
    except Exception as e:
        logger.error(f"Failed to initialize Groq client: {str(e)}")
        return None

# Ingredient Detection & Processing
# Groq's vision-capable model. A text-only model cannot see the photo, so the
# image goes in as an "image_url" content part carrying a base64 data URL.
VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "qwen/qwen3.8-27b")
VISION_TIMEOUT_SECONDS = 30
MAX_DETECTED_ITEMS = 20
MAX_PARSED_ITEMS = 60
ITEM_KEYS = ("items", "ingredients", "food_items", "detected_items")

DETECTION_PROMPT = """You are helping someone cook with what is already in their kitchen.

Look at the photo and list the food ingredients you can actually see.

Reply with JSON only, in exactly this shape:
{"items": [{"name": "Tomato", "confidence": 0.92}, {"name": "Milk", "confidence": 0.71}]}

Rules:
- List at most 12 items, the clearest ones first.
- "name": a short, specific ingredient name in English (for example "Tomato", "Soy sauce", "Spring onion"). Never a category such as "Vegetables".
- "confidence": a number from 0 to 1 for how sure you are that this item is visible in the photo.
- Only include something you can actually see. If it is hidden inside a closed container, or you would be guessing from a label, leave it out.
- Never list several varieties of the same product. One entry per thing you can see, not every type it could be.
- Ignore packaging, jars, shelves, hands, labels, and anything that is not food.
- If you cannot see any food, reply {"items": []}.
- No explanation, no markdown, JSON only."""


def _detection_failure(error_kind, message, detail=None):
    """Uniform failure shape so the UI always has something clear to show."""
    logger.warning(f"Ingredient detection failed ({error_kind}): {detail or message}")
    return {
        "items": [],
        "item_details": [],
        "confidence": 0.0,
        "valid": False,
        "message": message,
        "error": error_kind,
        "detail": (str(detail)[:300] if detail else None),
        "source": "groq_vision",
        "model": VISION_MODEL,
    }


def _as_data_url(base64_image):
    """Accept either bare base64 or an existing data URL."""
    value = (base64_image or "").strip()
    if not value:
        return ""
    if value.startswith("data:"):
        return value
    return "data:image/jpeg;base64," + value


def build_vision_messages(base64_image):
    """Build the multimodal message Groq expects: a text part plus an image part."""
    return [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": DETECTION_PROMPT},
                {"type": "image_url", "image_url": {"url": _as_data_url(base64_image)}},
            ],
        }
    ]


def _clean_item_name(value):
    """Trim list markers, quotes and stray whitespace from a detected name."""
    if value is None:
        return ""
    name = str(value).strip()
    name = re.sub(r"^[\s\-\*\u2022\u00b7\d\)\.]+", "", name)
    name = name.strip().strip("\"'`").strip()
    name = re.sub(r"\s+", " ", name)
    name = name.rstrip(".,;:")
    if len(name) < 2:
        return ""
    if len(name) > 60:
        name = name[:60].rstrip()
    return name[:1].upper() + name[1:]


def _coerce_confidence(value):
    """Turn 0.9, "0.9", "90%" or a missing value into a 0-1 float."""
    if value is None or value == "":
        return 0.6
    try:
        if isinstance(value, str):
            text = value.strip().replace("%", "")
            number = float(text)
            if "%" in value:
                number = number / 100.0
        else:
            number = float(value)
    except (TypeError, ValueError):
        return 0.6
    if number > 1.0 and number <= 100.0:
        number = number / 100.0
    return max(0.0, min(1.0, number))


def parse_detection_response(content):
    """
    Pull the item list out of a model reply, defensively.

    Handles plain JSON, JSON inside markdown fences, JSON with chatter around it,
    a bare list, and items given as plain strings. Returns [] when nothing usable
    is found, so callers can tell "unparsable" from "parsed, no items".
    """
    if not content or not str(content).strip():
        return None

    text = str(content).strip()
    decoder = json.JSONDecoder()
    payload = None

    # Scan for the first chunk that decodes to something shaped like a detection
    # reply. A nested object inside a truncated reply is not accepted, so a cut-off
    # response is reported as unreadable instead of "no food found".
    for index, char in enumerate(text):
        if char not in "{[":
            continue
        try:
            candidate, _ = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(candidate, list):
            payload = candidate
            break
        if isinstance(candidate, dict) and any(
            key in candidate for key in ITEM_KEYS
        ):
            payload = candidate
            break

    if payload is None:
        return None

    if isinstance(payload, dict):
        raw = (
            payload.get("items")
            or payload.get("ingredients")
            or payload.get("food_items")
            or payload.get("detected_items")
            or []
        )
    elif isinstance(payload, list):
        raw = payload
    else:
        return None

    if raw is None:
        raw = []
    if isinstance(raw, dict):
        raw = list(raw.values())
    if not isinstance(raw, list):
        return None

    items = []
    seen = set()
    for entry in raw:
        if isinstance(entry, dict):
            name = (
                entry.get("name")
                or entry.get("item")
                or entry.get("ingredient")
                or entry.get("label")
                or ""
            )
            confidence = entry.get("confidence")
            if confidence is None:
                confidence = entry.get("score")
            if confidence is None:
                confidence = entry.get("probability")
        else:
            name, confidence = entry, None

        cleaned = _clean_item_name(name)
        if not cleaned:
            continue
        key = cleaned.lower()
        if key in seen:
            continue
        seen.add(key)
        items.append({"name": cleaned, "confidence": _coerce_confidence(confidence)})
        if len(items) >= MAX_PARSED_ITEMS:
            break

    return items


def _detection_failure_from_exception(exc):
    """Map a Groq/network error onto a clear, user-facing message."""
    detail = f"{type(exc).__name__}: {exc}"

    if isinstance(exc, APITimeoutError):
        return _detection_failure(
            "timeout",
            f"Detection timed out after {VISION_TIMEOUT_SECONDS} seconds. Groq may be slow right now - try again, or enter ingredients manually.",
            detail,
        )
    if isinstance(exc, (AuthenticationError, PermissionDeniedError)):
        return _detection_failure(
            "auth",
            "Groq rejected the API key, so the photo could not be analysed. Check GROQ_API_KEY in your .env file, or enter ingredients manually.",
            detail,
        )
    if isinstance(exc, RateLimitError):
        return _detection_failure(
            "rate_limit",
            "Groq's free-tier limit is reached right now. Wait a minute and try again, or enter ingredients manually.",
            detail,
        )
    if isinstance(exc, APIConnectionError):
        return _detection_failure(
            "connection",
            "Could not reach Groq to analyse the photo. Check your internet connection, or enter ingredients manually.",
            detail,
        )
    if isinstance(exc, BadRequestError):
        status = getattr(exc, "status_code", None)
        if status == 413:
            return _detection_failure(
                "image_too_large",
                "That photo is too large for Groq to accept. Try a smaller photo, or enter ingredients manually.",
                detail,
            )
        return _detection_failure(
            "bad_request",
            "Groq could not process this photo. Try a different image, or enter ingredients manually.",
            detail,
        )
    if isinstance(exc, APIStatusError):
        status = getattr(exc, "status_code", None)
        if status and status >= 500:
            return _detection_failure(
                "server_error",
                "Groq had a server problem while analysing the photo. Try again in a moment, or enter ingredients manually.",
                detail,
            )
        return _detection_failure(
            "api_error",
            f"Groq returned an error (status {status}). Try again, or enter ingredients manually.",
            detail,
        )
    return _detection_failure(
        "unexpected",
        "Something went wrong while analysing the photo. Try again, or enter ingredients manually.",
        detail,
    )


def detect_ingredients_from_image(client, base64_image, confidence_threshold=0.5):
    """
    Detect ingredients from a photo with Groq's vision model.

    Args:
        client: Groq client (None when no API key is configured)
        base64_image: Base64 encoded image (bare, or already a data URL)
        confidence_threshold: Minimum per-item confidence to keep

    Returns:
        {"items": [names], "item_details": [{"name","confidence"}],
         "confidence": 0.0-1.0, "valid": True/False, "message": str, ...}
    """
    if not client:
        return _detection_failure(
            "no_client",
            "Automatic detection is off because no Groq API key is set. Add GROQ_API_KEY to your .env file, or enter your ingredients manually.",
        )

    if not base64_image or len(str(base64_image).strip()) < 100:
        return _detection_failure(
            "bad_image",
            "That image could not be read. Try a different photo, or enter ingredients manually.",
        )

    try:
        logger.info(f"Detecting ingredients with {VISION_MODEL}...")
        response = client.chat.completions.create(
            model=VISION_MODEL,
            messages=build_vision_messages(base64_image),
            temperature=0.1,
            max_completion_tokens=1024,
            response_format={"type": "json_object"},
            timeout=VISION_TIMEOUT_SECONDS,
        )
    except Exception as exc:
        return _detection_failure_from_exception(exc)

    try:
        content = response.choices[0].message.content
    except (AttributeError, IndexError, KeyError) as exc:
        return _detection_failure(
            "empty_reply",
            "Groq sent back an empty reply. Try again, or enter ingredients manually.",
            exc,
        )

    if not content or not str(content).strip():
        return _detection_failure(
            "empty_reply",
            "Groq sent back an empty reply. Try again, or enter ingredients manually.",
        )

    parsed = parse_detection_response(content)
    if parsed is None:
        logger.warning(f"Unparsable detection reply: {str(content)[:300]}")
        return _detection_failure(
            "unparsable",
            "The model's reply could not be read as a list of ingredients. Try again, or enter ingredients manually.",
            str(content)[:300],
        )

    if not parsed:
        return _detection_failure(
            "no_items",
            "No food items were recognised in that photo. Try a clearer, brighter photo, or enter ingredients manually.",
        )

    kept = [item for item in parsed if item["confidence"] >= confidence_threshold]
    kept.sort(key=lambda item: item["confidence"], reverse=True)
    kept = kept[:MAX_DETECTED_ITEMS]
    if not kept:
        return _detection_failure(
            "low_confidence",
            "The model was not confident about anything in that photo. Try a clearer photo, or enter ingredients manually.",
            [item["name"] for item in parsed],
        )

    confidence = sum(item["confidence"] for item in kept) / len(kept)
    items = [item["name"] for item in kept]

    logger.info(f"Detected {len(items)} items (mean confidence {confidence:.2f})")
    return {
        "items": items,
        "item_details": kept,
        "confidence": round(confidence, 2),
        "valid": True,
        "message": f"✅ Detected {len(items)} ingredient{'s' if len(items) != 1 else ''} from the photo",
        "source": "groq_vision",
        "model": VISION_MODEL,
    }

# Freshness & Expiry Detection
FRESHNESS_ESTIMATES = {
    "milk": {"fresh": 5, "use_soon": 2, "expiring": 0},
    "yogurt": {"fresh": 7, "use_soon": 3, "expiring": 0},
    "cheese": {"fresh": 30, "use_soon": 10, "expiring": 0},
    "vegetables": {"fresh": 5, "use_soon": 2, "expiring": 0},
    "fruits": {"fresh": 7, "use_soon": 3, "expiring": 0},
    "bread": {"fresh": 3, "use_soon": 1, "expiring": 0},
    "eggs": {"fresh": 21, "use_soon": 7, "expiring": 0},
    "chicken": {"fresh": 2, "use_soon": 1, "expiring": 0},
    "fish": {"fresh": 1, "use_soon": 0, "expiring": 0},
}

UNKNOWN_FRESHNESS = "⚪ Unknown - no purchase or expiry date"
DEFAULT_SHELF_LIFE = {"fresh": 3, "use_soon": 1}


def freshness_category(ingredient):
    """The shelf-life entry that fits this ingredient, or None."""
    text = str(ingredient or "").lower()
    for item_type, days in FRESHNESS_ESTIMATES.items():
        if item_type in text or item_type.rstrip("s") in text:
            return days
    return None


def _as_date(value):
    """Accept a date, a datetime or an ISO date string; anything else is None."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _days(count, word="day"):
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def estimate_freshness(ingredient, purchase_date=None, expiry_date=None, today=None):
    """
    Freshness status of one ingredient, from dates that actually exist.

    Returns a status line when an expiry or purchase date is known, and an
    honest unknown state when neither is: with no data there is nothing to
    base "Fresh" on, so the app does not claim it.
    """
    today = _as_date(today) or date.today()
    expiry = _as_date(expiry_date)
    purchased = _as_date(purchase_date)
    shelf_life = freshness_category(ingredient) or DEFAULT_SHELF_LIFE
    use_soon_within = shelf_life.get("use_soon", 1)

    if expiry:
        days_left = (expiry - today).days
        if days_left < 0:
            return f"🔴 Expired ({_days(abs(days_left))} past the date on it)"
        if days_left == 0:
            return "🟡 Use today (the date on it is today)"
        if days_left <= use_soon_within:
            return f"🟡 Use Soon ({_days(days_left)} left)"
        return f"🟢 Fresh ({_days(days_left)} left)"

    if purchased:
        days_kept = (today - purchased).days
        days_left = shelf_life.get("fresh", 3) - days_kept
        if days_left <= 0:
            return (
                f"🔴 Past its usual shelf life (about {_days(shelf_life.get('fresh', 3))}, "
                f"bought {_days(days_kept)} ago)"
            )
        if days_left <= use_soon_within:
            return f"🟡 Use Soon (about {_days(days_left)} left)"
        return f"🟢 Fresh (about {_days(days_left)} left)"

    return UNKNOWN_FRESHNESS

def calculate_waste_reduction(recipes_generated, ingredients_used):
    """Calculate waste reduction score"""
    if not ingredients_used:
        return 0
    
    usage_percentage = min((len(ingredients_used) / max(5, len(ingredients_used))) * 100, 100)
    recipes_multiplier = recipes_generated
    
    return int(usage_percentage / (recipes_multiplier + 1))

# Recipe Generation with Fallback
#
# Groq retired llama-3.3-70b-versatile on 2026-08-16, so the old hardcoded model id
# came back as a 404 model_not_found on every call. The old code caught that, threw it
# away, and told the user "API unavailable". Now the models are configurable, the real
# error is classified and reported, and the offline database stays the last resort.
DEFAULT_TEXT_MODELS = ("qwen/qwen3.8-27b", "openai/gpt-oss-120b")
TEXT_MODEL_CANDIDATES = tuple(
    name.strip()
    for name in os.getenv("GROQ_TEXT_MODEL", ",".join(DEFAULT_TEXT_MODELS)).split(",")
    if name.strip()
)
RECIPE_MAX_COMPLETION_TOKENS = 900
RECIPE_TIMEOUT_SECONDS = 30
RATE_LIMIT_MAX_WAIT_SECONDS = 10
# gpt-oss models spend their token budget on reasoning first, so ask for less of it
REASONING_MODEL_PREFIXES = ("openai/gpt-oss",)


def build_recipe_prompt(ingredients, health_mode=None, cuisine=None, budget=None):
    """The instruction sent to Groq, asking for the plain-text recipe layout.

    A preference left at its "no choice" value ("Any" cuisine, "No Preference"
    budget) is not sent at all, so the model is never told to make "Any
    cuisine" or to stay within a budget nobody picked.
    """
    health_mode = normalise_choice(health_mode)
    cuisine = normalise_choice(cuisine)
    budget = normalise_choice(budget)

    health_instruction = (
        f"This recipe should be suitable for a {health_mode.replace('_', ' ')} diet."
        if health_mode else ""
    )
    cuisine_instruction = f"Make it {cuisine} cuisine." if cuisine else ""
    budget_instruction = "Keep the ingredients within a tight budget." if budget else ""

    return f"""Create ONE DETAILED recipe using these ingredients: {', '.join(ingredients[:8])}.

{health_instruction}
{cuisine_instruction}
{budget_instruction}

Format EXACTLY like this:
RECIPE_NAME: [Name]
PREP_TIME: [time]
DIFFICULTY: [Easy/Medium/Hard]
INGREDIENTS: [list with quantities]
STEPS: [numbered steps]
TIPS: [one helpful tip]

Be concise and practical."""


def _recipe_request_kwargs(model, prompt):
    """Request body for one model, with the parameter names Groq expects today."""
    kwargs = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        # Groq deprecated max_tokens in favour of max_completion_tokens
        "max_completion_tokens": RECIPE_MAX_COMPLETION_TOKENS,
        "temperature": 0.7,
        "timeout": RECIPE_TIMEOUT_SECONDS,
    }
    if model.startswith(REASONING_MODEL_PREFIXES):
        kwargs["reasoning_effort"] = "low"
    return kwargs


def _groq_error_text(exc):
    """Readable text from a Groq exception, including its JSON error body."""
    text = str(exc)
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict):
            message = error.get("message")
            if message and str(message) not in text:
                text = f"{text} ({message})" if text else str(message)
            extra = [f"{key}={error[key]}" for key in ("type", "code") if error.get(key)]
            if extra:
                text = f"{text} [{', '.join(extra)}]"
    return text


def _rate_limit_wait_seconds(exc, default=3.0):
    """How long Groq asked us to wait, clamped so the page stays responsive."""
    headers = getattr(getattr(exc, "response", None), "headers", None) or {}
    raw = headers.get("retry-after")
    wait = default
    if raw is not None:
        try:
            wait = float(str(raw).strip())
        except (TypeError, ValueError):
            wait = default
    return max(1.0, min(wait, RATE_LIMIT_MAX_WAIT_SECONDS))


def classify_recipe_error(exc, model=None):
    """
    Turn a Groq exception into a plain-language reason plus the technical detail.

    Returns {"kind", "message", "detail", "status", "model"}. "message" is what the
    user reads, so it says what went wrong and what can be done about it.
    """
    status = getattr(exc, "status_code", None)
    text = _groq_error_text(exc)
    lowered = text.lower()
    detail = f"{type(exc).__name__}: {text}"

    def result(kind, message):
        return {
            "kind": kind,
            "message": message,
            "detail": detail,
            "status": status,
            "model": model,
        }

    if isinstance(exc, APITimeoutError):
        return result(
            "timeout",
            f"Groq did not answer within {RECIPE_TIMEOUT_SECONDS} seconds, so the request timed out.",
        )
    if isinstance(exc, APIConnectionError):
        return result(
            "connection",
            "Could not reach Groq at all. The server may have no outbound internet access, or Groq may be down.",
        )
    if isinstance(exc, (AuthenticationError, PermissionDeniedError)) or status in (401, 403):
        return result(
            "auth",
            "Groq rejected the API key, so it cannot write recipes. GROQ_API_KEY is wrong, expired, or not allowed to use this model.",
        )
    if isinstance(exc, RateLimitError) or status == 429:
        if any(word in lowered for word in ("quota", "per day", "per-day", "daily", "tpd", "insufficient")):
            return result(
                "quota",
                f"The Groq free-tier allowance for {model} is used up for now. It resets on Groq's own schedule.",
            )
        return result(
            "rate_limit",
            f"Groq is rate limiting this key on {model} (too many requests per minute). It was retried once after a short wait and was still limited.",
        )
    if status == 404 or any(
        marker in lowered
        for marker in ("model_not_found", "decommission", "does not exist", "no longer available")
    ):
        return result(
            "model_not_found",
            f"The model {model} is no longer available on Groq (Groq retired it). Set GROQ_TEXT_MODEL to a current model such as openai/gpt-oss-120b.",
        )
    if status is not None and status >= 500:
        return result(
            "server_error",
            f"Groq had a server error (HTTP {status}) while writing the recipe.",
        )
    if isinstance(exc, BadRequestError) or status == 400:
        return result(
            "bad_request",
            f"Groq refused the recipe request for {model} (HTTP {status or 'unknown'}). One of the request settings or the model's reply format was not accepted.",
        )
    return result(
        "unexpected",
        "Something unexpected went wrong while asking Groq for a recipe.",
    )


def _request_recipe_text(client, model, prompt):
    """One Groq call. Returns the reply text; raises whatever Groq raises."""
    response = client.chat.completions.create(**_recipe_request_kwargs(model, prompt))
    return response.choices[0].message.content


def _summarise_api_failure(errors):
    """One sentence for the user that names the real reason."""
    if not errors:
        return "No Groq API key is set, so no online recipe could be generated."
    kinds = {error["kind"] for error in errors}
    models = []
    for error in errors:
        if error.get("model") and error["model"] not in models:
            models.append(error["model"])
    if kinds == {"model_not_found"}:
        return (
            f"None of the configured Groq models ({', '.join(models)}) exist on this account any more. "
            "Set GROQ_TEXT_MODEL to a current model, such as openai/gpt-oss-120b."
        )
    return errors[-1]["message"]


def _offline_recipe_result(ingredients, health_mode, budget, errors):
    """Offline recipe, annotated with why the online attempt failed."""
    recipe = get_fallback_recipe(ingredients, health_mode, budget)
    recipe["api_errors"] = errors
    recipe["api_error"] = errors[-1] if errors else None
    recipe["api_error_message"] = _summarise_api_failure(errors)
    logger.error("Falling back to the offline recipe database: %s", recipe["api_error_message"])
    return recipe


def generate_recipe_with_fallback(client, ingredients, health_mode=None, cuisine=None, budget=None):
    """
    Generate a recipe with Groq, and fall back to the offline database only after
    the real reason for a failure has been recorded and reported.

    Args:
        client: Groq client (None when no API key is configured)
        ingredients: List of ingredients
        health_mode: 'weight_loss', 'gym_diet', 'diabetic_friendly'
        cuisine: Cuisine preference
        budget: Budget range

    Returns:
        Recipe dict. A failed online attempt adds "api_error" (the last failure),
        "api_errors" (every attempt) and "api_error_message" (plain language,
        safe to show to the user).
    """
    health_mode = normalise_choice(health_mode)
    cuisine = normalise_choice(cuisine)
    budget = normalise_choice(budget)

    if not ingredients:
        logger.warning("No ingredients provided")
        recipe = get_fallback_recipe(health_mode=health_mode, budget=budget)
        recipe["api_errors"] = []
        recipe["api_error"] = None
        recipe["api_error_message"] = "No ingredients were given, so an offline recipe was used."
        return recipe

    if not client:
        return _offline_recipe_result(
            ingredients,
            health_mode,
            budget,
            [{
                "kind": "no_client",
                "message": "No Groq API key is set (GROQ_API_KEY), so online recipes are switched off.",
                "detail": "get_groq_client() returned None",
                "status": None,
                "model": None,
            }],
        )

    logger.info(f"Generating recipe for: {', '.join(ingredients)}")
    prompt = build_recipe_prompt(ingredients, health_mode=health_mode, cuisine=cuisine, budget=budget)
    errors = []

    for model in TEXT_MODEL_CANDIDATES:
        for attempt in (1, 2):
            try:
                recipe_text = _request_recipe_text(client, model, prompt)
            except Exception as exc:
                failure = classify_recipe_error(exc, model)
                errors.append(failure)
                logger.error(
                    "Recipe generation failed on %s (attempt %d, %s): %s",
                    model, attempt, failure["kind"], failure["detail"],
                )
                if failure["kind"] == "rate_limit" and attempt == 1:
                    wait = _rate_limit_wait_seconds(exc)
                    logger.warning("Rate limited by Groq on %s, retrying once in %.1fs", model, wait)
                    time.sleep(wait)
                    continue
                break
            if recipe_text and len(str(recipe_text).strip()) >= 40:
                logger.info("Recipe generated successfully with %s", model)
                return {
                    "recipe": str(recipe_text).strip(),
                    "source": "groq_api",
                    "confidence": 0.95,
                    "ingredients_used": ingredients[:8],
                    "model": model,
                    "api_error": None,
                    "api_errors": errors,
                    "api_error_message": None,
                }
            failure = {
                "kind": "empty_reply",
                "message": f"Groq's {model} model sent back an empty or cut-off recipe.",
                "detail": f"reply length {len(str(recipe_text or '').strip())}",
                "status": None,
                "model": model,
            }
            errors.append(failure)
            logger.error("Empty recipe reply from %s: %s", model, failure["detail"])
            break

    return _offline_recipe_result(ingredients, health_mode, budget, errors)

# Edge Case Validators
NON_FOOD_WORDS = ("plate", "table", "hand", "camera", "flash")


def is_non_food_item(ingredient):
    """True when the name is a non-food thing, matched as a whole word only.

    Substring matching dropped real ingredients ("vegetable" contains "table"),
    so each word is matched on its own boundaries, with an optional plural.
    """
    text = str(ingredient or "")
    for word in NON_FOOD_WORDS:
        # a hyphenated compound ("flash-fried tofu") is its own word, not the
        # standalone object, so the boundaries exclude hyphens too
        if re.search(rf"(?<![\w-]){re.escape(word)}s?(?![\w-])", text, re.IGNORECASE):
            return True
    return False


def validate_ingredients_list(ingredients):
    """
    Validate and clean ingredients list
    Returns: (is_valid, message, cleaned_ingredients)
    """
    if not ingredients:
        return False, "❌ No ingredients detected. Please upload image or enter manually.", []
    
    if len(ingredients) == 1:
        return True, "⚠️ Only 1 ingredient detected. Showing variations...", ingredients
    
    if len(ingredients) > 15:
        msg = f"🔍 Too many items ({len(ingredients)}). Using top items for better recipes..."
        return True, msg, ingredients[:12]
    
    # Filter out obvious non-food items, matching whole words only, so a
    # real ingredient such as "vegetable" is not dropped for containing "table"
    filtered = [i for i in ingredients if not is_non_food_item(i)]
    
    if not filtered:
        return False, "❌ No valid food items found. Please check image.", []
    
    if len(filtered) < len(ingredients):
        msg = f"🧹 Filtered non-food items. Using {len(filtered)} ingredients."
        return True, msg, filtered
    
    return True, f"✅ Ready to cook! {len(ingredients)} ingredients found.", ingredients

def handle_junk_food_only(ingredients):
    """Check if only junk food detected"""
    junk_foods = ["chips", "soda", "candy", "chocolate", "fries", "burger", "pizza", "cake"]
    junk_count = sum(1 for ing in ingredients if any(jf in ing.lower() for jf in junk_foods))
    
    if junk_count >= len(ingredients) * 0.7:  # 70% junk food
        return True, "⚠️ Mostly junk food detected. Suggesting healthier alternatives..."
    
    return False, ""

def get_health_score(ingredients):
    """Calculate health score based on ingredients"""
    healthy_items = ["vegetables", "fruits", "beans", "chicken", "fish", "milk"]
    junk_items = ["chips", "soda", "candy", "fries"]
    
    healthy_count = sum(1 for ing in ingredients if any(h in ing.lower() for h in healthy_items))
    junk_count = sum(1 for ing in ingredients if any(j in ing.lower() for j in junk_items))
    
    if not ingredients:
        return 5
    
    score = (healthy_count / len(ingredients)) * 10
    score -= junk_count * 1.5
    
    return max(1, min(10, score))
