# Fallback Recipe Database - Used when API fails
# This ensures the app never crashes due to API unavailability

FALLBACK_RECIPES = {
    "basic": {
        "Vegetable Stir Fry": {
            "ingredients": ["vegetables", "oil", "salt"],
            "steps": ["Heat oil", "Add vegetables", "Stir fry until cooked", "Season and serve"],
            "time": "15 min",
            "difficulty": "Easy",
            "health_score": 8
        },
        "Simple Pasta": {
            "ingredients": ["pasta", "salt", "water"],
            "steps": ["Boil water with salt", "Add pasta", "Cook until done", "Drain and serve"],
            "time": "10 min",
            "difficulty": "Easy",
            "health_score": 5
        },
        "Rice and Beans": {
            "ingredients": ["rice", "beans", "water", "salt"],
            "steps": ["Cook rice", "Boil beans", "Mix together", "Add salt to taste"],
            "time": "20 min",
            "difficulty": "Easy",
            "health_score": 7
        }
    },
    "health_modes": {
        "weight_loss": {
            "Grilled Vegetables": {
                "ingredients": ["vegetables", "olive oil", "lemon"],
                "steps": ["Slice vegetables", "Grill until tender", "Squeeze lemon juice"],
                "calories": 150,
                "protein": "5g"
            },
            "Egg White Salad": {
                "ingredients": ["egg whites", "lettuce", "vegetables"],
                "steps": ["Cook egg whites", "Chop vegetables", "Mix in salad bowl"],
                "calories": 120,
                "protein": "15g"
            }
        },
        "gym_diet": {
            "Protein Rice Bowl": {
                "ingredients": ["rice", "chicken/tofu", "vegetables"],
                "steps": ["Cook rice", "Grill protein", "Mix with vegetables"],
                "calories": 450,
                "protein": "30g"
            },
            "Oats with Banana": {
                "ingredients": ["oats", "banana", "milk", "honey"],
                "steps": ["Cook oats in milk", "Add banana slices", "Drizzle honey"],
                "calories": 350,
                "protein": "12g"
            }
        },
        "diabetic_friendly": {
            "Low Carb Salad": {
                "ingredients": ["leafy greens", "cucumber", "tomato", "olive oil"],
                "steps": ["Chop vegetables", "Mix greens", "Add dressing"],
                "carbs": "8g",
                "fiber": "4g"
            },
            "Vegetable Soup": {
                "ingredients": ["vegetables", "broth", "herbs"],
                "steps": ["Boil broth", "Add vegetables", "Simmer until soft"],
                "carbs": "12g",
                "fiber": "5g"
            }
        }
    },
    "budget_recipes": {
        "under_100": [
            "Dal Rice",
            "Vegetable Curry",
            "Chapati with Pickle",
            "Simple Lentil Soup"
        ],
        "100_200": [
            "Chicken Fried Rice",
            "Paneer Curry",
            "Egg Fried Rice",
            "Fish Curry"
        ]
    }
}

def get_fallback_recipe(ingredients=None, health_mode=None, budget=None):
    """
    Get a fallback recipe when API fails
    
    Args:
        ingredients: List of detected ingredients
        health_mode: 'weight_loss', 'gym_diet', or 'diabetic_friendly'
        budget: Budget range (e.g., 'under_100', '100_200')
    
    Returns:
        Dictionary with recipe details
    """
    try:
        if health_mode and health_mode in FALLBACK_RECIPES["health_modes"]:
            recipes = FALLBACK_RECIPES["health_modes"][health_mode]
            recipe_name = list(recipes.keys())[0]
            return {
                "name": recipe_name,
                "recipe": recipes[recipe_name],
                "source": "offline_database",
                "confidence": 0.7
            }
        
        if budget and budget in FALLBACK_RECIPES["budget_recipes"]:
            recipe_name = FALLBACK_RECIPES["budget_recipes"][budget][0]
            return {
                "name": recipe_name,
                "recipe": {"note": f"Budget-friendly meal within your range"},
                "source": "offline_database",
                "confidence": 0.6
            }
        
        # Return a basic recipe
        recipe_name = list(FALLBACK_RECIPES["basic"].keys())[0]
        return {
            "name": recipe_name,
            "recipe": FALLBACK_RECIPES["basic"][recipe_name],
            "source": "offline_database",
            "confidence": 0.5
        }
    except Exception as e:
        return {
            "name": "Basic Meal",
            "recipe": {"note": "Use available ingredients to prepare a meal"},
            "source": "offline_database",
            "error": str(e)
        }
