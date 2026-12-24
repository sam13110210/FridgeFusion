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
from datetime import date, datetime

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
import pantry
import expiry_reader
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
        # The last pack photo read, kept so the form below it can be filled in
        "pack_read": None,
        # A one-line confirmation shown once at the top of the pantry page
        "pantry_flash": None,
        "pantry_import_report": None,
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
    
    # What is about to go off, from the pantry
    render_use_tonight()

    # Call to action
    st.markdown("---")
    if st.button("🚀 Get Started", use_container_width=True, key="start_btn"):
        st.session_state.page = "Analyze Fridge"
        st.rerun()

# ============================================================================
# PANTRY
# ============================================================================

@st.cache_resource(show_spinner=False)
def get_pantry_store():
    """One pantry for the app, backed by the local SQLite file."""
    return pantry.PantryStore()


def _friendly_date(value, today=None):
    """A date as people say it, with the year only when it is not this one."""
    day = pantry.to_date(value)
    if not day:
        return "no date"
    today = pantry.to_date(today) or date.today()
    if day.year == today.year:
        return day.strftime("%d %b").lstrip("0")
    return day.strftime("%d %b %Y").lstrip("0")


def _shelf_life_line(store, name):
    """The default the app would use for this item, in one sentence."""
    days, key = pantry.shelf_life_days(name, store.shelf_life_overrides())
    which = pantry.SHELF_LIFE_LABELS.get(key, "anything else") if key else "anything else"
    return f"{days} days for {which.lower()}"


def render_use_tonight():
    """The home-page list of what to cook first, and the button that cooks it."""
    st.markdown("---")
    st.markdown("### 🕒 Use these tonight")

    try:
        store = get_pantry_store()
        items = store.items()
    except Exception as exc:  # a broken pantry file must not take the home page down
        logger.error("Pantry could not be opened: %s", exc)
        st.caption("The pantry could not be opened just now.")
        return

    tonight = pantry.use_tonight(items)
    if not tonight:
        if items:
            st.caption(
                "Nothing in the pantry is close to its date yet. "
                f"{len(items)} item{'s' if len(items) != 1 else ''} in the pantry."
            )
        else:
            st.caption("The pantry is empty. Add what is in the kitchen on the Pantry page.")
        return

    for row in tonight:
        if row["flag"]:
            st.markdown(f"- **{row['name']}** - {row['label']}")
        else:
            st.markdown(f"- {row['name']} - {row['label']}")
    st.caption(
        "These are dates, not a verdict on the food. Check anything that has passed its date before you use it."
    )

    if st.button("🍳 Cook these tonight", use_container_width=True, key="cook_tonight_btn"):
        ingredients = pantry.recipe_ingredients(items)
        if ingredients:
            st.session_state.edited_ingredients = ingredients
            st.session_state.ingredients_text = "\n".join(ingredients)
            st.session_state.page = "Generate Recipes"
            st.rerun()
        else:
            st.warning("There is nothing in the pantry to cook with yet.")


