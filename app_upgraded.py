#!/usr/bin/env python3
"""
Smart AI Kitchen & Sustainability Assistant
Hackathon-winning FridgeFusion upgrade with real-world impact features

Features:
- Food waste reduction tracking
- Ingredient freshness estimation
- Budget-based recipe suggestions
- Health-conscious recipe modes
- Manual ingredient input
- Robust fallback systems
- Comprehensive error handling
"""

import streamlit as st
from PIL import Image
import io
import base64
import os
from dotenv import load_dotenv
import logging
from datetime import datetime

# Import utility modules
from app_logic import (
    apply_detection_result,
    ingredient_tags_html,
    recipe_request_signature,
    should_generate,
)
from utils import (
    get_groq_client,
    detect_ingredients_from_image,
    generate_recipe_with_fallback,
    validate_ingredients_list,
    handle_junk_food_only,
    estimate_freshness,
    get_health_score,
    calculate_waste_reduction
)
import nutrition
from barcode import ingredient_label, lookup_barcode

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

# ============================================================================
# THEME CONFIGURATION
# ============================================================================

def apply_theme():
    """Apply light beige theme with warm accents to the Streamlit app"""
    st.markdown("""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&display=swap');
        
        * {
            font-family: 'Inter', sans-serif;
        }
        
        /* App background */
        .stApp {
            background: linear-gradient(135deg, #FAF7F2 0%, #F5F1E8 100%);
            background-attachment: fixed;
        }
        
        /* Main container */
        .main {
            background: transparent;
        }
        
        /* Headings */
        h1, h2, h3, h4, h5, h6 {
            color: #4A3728;
            font-weight: 700;
        }
        
        h1 {
            font-size: 2.5em;
            margin-bottom: 0.5em;
        }
        
        h2 {
            font-size: 2em;
            border-bottom: 3px solid #D4A574;
            padding-bottom: 0.5em;
            margin-top: 1.5em;
        }
        
        /* Button styling */
        .stButton > button {
            background-color: #D4A574;
            color: #FFFFFF;
            border: 2px solid #B8935F;
            border-radius: 8px;
            font-weight: 600;
            font-size: 1em;
            padding: 0.6em 1.5em;
            transition: all 0.3s ease;
            box-shadow: 0 4px 6px rgba(78, 55, 40, 0.15);
        }
        
        .stButton > button:hover {
            background-color: #C19563;
            border-color: #A67D52;
            transform: translateY(-2px);
            box-shadow: 0 6px 12px rgba(78, 55, 40, 0.25);
        }
        
        /* Text input styling */
        .stTextInput input,
        .stTextArea textarea,
        .stSelectbox select {
            background-color: #FFFFFF !important;
            color: #4A3728 !important;
            border: 2px solid #E8DCC8 !important;
            border-radius: 8px;
            padding: 0.8em;
            font-size: 1em;
            transition: all 0.3s ease;
        }
        
        .stTextInput input:focus,
        .stTextArea textarea:focus,
        .stSelectbox select:focus {
            border: 2px solid #D4A574 !important;
            box-shadow: 0 0 8px rgba(212, 165, 116, 0.3) !important;
            background-color: #FFFBF7 !important;
            color: #4A3728 !important;
        }
        
        /* Box styling */
        .stContainer {
            background-color: rgba(255, 255, 255, 0.8);
            border-radius: 12px;
            padding: 1.5em;
            border: 1px solid #E8DCC8;
            box-shadow: 0 4px 8px rgba(78, 55, 40, 0.1);
        }
        
        /* Success box */
        .success-box {
            background: linear-gradient(135deg, #E8F5E9 0%, #F1F8F6 100%);
            border-left: 5px solid #4CAF50;
            padding: 1.2em;
            border-radius: 8px;
            margin: 1em 0;
        }
        
        /* Warning box */
        .warning-box {
            background: linear-gradient(135deg, #FFF3E0 0%, #FFF8F5 100%);
            border-left: 5px solid #FF9800;
            padding: 1.2em;
            border-radius: 8px;
            margin: 1em 0;
        }
        
        /* Error box */
        .error-box {
            background: linear-gradient(135deg, #FFEBEE 0%, #FFF5F7 100%);
            border-left: 5px solid #F44336;
            padding: 1.2em;
            border-radius: 8px;
            margin: 1em 0;
        }
        
        /* Recipe box */
        .recipe-box {
            background: white;
            border: 2px solid #D4A574;
            border-radius: 10px;
            padding: 1.8em;
            margin: 1.5em 0;
            box-shadow: 0 6px 12px rgba(78, 55, 40, 0.12);
        }
        
        /* Ingredient tags */
        .ingredient-tag-wrap {
            line-height: 2.6;
            margin: 0.5em 0 1em 0;
        }
        
        .ingredient-tag {
            display: inline-block;
            background: linear-gradient(135deg, #D4A574 0%, #C19563 100%);
            color: white;
            padding: 0.6em 1.2em;
            border-radius: 20px;
            margin: 0.4em;
            font-size: 0.95em;
            font-weight: 600;
            box-shadow: 0 4px 8px rgba(78, 55, 40, 0.15);
        }
        
        /* Metric card */
        .metric-card {
            background: white;
            border: 2px solid #D4A574;
            border-radius: 12px;
            padding: 1.8em;
            text-align: center;
            box-shadow: 0 6px 12px rgba(78, 55, 40, 0.12);
        }
        
        /* Sidebar styling */
        .stSidebar {
            background: linear-gradient(135deg, #F5F1E8 0%, #EFEFEA 100%);
            border-right: 2px solid #E8DCC8;
        }
        
        .stSidebar h1, .stSidebar h2, .stSidebar h3 {
            color: #4A3728;
        }
        
        /* Info box */
        [data-testid="stAlert"] {
            background: rgba(212, 165, 116, 0.1);
            border: 2px solid #D4A574;
            border-radius: 8px;
        }
        </style>
        """, unsafe_allow_html=True)

