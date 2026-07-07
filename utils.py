# Utility functions for ingredient detection, API calls, and edge case handling
import logging
from datetime import datetime, timedelta
from groq import Groq
import os
from fallback_recipes import get_fallback_recipe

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
def detect_ingredients_from_image(client, base64_image, confidence_threshold=0.5):
    """
    Detect ingredients from image using Groq API with fallback
    
    Args:
        client: Groq client
        base64_image: Base64 encoded image
        confidence_threshold: Minimum confidence for detection
    
    Returns:
        {"items": [...], "confidence": 0.8, "valid": True/False}
    """
    if not client:
        logger.warning("Groq client unavailable, returning empty detection")
        return {"items": [], "confidence": 0.0, "valid": False, "message": "API unavailable"}
    
    try:
        logger.info("Attempting to detect ingredients from image...")
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {
                    "role": "user",
                    "content": """Analyze this fridge image and list ONLY the food items you can clearly see.
                    
                    Rules:
                    - List ONE item per line
                    - Be specific (e.g., 'Tomato' not 'Vegetable')
                    - Only include items you're confident about
                    - If image is unclear or has no food, say "NO_ITEMS_FOUND"
                    
                    Format: item1\nitem2\nitem3
                    
                    Here's the image: data:image/jpeg;base64,"""+ base64_image
                }
            ],
            max_tokens=200,
            temperature=0.3
        )
        
        content = response.choices[0].message.content.strip()
        
        # Check for no items detected
        if "NO_ITEMS_FOUND" in content or not content or len(content) < 3:
            logger.warning("No clear ingredients detected in image")
            return {
                "items": [],
                "confidence": 0.2,
                "valid": False,
                "message": "Image unclear or no food items detected. Please upload a clearer image or enter ingredients manually."
            }
        
        items = [item.strip() for item in content.split('\n') if item.strip()]
        
        # Filter out empty strings and duplicates
        items = list(set([item for item in items if len(item) > 2]))
        
        if not items:
            return {
                "items": [],
                "confidence": 0.1,
                "valid": False,
                "message": "Could not identify any ingredients. Please try again or enter manually."
            }
        
        # Calculate confidence based on number of items detected
        confidence = min(len(items) / 5, 1.0) * 0.95  # Max 95% confidence
        valid = len(items) > 0
        
        logger.info(f"Detected {len(items)} items with confidence {confidence:.2f}")
        
        return {
            "items": items,
            "confidence": confidence,
            "valid": valid,
            "message": f"✅ Detected {len(items)} ingredients"
        }
    
    except Exception as e:
        logger.error(f"Error detecting ingredients: {str(e)}")
        return {
            "items": [],
            "confidence": 0.0,
            "valid": False,
            "message": f"Detection failed: {str(e)}"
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