def _pack_confirmation(store, result):
    """Show what was read off the pack and let the user fix it before saving."""
    st.markdown("##### Check what was read")
    if result.get("ok"):
        st.success(result.get("message") or "Read the pack.")
        if result.get("printed_date"):
            kind = str(result.get("date_kind") or "none").replace("_", " ")
            st.caption(f'Printed on the pack: "{result["printed_date"]}"' + (f" · {kind}" if kind != "none" else ""))
        if result.get("note"):
            st.caption(result["note"])
        if result.get("confidence") is not None and result.get("confidence") < 0.5:
            st.warning("The model was not sure about this one. Check the name and the date below.")
    else:
        st.warning(result.get("message") or "That pack could not be read.")
        st.caption(
            "You can still add the item below: the date is filled in from the default shelf life "
            "for that item, and you can change it."
        )

    read_date = pantry.to_date(result.get("date"))
    packed_on = pantry.to_date(result.get("packed_on"))
    added_on = date.today()
    name_default = result.get("item_name") or ""
    # A packing date is counted from, not used as the date it goes off.
    default_from = packed_on or added_on
    default_date = read_date or pantry.to_date(
        pantry.default_expiry(name_default, default_from, store.shelf_life_overrides())
    )

    # A new photo is a new form: the keys carry the read, so the fields refill
    # with what this pack said instead of keeping the last pack's values.
    token = abs(
        hash(
            (
                result.get("photo") or "",
                result.get("printed_date") or "",
                result.get("item_name") or "",
                result.get("packed_on") or "",
            )
        )
    )
    with st.form(f"pantry_pack_form_{token}"):
        name = st.text_input("Item", value=name_default, key=f"pack_name_{token}")
        quantity = st.text_input(
            "Quantity, if the pack says (optional)", value="", key=f"pack_quantity_{token}"
        )
        expiry = st.date_input("Use by", value=default_date, key=f"pack_expiry_{token}")
        if packed_on and not read_date:
            st.caption(
                f"The date on the pack is when it was made ({_friendly_date(packed_on)}), so the "
                "default is counted from that day."
            )
        st.caption(
            f"Default shelf life for this item: {_shelf_life_line(store, name or name_default)}. "
            "Change the date if the pack says something else."
        )
        saved = st.form_submit_button("Add to the pantry", use_container_width=True)

    if saved:
        clean_name = name.strip()
        if not clean_name:
            st.error("Give the item a name first.")
            return
        source = "printed" if read_date and expiry == read_date else (
            "default" if expiry == default_date else "typed"
        )
        store.add(
            name=clean_name,
            quantity=quantity,
            added_on=added_on,
            expiry=expiry,
            expiry_source=source,
            note=(f'read from the pack as "{result.get("printed_date")}"' if result.get("printed_date") else None),
        )
        st.session_state.pantry_flash = (
            f"Added {clean_name} to the pantry, date {_friendly_date(expiry)} ({source})."
        )
        st.session_state.pack_read = None
        st.rerun()


def _pack_reader(store):
    """Photo of a pack in, item and date out, with the user confirming."""
    st.markdown("#### 📷 Read the date off a pack")
    st.caption(
        "Photograph the packet with the printed date in view. The same Groq vision model that "
        "reads your fridge reads the name and the date, and you check both before they are saved."
    )

    photo = st.file_uploader(
        "Photo of the pack", type=["jpg", "jpeg", "png"], key="pantry_pack_photo"
    )
    if photo is not None:
        image = None
        try:
            image = Image.open(photo)
            st.image(image, width=260)
        except Exception as exc:
            logger.error("Pack photo could not be opened: %s", exc)
            st.error("That file could not be opened as a photo. Try a JPEG or PNG.")

        if image is not None and st.button("🔎 Read the date", key="pantry_read_btn"):
            with st.spinner("Reading the pack..."):
                client = get_groq_client()
                base64_img = image_to_base64(image)
                result = expiry_reader.read_pack_date(client, base64_img)
            result["photo"] = photo.name
            st.session_state.pack_read = result

    result = st.session_state.get("pack_read")
    if result:
        _pack_confirmation(store, result)


