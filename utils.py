# Utility functions for ingredient detection, API calls, and edge case handling
import json
import logging
import os
import re
from datetime import datetime, timedelta

from groq import Groq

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

def estimate_freshness(ingredient):
    """
    Estimate freshness status of ingredient
    Returns: 'Fresh' / 'Use Soon' / 'Expiring'
    """
    ingredient_lower = ingredient.lower()
    
    # Try to find matching category
    for item_type, days in FRESHNESS_ESTIMATES.items():
        if item_type in ingredient_lower:
            # For demo: assume added today
            return "🟢 Fresh" if True else "🟡 Use Soon"
    
    return "🟢 Fresh (Unknown type)"

def calculate_waste_reduction(recipes_generated, ingredients_used):
    """Calculate waste reduction score"""
    if not ingredients_used:
        return 0
    
    usage_percentage = min((len(ingredients_used) / max(5, len(ingredients_used))) * 100, 100)
    recipes_multiplier = recipes_generated
    
    return int(usage_percentage / (recipes_multiplier + 1))

# Recipe Generation with Fallback
def generate_recipe_with_fallback(client, ingredients, health_mode=None, cuisine=None, budget=None):
    """
    Generate recipe with automatic fallback if API fails
    
    Args:
        client: Groq client
        ingredients: List of ingredients
        health_mode: 'weight_loss', 'gym_diet', 'diabetic_friendly'
        cuisine: Cuisine preference
        budget: Budget range
    
    Returns:
        Recipe dictionary
    """
    if not ingredients:
        logger.warning("No ingredients provided")
        return get_fallback_recipe(health_mode=health_mode, budget=budget)
    
    # Try API first
    try:
        if not client:
            raise Exception("Groq client not available")
        
        logger.info(f"Generating recipe for: {', '.join(ingredients)}")
        
        health_instruction = f"This recipe should be suitable for {health_mode.replace('_', ' ')} diet." if health_mode else ""
        cuisine_instruction = f"Make it {cuisine} cuisine." if cuisine else ""
        budget_instruction = f"Keep ingredients within budget." if budget else ""
        
        prompt = f"""Create ONE DETAILED recipe using these ingredients: {', '.join(ingredients[:8])}.
        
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
        
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=500,
            temperature=0.7
        )
        
        recipe_text = response.choices[0].message.content
        
        if not recipe_text or len(recipe_text) < 50:
            logger.warning("API returned empty or invalid recipe")
            return get_fallback_recipe(ingredients, health_mode, budget)
        
        logger.info("Recipe generated successfully via API")
        return {
            "recipe": recipe_text,
            "source": "groq_api",
            "confidence": 0.95,
            "ingredients_used": ingredients[:8]
        }
    
    except Exception as e:
        logger.warning(f"API recipe generation failed: {str(e)}. Using fallback...")
        return get_fallback_recipe(ingredients, health_mode, budget)

# Edge Case Validators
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
    
    # Filter out obvious non-food items
    non_food = ["plate", "table", "hand", "camera", "flash"]
    filtered = [i for i in ingredients if not any(nf in i.lower() for nf in non_food)]
    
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