# ============================================================================
# PAGE CONFIGURATION
# ============================================================================

st.set_page_config(
    page_title="Smart AI Kitchen Assistant",
    page_icon="🍳",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS for modern look
st.markdown("""
    <style>
    .main {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        min-height: 100vh;
    }
    .stApp {
        background: white;
    }
    h1 {
        color: #2d3436;
        font-size: 2.5em;
        margin-bottom: 0.2em;
    }
    h2 {
        color: #667eea;
        border-bottom: 3px solid #667eea;
        padding-bottom: 0.5em;
    }
    .ingredient-tag {
        display: inline-block;
        background: #667eea;
        color: white;
        padding: 0.5em 1em;
        border-radius: 20px;
        margin: 0.3em;
        font-size: 0.9em;
    }
    .recipe-box {
        background: #f8f9fa;
        border-left: 5px solid #667eea;
        padding: 1.5em;
        border-radius: 8px;
        margin: 1em 0;
    }
    .success-box {
        background: #d4edda;
        border: 1px solid #c3e6cb;
        color: #155724;
        padding: 1em;
        border-radius: 5px;
        margin: 0.5em 0;
    }
    .warning-box {
        background: #fff3cd;
        border: 1px solid #ffeaba;
        color: #856404;
        padding: 1em;
        border-radius: 5px;
        margin: 0.5em 0;
    }
    .error-box {
        background: #f8d7da;
        border: 1px solid #f5c6cb;
        color: #721c24;
        padding: 1em;
        border-radius: 5px;
        margin: 0.5em 0;
    }
    .metric-card {
        background: white;
        border: 2px solid #667eea;
        border-radius: 10px;
        padding: 1.5em;
        text-align: center;
    }
    </style>
    """, unsafe_allow_html=True)

# ============================================================================
# SESSION STATE INITIALIZATION
# ============================================================================

def init_session():
    """Initialize all session state variables"""
    defaults = {
        "page": "Home",
        "images": [],
        "detected_ingredients": [],
        "edited_ingredients": [],
        "generated_recipes": [],
        "health_mode": "None",
        "budget_mode": "No Preference",
        "cuisine_pref": "Any",
        "username": None,
        "meals_generated": 0,
        "waste_reduction_score": 0,
        "total_recipes": 0,
        "detection_confidence": 0.0,
        "detection_message": "",
        "detection_ok": False,
        "detection_error": None,
        "item_details": [],
        "api_status": "checking",
        # The request the shown recipes were generated for, so a rerun does not
        # call the API again for a request that has not changed.
        "recipe_request_signature": None,
        # The last barcode lookup, kept so a rerun does not call the API again
        "barcode_result": None,
        "barcode_flash": None,
        # An ingredient waiting to be added before the text area is drawn
        "pending_ingredient_add": None,
    }
    
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

init_session()

# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

MAX_IMAGE_SIDE = 1024  # keeps the vision request small and fast


def image_to_base64(image, max_side=MAX_IMAGE_SIDE):
    """Convert PIL image to base64, downscaled to a sensible size for vision"""
    try:
        working = image
        if working.mode != 'RGB':
            rgba = working.convert('RGBA')
            rgb_image = Image.new('RGB', rgba.size, (255, 255, 255))
            rgb_image.paste(rgba, mask=rgba.split()[3])
            working = rgb_image
        if max(working.size) > max_side:
            working = working.copy()
            working.thumbnail((max_side, max_side), Image.LANCZOS)

        buffered = io.BytesIO()
        working.save(buffered, format="JPEG", quality=85, optimize=True)
        return base64.b64encode(buffered.getvalue()).decode('utf-8')
    except Exception as e:
        logger.error(f"Error converting image: {str(e)}")
        return None

def display_ingredients_as_tags(ingredients):
    """Display ingredients as styled tags, wrapping naturally at any count"""
    if not ingredients:
        st.info("No ingredients to display")
        return
    
    # Every name is escaped in ingredient_tags_html before it reaches the HTML
    tags = ingredient_tags_html(ingredients)
    st.markdown(f"<div class='ingredient-tag-wrap'>{tags}</div>", unsafe_allow_html=True)

NUTRITION_FIELDS = (
    ("Calories", "kcal", "kcal"),
    ("Protein", "protein", "g"),
    ("Carbs", "carbs", "g"),
    ("Fat", "fat", "g"),
    ("Fibre", "fibre", "g"),
)


def render_nutrition_block(recipe):
    """Show the recipe's estimated nutrition, and how it was worked out."""
    st.markdown("#### 🥗 Nutrition estimate")
    try:
        estimate = nutrition.estimate_recipe(recipe)
    except Exception as exc:  # a broken estimate must never hide the recipe
        logger.error("Nutrition estimate failed: %s", exc)
        st.caption("The nutrition estimate could not be worked out for this recipe.")
        return

    if not estimate.get("ok"):
        st.caption(estimate.get("note") or "No nutrition estimate is available for this recipe.")
        return

    per_serving = estimate["per_serving"]
    columns = st.columns(len(NUTRITION_FIELDS))
    for column, (label, key, unit) in zip(columns, NUTRITION_FIELDS):
        value = per_serving.get(key)
        if value is None:
            continue
        shown = f"{value} kcal" if unit == "kcal" else f"{value} g"
        column.metric(f"{label} / serving", shown)

    total = estimate["total"]
    st.caption(
        f"Whole recipe: about {total['kcal']} kcal, {total['protein']} g protein, "
        f"{total['carbs']} g carbs, {total['fat']} g fat, {total['fibre']} g fibre, "
        f"split into {estimate['servings']} servings."
    )
    st.caption("This is an estimate from a local nutrition table, not a lab measurement or medical advice.")

    with st.expander("How this estimate was worked out"):
        st.write(estimate["note"])
        if estimate["matched"]:
            st.markdown("**Counted:**")
            for item in estimate["matched"]:
                amount = f"{item['grams']} g"
                if not item.get("amount_given"):
                    amount += " (typical portion)"
                st.markdown(f"- {item['line']} → {item['ingredient']}, {amount}, about {item['kcal']} kcal")
        if estimate["unmatched"]:
            st.markdown(
                "**Not counted, not in the local table:** " + ", ".join(estimate["unmatched"])
            )


def safe_api_call(func, fallback_value=None):
    """Safely call API with error handling"""
    try:
        return func()
    except Exception as e:
        logger.error(f"API call failed: {str(e)}")
        return fallback_value

# ============================================================================
# PAGE: HOME
# ============================================================================

def page_home():
    st.markdown("<h1>🍳 Smart AI Kitchen & Sustainability Assistant</h1>", unsafe_allow_html=True)
    st.markdown("#### Transform your ingredients into sustainable, healthy meals")
    
    col1, col2 = st.columns([2, 1])
    
    with col1:
        st.markdown("""
        ### 🌟 Features
        
        ✅ **AI-Powered Detection** - Upload a photo of your fridge  
        ✅ **Food Waste Reduction** - Track and reduce food waste  
        ✅ **Freshness Alerts** - Know which items to use first  
        ✅ **Budget Recipes** - Suggest recipes within your budget  
        ✅ **Health Modes** - Weight loss, gym diet, diabetic-friendly  
        ✅ **Offline Ready** - Works even without internet  
        
        ### 🎯 Why It Matters
        
        Food waste is a global problem. This app helps you:
        - Reduce household food waste by 30%
        - Make healthier dietary choices
        - Save money on groceries
        - Plan meals efficiently
        """)
    
    with col2:
        # Display stats
        st.markdown("### 📊 Your Impact")
        
        metric1, metric2 = st.columns(2)
        with metric1:
            st.markdown(f"""
            <div class='metric-card'>
            <h3>🍽️</h3>
            <h4>{st.session_state.total_recipes}</h4>
            <p>Recipes Generated</p>
            </div>
            """, unsafe_allow_html=True)
        
        with metric2:
            st.markdown(f"""
            <div class='metric-card'>
            <h3>♻️</h3>
            <h4>{st.session_state.waste_reduction_score}%</h4>
            <p>Waste Reduction</p>
            </div>
            """, unsafe_allow_html=True)
    
    # Call to action
    st.markdown("---")
    if st.button("🚀 Get Started", use_container_width=True, key="start_btn"):
        st.session_state.page = "Analyze Fridge"
        st.rerun()

# ============================================================================
# PAGE: ANALYZE FRIDGE
# ============================================================================

def page_analyze_fridge():
    st.markdown("<h2>📸 Upload or Analyze Your Fridge</h2>", unsafe_allow_html=True)
    
    col1, col2 = st.columns([1.5, 1])
    
    with col1:
        st.markdown("### Method 1: Upload Image")
        uploaded_file = st.file_uploader(
            "Choose a fridge image...",
            type=["jpg", "jpeg", "png"],
            help="Clear, well-lit images work best"
        )
        
        if uploaded_file:
            image = Image.open(uploaded_file)
            st.image(image, caption="Uploaded image", use_container_width=True)
            
            if get_groq_client() is None:
                st.info(
                    "Automatic detection needs a Groq API key. Add GROQ_API_KEY to your .env file, "
                    "or use Method 2 to type your ingredients."
                )
            
            if st.button("🤖 Detect Ingredients", use_container_width=True, key="detect_btn"):
                with st.spinner("🔍 Looking at your photo..."):
                    client = get_groq_client()
                    base64_img = image_to_base64(image)
                    
                    if not base64_img:
                        detection = {
                            "items": [],
                            "item_details": [],
                            "confidence": 0.0,
                            "valid": False,
                            "message": "That image could not be processed. Try another photo, or enter ingredients manually.",
                            "error": "image_encoding",
                        }
                    else:
                        detection = detect_ingredients_from_image(client, base64_img)
                    
                    # A new photo is a new list: this also clears the edits
                    # made for the previous photo.
                    apply_detection_result(st.session_state, detection, uploaded_file.name)
                
                if st.session_state.detection_ok and st.session_state.detected_ingredients:
                    st.session_state.page = "Edit Ingredients"
                    st.rerun()
            
            # The outcome of the last attempt stays visible, including when it failed
            if (
                st.session_state.detection_message
                and st.session_state.get("detection_file") == uploaded_file.name
            ):
                if st.session_state.detection_ok:
                    st.success(st.session_state.detection_message)
                else:
                    st.error(st.session_state.detection_message)
                    st.caption(
                        "Nothing was added. Use **Method 2: Manual Input** to type what you have, "
                        "or try a clearer photo."
                    )
    
    with col2:
        st.markdown("### Method 2: Manual Input")
        st.markdown("""
        Can't upload an image? No problem!
        
        Manually enter your ingredients and we'll suggest recipes.
        """)
        
        if st.button("📝 Enter Manually", use_container_width=True, key="manual_btn"):
            st.session_state.page = "Edit Ingredients"
            st.rerun()

# ============================================================================
# PAGE: EDIT INGREDIENTS
# ============================================================================

def page_edit_ingredients():
    st.markdown("<h2>✏️ Review & Edit Ingredients</h2>", unsafe_allow_html=True)

    # A barcode lookup can add an ingredient, but the text box is a widget and
    # cannot be changed once it is drawn. So the add is queued on the previous
    # run and applied here, before the box exists.
    pending = st.session_state.pop("pending_ingredient_add", None)
    if pending:
        current = st.session_state.get("ingredients_text")
        if current is None:
            current = "\n".join(
                st.session_state.edited_ingredients or st.session_state.detected_ingredients or []
            )
        lines = [line.strip() for line in str(current).split("\n") if line.strip()]
        if pending.strip().lower() not in [line.lower() for line in lines]:
            lines.append(pending.strip())
        st.session_state.ingredients_text = "\n".join(lines)
    
    # Show detected ingredients if any
    if st.session_state.detected_ingredients:
        st.markdown(f"### Detected ({len(st.session_state.detected_ingredients)} items)")
        if st.session_state.detection_message:
            st.success(st.session_state.detection_message)
        st.markdown(f"Confidence: {st.session_state.detection_confidence*100:.1f}%")
        display_ingredients_as_tags(st.session_state.detected_ingredients)
        
        item_details = st.session_state.get("item_details") or []
        if item_details:
            with st.expander("What the photo showed, item by item"):
                for detail in item_details:
                    percent = float(detail.get("confidence", 0.0)) * 100
                    st.markdown(f"- **{detail.get('name', '?')}** - {percent:.0f}% confidence")
                st.caption("These are the model's own estimates. Edit the list below if anything looks wrong.")
    
    # Manual input section
    st.markdown("### Add or Edit Ingredients")
    
    if "ingredients_text" not in st.session_state:
        st.session_state.ingredients_text = "\n".join(
            st.session_state.edited_ingredients or st.session_state.detected_ingredients or []
        )

    manual_input = st.text_area(
        "Enter ingredients (one per line):",
        height=150,
        placeholder="Tomato\nOnion\nGarlic\n...",
        key="ingredients_text",
    )
    
    # Packaged items: a barcode typed or pasted is looked up in Open Food Facts
    with st.expander("📦 Add a packaged item by barcode", expanded=False):
        flash = st.session_state.pop("barcode_flash", None)
        if flash:
            st.success(flash)
        barcode_col, button_col = st.columns([3, 1])
        with barcode_col:
            barcode_text = st.text_input(
                "Barcode (the digits under the bars)",
                key="barcode_input",
                placeholder="e.g. 8901262010016",
            )
        with button_col:
            st.write("")
            look_up = st.button("Look up", use_container_width=True, key="barcode_lookup_btn")

        if look_up:
            with st.spinner("Checking Open Food Facts..."):
                st.session_state.barcode_result = lookup_barcode(barcode_text)

        barcode_result = st.session_state.get("barcode_result")
        if barcode_result:
            if not barcode_result.get("ok"):
                st.warning(barcode_result.get("message") or "That barcode could not be looked up.")
            else:
                st.success(barcode_result.get("message") or "Product found.")
                heading = barcode_result.get("name") or ""
                if barcode_result.get("brand"):
                    heading += f" · {barcode_result['brand']}"
                if barcode_result.get("quantity"):
                    heading += f" · {barcode_result['quantity']}"
                st.markdown(f"**{heading}**")
                per_100g = barcode_result.get("per_100g")
                if per_100g:
                    parts = [
                        f"{per_100g['kcal']} kcal" if per_100g.get("kcal") is not None else None,
                        f"protein {per_100g['protein']} g" if per_100g.get("protein") is not None else None,
                        f"carbs {per_100g['carbs']} g" if per_100g.get("carbs") is not None else None,
                        f"fat {per_100g['fat']} g" if per_100g.get("fat") is not None else None,
                        f"fibre {per_100g['fibre']} g" if per_100g.get("fibre") is not None else None,
                    ]
                    st.markdown("Per 100 g: " + " · ".join(part for part in parts if part))
                st.caption(
                    "Data from Open Food Facts, a free open database filled in by contributors."
                    + (" Saved from an earlier lookup, so it did not use the network again."
                       if barcode_result.get("cached") else "")
                )
                if st.button(f"➕ Add {barcode_result.get('name')} to my ingredients", key="barcode_add_btn"):
                    st.session_state.pending_ingredient_add = ingredient_label(barcode_result)
                    st.session_state.barcode_flash = f"Added {barcode_result.get('name')} to your ingredient list."
                    st.session_state.barcode_result = None
                    st.rerun()

    # Process ingredients
    edited_list = [item.strip() for item in manual_input.split('\n') if item.strip()]
    st.session_state.edited_ingredients = edited_list
    
    # Validate ingredients
    if edited_list:
        is_valid, message, cleaned = validate_ingredients_list(edited_list)
        
        if is_valid:
            st.success(message)
            st.session_state.edited_ingredients = cleaned
        else:
            st.error(message)
            return
        
        # Check for junk food
        is_junk, junk_msg = handle_junk_food_only(cleaned)
        if is_junk:
            st.warning(junk_msg)
        
        # Display freshness
        st.markdown("### Freshness Status")
        fresh_cols = st.columns(min(3, len(cleaned)))
        for i, ingredient in enumerate(cleaned[:3]):
            with fresh_cols[i % len(fresh_cols)]:
                freshness = estimate_freshness(ingredient)
                st.markdown(f"**{ingredient}**: {freshness}")
        
        # Health score
        health = get_health_score(cleaned)
        st.markdown(f"### Health Score: {health:.1f}/10")
        progress = health / 10
        st.progress(progress)
        
        # Preferences
        st.markdown("---")
        st.markdown("### Your Preferences")
        
        col1, col2, col3 = st.columns(3)
        
        with col1:
            health_mode = st.selectbox(
                "Health Mode:",
                ["None", "Weight Loss", "Gym Diet", "Diabetic Friendly"],
                key="health_mode_select"
            )
            st.session_state.health_mode = health_mode
        
        with col2:
            budget = st.selectbox(
                "Budget:",
                ["No Preference", "Under ₹100", "₹100-₹200", "₹200+"],
                key="budget_select"
            )
            st.session_state.budget_mode = budget
        
        with col3:
            cuisine = st.selectbox(
                "Cuisine:",
                ["Any", "Indian", "Italian", "Asian", "Mexican", "Mediterranean"],
                key="cuisine_select"
            )
            st.session_state.cuisine_pref = cuisine
        
        # Navigation buttons
        st.markdown("---")
        st.markdown("<h3 style='text-align: center; color: #4A3728;'>What would you like to do next?</h3>", unsafe_allow_html=True)
        
        btn_col1, btn_col2, btn_col3 = st.columns(3, gap="medium")
        
        with btn_col1:
            if st.button("🏠 Home", use_container_width=True, key="home_btn"):
                st.session_state.page = "Home"
                st.rerun()
        
        with btn_col2:
            if st.button("⬅️ Previous Step", use_container_width=True, key="prev_btn"):
                st.session_state.page = "Analyze Fridge"
                st.rerun()
        
        with btn_col3:
            if st.button("✅ Confirm & Generate", use_container_width=True, key="gen_recipe"):
                st.session_state.page = "Generate Recipes"
                st.rerun()
    else:
        st.info("Please enter at least one ingredient to continue.")

# ============================================================================
# PAGE: GENERATE RECIPES
# ============================================================================

def page_generate_recipes():
    st.markdown("<h2>🍲 Your Recipes</h2>", unsafe_allow_html=True)
    
    ingredients = st.session_state.edited_ingredients or st.session_state.detected_ingredients
    
    if not ingredients:
        st.error("No ingredients found. Please go back and add ingredients.")
        if st.button("Go back"):
            st.session_state.page = "Edit Ingredients"
            st.rerun()
        return
    
    st.markdown(f"**Using ingredients:** {', '.join(ingredients)}")
    
    # Generate only when the request actually changed, or the user asked again,
    # so a plain rerun neither calls the API nor moves the counters
    health_mode_normalized = st.session_state.health_mode.lower().replace(" ", "_") if st.session_state.health_mode != "None" else None
    request_signature = recipe_request_signature(
        ingredients,
        health_mode_normalized,
        st.session_state.cuisine_pref,
        st.session_state.budget_mode,
    )
    asked_again = bool(st.session_state.pop("regenerate_requested", False))

    if should_generate(
        st.session_state.get("recipe_request_signature"), request_signature, asked_again
    ):
        with st.spinner("👨‍🍳 Generating recipes..."):
            client = get_groq_client()

            recipe = generate_recipe_with_fallback(
                client,
                ingredients,
                health_mode=health_mode_normalized,
                cuisine=st.session_state.cuisine_pref,
                budget=st.session_state.budget_mode
            )

            st.session_state.generated_recipes = [recipe] if recipe else []
            st.session_state.recipe_request_signature = request_signature
            st.session_state.total_recipes += 1
    
    # Display recipes
    if st.session_state.generated_recipes:
        for i, recipe in enumerate(st.session_state.generated_recipes, 1):
            st.markdown(f"### Recipe {i}")
            
            # Show confidence
            confidence = recipe.get("confidence", 0.7)
            confidence_color = "🟢" if confidence > 0.8 else "🟡" if confidence > 0.6 else "🔴"
            st.markdown(f"{confidence_color} Confidence: {confidence*100:.0f}%")
            
            # Show source, and the real reason when the online call failed
            source = recipe.get("source", "unknown")
            if source == "offline_database":
                api_error = recipe.get("api_error") or {}
                reason = recipe.get("api_error_message") or "The online recipe service could not be used."
                st.warning(f"⚠️ Groq could not write this recipe, so it comes from the offline recipe database.\n\n**Reason:** {reason}")
                with st.expander("What exactly went wrong"):
                    st.write(f"**Error type:** `{api_error.get('kind', 'unknown')}`")
                    if api_error.get("model"):
                        st.write(f"**Model:** `{api_error['model']}`")
                    if api_error.get("status"):
                        st.write(f"**HTTP status:** {api_error['status']}")
                    if api_error.get("detail"):
                        st.code(api_error["detail"])
                    attempted = []
                    for failure in recipe.get("api_errors") or []:
                        if failure.get("model") and failure["model"] not in attempted:
                            attempted.append(failure["model"])
                    if attempted:
                        st.write("**Models tried:** " + ", ".join(f"`{name}`" for name in attempted))
            elif source == "groq_api" and recipe.get("model"):
                st.caption(f"Written by {recipe['model']}")
            
            # Display recipe
            recipe_content = recipe.get("recipe", {})
            
            if isinstance(recipe_content, dict):
                recipe_text = recipe.get("recipe_text", "")
                if recipe_text:
                    st.markdown(recipe_text)
                else:
                    for key, value in recipe_content.items():
                        if key != "note":
                            st.markdown(f"**{key.title()}:** {value}")
                
                # Note for offline (only if dict)
                if recipe_content.get("note"):
                    st.info(recipe_content["note"])
            else:
                st.markdown(recipe_content)

            st.divider()
            render_nutrition_block(recipe)
    
    # Stats update
    st.session_state.waste_reduction_score = calculate_waste_reduction(
        st.session_state.total_recipes,
        ingredients
    )
    
    # Actions
    col1, col2, col3 = st.columns(3)
    
    with col1:
        if st.button("🔄 Generate Another", use_container_width=True):
            # Ask for one fresh recipe on the next run, keeping the counters in step
            st.session_state.regenerate_requested = True
            st.rerun()
    
    with col2:
        if st.button("✏️ Edit Ingredients", use_container_width=True):
            st.session_state.page = "Edit Ingredients"
            st.rerun()
    
    with col3:
        if st.button("🏠 Home", use_container_width=True):
            st.session_state.page = "Home"
            st.rerun()

# ============================================================================
# SIDEBAR NAVIGATION
# ============================================================================

def render_sidebar():
    st.sidebar.markdown("# 🍳 Smart Kitchen Assistant")
    st.sidebar.markdown("---")
    
    # Navigation
    st.sidebar.markdown("## Navigation")
    
    pages = {
        "🏠 Home": "Home",
        "📸 Analyze Fridge": "Analyze Fridge",
        "✏️ Edit Ingredients": "Edit Ingredients",
        "🍲 Generate Recipes": "Generate Recipes"
    }
    
    for label, page in pages.items():
        if st.sidebar.button(label, use_container_width=True, key=f"nav_{page}"):
            st.session_state.page = page
            st.rerun()
    
    st.sidebar.markdown("---")
    
    # Statistics
    st.sidebar.markdown("## 📊 Your Impact")
    st.sidebar.metric("Total Recipes", st.session_state.total_recipes)
    st.sidebar.metric("Waste Reduction", f"{st.session_state.waste_reduction_score}%")
    
    st.sidebar.markdown("---")
    
    # About
    st.sidebar.markdown("""
    ## ℹ️ About
    
    Smart AI Kitchen is designed to:
    - Reduce food waste
    - Suggest healthy recipes
    - Work offline if needed
    - Help you cook efficiently
    
    **Built with:** Streamlit + Groq AI
    """)

# ============================================================================
# MAIN APP
# ============================================================================

def main():
    apply_theme()
    render_sidebar()
    
    # Route to correct page
    if st.session_state.page == "Home":
        page_home()
    elif st.session_state.page == "Analyze Fridge":
        page_analyze_fridge()
    elif st.session_state.page == "Edit Ingredients":
        page_edit_ingredients()
    elif st.session_state.page == "Generate Recipes":
        page_generate_recipes()
    else:
        page_home()

if __name__ == "__main__":
    main()