def _manual_add(store):
    """Adding an item by hand, including a date the user types off the pack."""
    st.markdown("#### ✍️ Add an item by hand")
    with st.form("pantry_manual_form"):
        name = st.text_input("Item", key="manual_name", placeholder="Paneer")
        quantity = st.text_input(
            "Quantity, if known (optional)", key="manual_quantity", placeholder="200 g"
        )
        added_on = st.date_input("Date it went in", value=date.today(), key="manual_added")
        printed = st.text_input(
            "Date printed on the pack (optional)",
            key="manual_printed",
            placeholder="12/03/27, 05/2027 or 12 JAN 2027",
        )
        use_default = st.checkbox(
            "No readable date - use the default shelf life", value=True, key="manual_use_default"
        )
        st.caption(
            "Defaults are per item and can be changed further down this page. "
            "Milk 3 days, paneer 4, curd 5, bread 4, eggs 21, onions 14, tomatoes 5, "
            "leafy greens 3, and 5 days for anything else."
        )
        submitted = st.form_submit_button("Add to the pantry", use_container_width=True)

    if not submitted:
        return

    clean_name = name.strip()
    if not clean_name:
        st.error("Give the item a name first.")
        return

    typed = printed.strip()
    if typed:
        read = expiry_reader.parse_printed_date(typed, today=added_on)
        if not read["date"]:
            st.error(
                f'"{typed}" is not a date this app can read. Try 12/03/27, 05/2027, '
                "12 JAN 2027 or 2027-03-12, or leave the box empty to use the default shelf life."
            )
            return
        expiry = read["date"]
        source = "printed"
        st.session_state.pantry_flash = (
            f"Added {clean_name} to the pantry, date {_friendly_date(expiry)} "
            f'(read from "{typed}").'
        )
        if read["ambiguous"]:
            st.session_state.pantry_flash += " " + read["note"]
    elif use_default:
        expiry = pantry.to_date(
            pantry.default_expiry(clean_name, added_on, store.shelf_life_overrides())
        )
        source = "default"
        st.session_state.pantry_flash = (
            f"Added {clean_name} to the pantry with the default shelf life "
            f"({_shelf_life_line(store, clean_name)}), so {_friendly_date(expiry)}."
        )
    else:
        st.error("Either type the date printed on the pack, or tick the box to use the default shelf life.")
        return

    store.add(
        name=clean_name,
        quantity=quantity,
        added_on=added_on,
        expiry=expiry,
        expiry_source=source,
    )
    st.rerun()


def _pantry_item_rows(store, items):
    """Every item with its days left, and the controls to fix or remove it."""
    for item in items:
        row = pantry.describe(item)
        columns = st.columns([2.2, 1.5, 2.0, 0.9])
        with columns[0]:
            line = f"**{row['name']}**"
            if row.get("quantity"):
                line += f" · {row['quantity']}"
            st.markdown(line)
            st.caption(f"in on {_friendly_date(row.get('added_on'))}")
        with columns[1]:
            st.markdown(_friendly_date(row.get("expiry_on")))
        with columns[2]:
            if row["flag"]:
                st.markdown(f"⚠️ {row['label']}")
            else:
                st.caption(row["label"])
        with columns[3]:
            with st.expander("Edit"):
                with st.form(f"pantry_edit_{row['id']}"):
                    new_name = st.text_input("Item", value=row["name"], key=f"edit_name_{row['id']}")
                    new_quantity = st.text_input(
                        "Quantity", value=row.get("quantity") or "", key=f"edit_qty_{row['id']}"
                    )
                    no_date = st.checkbox(
                        "No date on it",
                        value=row.get("expiry_on") is None,
                        key=f"edit_nodate_{row['id']}",
                    )
                    new_expiry = st.date_input(
                        "Use by",
                        value=pantry.to_date(row.get("expiry_on")) or date.today(),
                        key=f"edit_expiry_{row['id']}",
                    )
                    save = st.form_submit_button("Save")
                    remove = st.form_submit_button("Remove from pantry")

                if save:
                    try:
                        store.update(
                            row["id"],
                            name=new_name,
                            quantity=new_quantity,
                            expiry_on=None if no_date else new_expiry,
                            expiry_source="none" if no_date else (
                                row.get("expiry_source") or "typed"
                            ),
                        )
                        st.session_state.pantry_flash = f"Saved {new_name.strip()}."
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
                if remove:
                    store.remove(row["id"])
                    st.session_state.pantry_flash = f"Removed {row['name']} from the pantry."
                    st.rerun()


def _shelf_life_editor(store):
    """The default days for each kind of item, editable and saved."""
    with st.expander("⚙️ Default shelf life, in days"):
        st.caption(
            "These are used only when a pack has no readable date. Change any number and save; "
            "the saved numbers are used for items you add from then on."
        )
        rows = pantry.shelf_life_table(store.shelf_life_overrides())
        with st.form("pantry_shelf_life_form"):
            values = {}
            columns = st.columns(3)
            for index, row in enumerate(rows):
                values[row["key"]] = columns[index % 3].number_input(
                    row["label"],
                    min_value=1,
                    max_value=365,
                    value=int(row["days"]),
                    key=f"shelf_life_{row['key']}",
                )
            saved = st.form_submit_button("Save defaults")
        if saved:
            store.set_shelf_life_overrides(values)
            st.session_state.pantry_flash = "Saved the default shelf life."
            st.rerun()


def _pantry_transfer(store):
    """Export the pantry to JSON, or bring one back in."""
    with st.expander("💾 Keep a copy: export and import"):
        st.caption(
            "The pantry is a file on the server that runs this app, not an account. It survives "
            "moving between pages and a browser refresh, and it is wiped when the app is "
            "redeployed or restarted. Download it here before that happens and import it back "
            "afterwards."
        )
        st.download_button(
            "⬇️ Download the pantry as JSON",
            data=store.export_json(),
            file_name=f"fridgefusion-pantry-{date.today().isoformat()}.json",
            mime="application/json",
            key="pantry_export_btn",
        )

        upload = st.file_uploader("Import a pantry JSON file", type=["json"], key="pantry_import_file")
        mode_label = st.radio(
            "When importing",
            ["Add to what is here", "Replace everything"],
            horizontal=True,
            key="pantry_import_mode",
        )
        if upload is not None and st.button("Import this file", key="pantry_import_btn"):
            report = store.import_json(
                upload.getvalue(),
                mode="replace" if mode_label == "Replace everything" else "merge",
            )
            st.session_state.pantry_import_report = report
            st.rerun()

        report = st.session_state.get("pantry_import_report")
        if report:
            if report.get("error"):
                st.error(report["error"])
            else:
                st.success(
                    f"Imported {report['imported']} item"
                    f"{'s' if report['imported'] != 1 else ''}"
                    + (f", skipped {report['skipped']}" if report.get("skipped") else "")
                    + (", replacing what was there" if report.get("mode") == "replace" else ", added to what was there")
                    + "."
                )
                for problem in report.get("problems") or []:
                    st.caption(problem)


def page_pantry():
    st.markdown("<h2>🧺 Pantry</h2>", unsafe_allow_html=True)

    flash = st.session_state.pop("pantry_flash", None)
    if flash:
        st.success(flash)

    try:
        store = get_pantry_store()
        items = store.items()
    except Exception as exc:
        logger.error("Pantry could not be opened: %s", exc)
        st.error("The pantry file could not be opened, so nothing can be listed right now.")
        return

    st.caption(
        "This is a file on the server that runs the app, not an account you sign in to. It keeps "
        "everything you add here across pages and a browser refresh, and it is wiped when the app "
        "is redeployed or restarted. Export it below if you want to keep it."
    )

    flagged = [row for row in (pantry.describe(item) for item in items) if row["flag"]]
    if flagged:
        names = ", ".join(f"{row['name']} ({row['label']})" for row in flagged[:5])
        more = f" and {len(flagged) - 5} more" if len(flagged) > 5 else ""
        st.warning(f"⏰ Within 2 days of their date: {names}{more}.")

    tab_photo, tab_manual = st.tabs(["📷 From a pack photo", "✍️ By hand"])
    with tab_photo:
        _pack_reader(store)
    with tab_manual:
        _manual_add(store)

    st.markdown("---")
    st.markdown(f"#### In the pantry ({len(items)})")
    if items:
        _pantry_item_rows(store, items)
        st.caption(
            "Days left are counted from today. A date passing is not proof the food is bad, "
            "so check anything the app flags."
        )
    else:
        st.info("Nothing in the pantry yet. Add the first item above.")

    _shelf_life_editor(store)
    _pantry_transfer(store)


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
        "🧺 Pantry": "Pantry",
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
    elif st.session_state.page == "Pantry":
        page_pantry()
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
