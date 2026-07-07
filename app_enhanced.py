#!/usr/bin/env python3
"""
Smart AI Kitchen & Sustainability Assistant - Enhanced Edition
With Camera Input & Modern UI

Features:
- 📸 Camera capture + File upload + Manual input
- 🎨 Modern, card-based design
- 🎯 3-step process with clear sections
- ♻️ Sustainability impact tracking
- 🧠 Advanced fallback systems
- 📊 Detailed recipe cards with metadata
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

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

# ============================================================================
# PAGE CONFIGURATION
# ============================================================================

st.set_page_config(
    page_title="Smart AI Kitchen Assistant",
    page_icon="🍳",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ============================================================================
# CUSTOM CSS - MODERN DESIGN
# ============================================================================

st.markdown("""
    <style>
    /* Main background */
    .main {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    }
    
    /* Headers */
    h1 {
        color: #2d3436;
        font-size: 2.8em;
        margin-bottom: 0.1em;
        text-shadow: 2px 2px 4px rgba(0,0,0,0.1);
    }
    
    h2 {
        color: #667eea;
        border-bottom: 3px solid #667eea;
        padding-bottom: 0.5em;
        margin-top: 1.5em;
    }
    
    h3 {
        color: #2d3436;
    }
    
    /* Step headers */
    .step-header {
        background: linear-gradient(90deg, #667eea 0%, #764ba2 100%);
        color: white;
        padding: 1em;
        border-radius: 10px;
        margin: 1.5em 0 1em 0;
        font-size: 1.3em;
        font-weight: bold;
    }
    
    /* Recipe card design */
    .recipe-card {
        background: linear-gradient(135deg, #f5f7fa 0%, #ffffff 100%);
        border: 2px solid #667eea;
        border-radius: 15px;
        padding: 1.8em;
        margin: 1.2em 0;
        box-shadow: 0 8px 16px rgba(102, 126, 234, 0.15);
        transition: transform 0.3s ease, box-shadow 0.3s ease;
    }
    
    .recipe-card:hover {
        transform: translateY(-4px);
        box-shadow: 0 12px 24px rgba(102, 126, 234, 0.25);
    }
    
    /* Recipe card header */
    .recipe-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 1em;
        border-bottom: 2px solid #667eea;
        padding-bottom: 0.8em;
    }
    
    .recipe-title {
        font-size: 1.5em;
        font-weight: bold;
        color: #2d3436;
    }
    
    /* Tags */
    .tag {
        display: inline-block;
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        color: white;
        padding: 0.5em 1em;
        border-radius: 25px;
        margin: 0.3em;
        font-size: 0.85em;
        font-weight: 500;
    }
    
    .tag-green {
        background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%);
    }
    
    .tag-orange {
        background: linear-gradient(135deg, #f79d00 0%, #ff9751 100%);
    }
    
    .tag-blue {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    }
    
    .ingredient-tag {
        display: inline-block;
        background: #667eea;
        color: white;
        padding: 0.5em 1em;
        border-radius: 20px;
        margin: 0.4em;
        font-size: 0.9em;
        font-weight: 500;
    }
    
    /* Info boxes */
    .success-box {
        background: linear-gradient(135deg, #d4edda 0%, #c3e6cb 100%);
        border: 2px solid #28a745;
        color: #155724;
        padding: 1.2em;
        border-radius: 10px;
        margin: 0.8em 0;
    }
    
    .warning-box {
        background: linear-gradient(135deg, #fff3cd 0%, #ffeaba 100%);
        border: 2px solid #ffc107;
        color: #856404;
        padding: 1.2em;
        border-radius: 10px;
        margin: 0.8em 0;
    }
    
    .error-box {
        background: linear-gradient(135deg, #f8d7da 0%, #f5c6cb 100%);
        border: 2px solid #dc3545;
        color: #721c24;
        padding: 1.2em;
        border-radius: 10px;
        margin: 0.8em 0;
    }
    
    .info-box {
        background: linear-gradient(135deg, #d1ecf1 0%, #bee5eb 100%);
        border: 2px solid #17a2b8;
        color: #0c5460;
        padding: 1.2em;
        border-radius: 10px;
        margin: 0.8em 0;
    }
    
    /* Metric cards */
    .metric-card {
        background: linear-gradient(135deg, #f5f7fa 0%, #ffffff 100%);
        border: 2px solid #667eea;
        border-radius: 12px;
        padding: 1.5em;
        text-align: center;
        box-shadow: 0 4px 8px rgba(102, 126, 234, 0.1);
    }
    
    .metric-value {
        font-size: 2.2em;
        font-weight: bold;
        color: #667eea;
        margin: 0.5em 0;
    }
    
    .metric-label {
        color: #666;
        font-size: 0.95em;
    }
    
    /* Buttons */
    .stButton > button {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        color: white;
        border: none;
        border-radius: 25px;
        padding: 0.7em 2em;
        font-weight: bold;
        font-size: 1.05em;
        transition: all 0.3s ease;
        box-shadow: 0 4px 12px rgba(102, 126, 234, 0.3);
    }
    
    .stButton > button:hover {
        transform: translateY(-2px);
        box-shadow: 0 6px 16px rgba(102, 126, 234, 0.4);
    }
    
    /* Input fields */
    .stTextArea > div > div > textarea {
        border-radius: 10px;
        border: 2px solid #ddd;
        font-size: 1em;
    }
    
    .stTextArea > div > div > textarea:focus {
        border-color: #667eea;
    }
    
    /* Divider */
    hr {
        border: 1px solid #ddd;
        margin: 2em 0;
    }
    
    /* Confidence score */
    .confidence-badge {
        display: inline-block;
        padding: 0.5em 1em;
        border-radius: 20px;
        font-weight: bold;
        font-size: 0.9em;
    }
    
    .confidence-high {
        background: #28a745;
        color: white;
    }
    
    .confidence-medium {
        background: #ffc107;
        color: #333;
    }
    
    .confidence-low {
        background: #dc3545;
        color: white;
    }
    
    /* Container padding */
    .container {
        padding: 1.5em;
        background: white;
        border-radius: 10px;
        margin: 1em 0;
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
        "api_status": "checking",
        "last_image_source": None,
    }
    
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

init_session()

# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def image_to_base64(image):
    """Convert PIL image to base64 safely"""
    try:
        buffered = io.BytesIO()
        if image.mode == 'RGBA':
            rgb_image = Image.new('RGB', image.size, (255, 255, 255))
            rgb_image.paste(image, mask=image.split()[3])
            rgb_image.save(buffered, format="JPEG")
        else:
            image.save(buffered, format="JPEG")
        return base64.b64encode(buffered.getvalue()).decode('utf-8')
    except Exception as e:
        logger.error(f"Error converting image: {str(e)}")
        return None

def display_ingredients_as_tags(ingredients):
    """Display ingredients as styled tags"""
    if not ingredients:
        return
    
    tag_html = ''.join([f'<span class="ingredient-tag">{ing}</span>' for ing in ingredients])
    st.markdown(f"<div>{tag_html}</div>", unsafe_allow_html=True)

def get_confidence_badge_html(confidence):
    """Generate HTML for confidence badge"""
    percentage = int(confidence * 100)
    if confidence > 0.8:
        color_class = "confidence-high"
        emoji = "🟢"
    elif confidence > 0.6:
        color_class = "confidence-medium"
        emoji = "🟡"
    else:
        color_class = "confidence-low"
        emoji = "🔴"
    
    return f'<span class="confidence-badge {color_class}">{emoji} {percentage}% Confident</span>'

def create_recipe_card(recipe, index):
    """Create a styled HTML recipe card"""
    recipe_content = recipe.get("recipe", {})
    confidence = recipe.get("confidence", 0.7)
    source = recipe.get("source", "groq_api")
    
    # Extract recipe text if available
    if isinstance(recipe_content, str):
        recipe_text = recipe_content[:500] + "..." if len(recipe_content) > 500 else recipe_content
    else:
        recipe_text = str(recipe_content)
    
    confidence_html = get_confidence_badge_html(confidence)
    
    source_badge = "🔗 AI Generated" if source == "groq_api" else "📚 Offline Database"
    
    return f"""
    <div class="recipe-card">
        <div class="recipe-header">
            <div class="recipe-title">🍲 Recipe {index}</div>
            <div>{confidence_html}</div>
        </div>
        <p>{source_badge}</p>
        <div style="background: #f8f9fa; padding: 1em; border-radius: 8px; margin: 1em 0;">
            <p style="white-space: pre-wrap; font-family: monospace; font-size: 0.95em;">{recipe_text}</p>
        </div>
    </div>
    """

# ============================================================================
# PAGE: HOME
# ============================================================================

def page_home():
    """Home page with introduction and impact metrics"""
    
    # Main hero section
    col1, col2 = st.columns([1.5, 1])
    
    with col1:
        st.markdown("<h1>🍳 Smart AI Kitchen Assistant</h1>", unsafe_allow_html=True)
        st.markdown("#### 🌍 Reduce Food Waste • 💪 Eat Healthy • 💰 Save Money")
        
        st.markdown("""
        Transform your fridge into your personal chef with AI-powered recipe suggestions.
        
        **Every recipe you generate saves food from being wasted.**
        """)
        
        st.markdown("---")
        
        st.markdown("### ✨ Features")
        
        feature_cols = st.columns(3)
        features = [
            ("📸", "Capture or Upload", "Photos or manual entry"),
            ("🤖", "AI Detection", "25+ languages supported"),
            ("♻️", "Waste Tracking", "Measure your impact")
        ]
        
        for i, (emoji, title, desc) in enumerate(features):
            with feature_cols[i]:
                st.markdown(f"""
                **{emoji} {title}**
                
                {desc}
                """)
    
    with col2:
        st.markdown("### 📊 Your Impact")
        
        # Display stats in cards
        stat1, stat2 = st.columns(2)
        
        with stat1:
            st.markdown(f"""
            <div class="metric-card">
            <div class="metric-label">🍽️ Recipes Made</div>
            <div class="metric-value">{st.session_state.total_recipes}</div>
            </div>
            """, unsafe_allow_html=True)
        
        with stat2:
            st.markdown(f"""
            <div class="metric-card">
            <div class="metric-label">♻️ Waste Saved</div>
            <div class="metric-value">{st.session_state.waste_reduction_score}%</div>
            </div>
            """, unsafe_allow_html=True)
    
    st.markdown("---")
    
    # Call to action
    st.markdown("<div class='step-header'>🚀 Ready to Cook Smart?</div>", unsafe_allow_html=True)
    
    col1, col2, col3 = st.columns(3)
    
    with col2:
        if st.button("✨ Get Started", key="start_btn", use_container_width=True):
            st.session_state.page = "Analyze Fridge"
            st.rerun()

# ============================================================================
# PAGE: ANALYZE FRIDGE
# ============================================================================

def page_analyze_fridge():
    """Enhanced fridge analysis with camera, upload, and manual input"""
    
    st.markdown("<h1>📸 Add Your Ingredients</h1>", unsafe_allow_html=True)
    st.markdown("Choose how you want to add ingredients to get started...")
    
    # Create tabs for different input methods
    tab1, tab2, tab3 = st.tabs(["📷 Capture Photo", "📤 Upload Image", "📝 Manual Entry"])
    
    # ========================================================================
    # TAB 1: CAMERA CAPTURE
    # ========================================================================
    with tab1:
        st.markdown("<div class='step-header'>Step 1️⃣: Capture Your Fridge</div>", unsafe_allow_html=True)
        
        st.markdown("""
        📸 **Point your camera at your fridge** to capture the contents.
        
        💡 **Tips for best results:**
        - Use good lighting
        - Show multiple shelves
        - Keep items visible
        """)
        
        camera_image = st.camera_input("📷 Capture fridge image")
        
        if camera_image:
            st.image(camera_image, caption="📸 Captured Image", use_container_width=True)
            
            if st.button("🤖 Detect Ingredients", key="detect_camera", use_container_width=True):
                with st.spinner("🔍 Analyzing your fridge with AI..."):
                    client = get_groq_client()
                    image = Image.open(camera_image)
                    base64_img = image_to_base64(image)
                    
                    if not base64_img:
                        st.error("❌ Failed to process image. Please try again.")
                    else:
                        detection = detect_ingredients_from_image(client, base64_img)
                        
                        st.session_state.detected_ingredients = detection.get("items", [])
                        st.session_state.detection_confidence = detection.get("confidence", 0.0)
                        st.session_state.last_image_source = "camera"
                        
                        if detection.get("valid"):
                            st.success(detection.get("message"))
                        else:
                            st.warning(detection.get("message"))
                        
                        if st.session_state.detected_ingredients:
                            st.session_state.page = "Edit Ingredients"
                            st.rerun()
    
    # ========================================================================
    # TAB 2: FILE UPLOAD
    # ========================================================================
    with tab2:
        st.markdown("<div class='step-header'>Step 1️⃣: Upload Your Fridge Image</div>", unsafe_allow_html=True)
        
        st.markdown("""
        📤 **Upload a photo from your device**
        
        💡 **Supported formats:** JPG, JPEG, PNG
        """)
        
        uploaded_file = st.file_uploader(
            "Choose a fridge image...",
            type=["jpg", "jpeg", "png"],
            help="Clear, well-lit images work best"
        )
        
        if uploaded_file:
            image = Image.open(uploaded_file)
            st.image(image, caption="📸 Uploaded Image", use_container_width=True)
            
            if st.button("🤖 Detect Ingredients", key="detect_upload", use_container_width=True):
                with st.spinner("🔍 Analyzing your fridge with AI..."):
                    client = get_groq_client()
                    base64_img = image_to_base64(image)
                    
                    if not base64_img:
                        st.error("❌ Failed to process image. Please try again.")
                    else:
                        detection = detect_ingredients_from_image(client, base64_img)
                        
                        st.session_state.detected_ingredients = detection.get("items", [])
                        st.session_state.detection_confidence = detection.get("confidence", 0.0)
                        st.session_state.last_image_source = "upload"
                        
                        if detection.get("valid"):
                            st.success(detection.get("message"))
                        else:
                            st.warning(detection.get("message"))
                        
                        if st.session_state.detected_ingredients:
                            st.session_state.page = "Edit Ingredients"
                            st.rerun()
    
    # ========================================================================
    # TAB 3: MANUAL INPUT
    # ========================================================================
    with tab3:
        st.markdown("<div class='step-header'>Step 1️⃣: Enter Your Ingredients</div>", unsafe_allow_html=True)
        
        st.markdown("""
        📝 **Type ingredients you have at home**
        
        💡 **One ingredient per line.** Example:
        - Tomato
        - Onion
        - Garlic
        """)
        
        manual_input = st.text_area(
            "Enter ingredients (one per line):",
            height=150,
            placeholder="Tomato\nOnion\nGarlic\nChicken\n...",
            label_visibility="collapsed"
        )
        
        if manual_input.strip():
            ingredients_list = [item.strip() for item in manual_input.split('\n') if item.strip()]
            
            if st.button("✅ Add Ingredients", key="manual_add", use_container_width=True):
                st.session_state.detected_ingredients = ingredients_list
                st.session_state.detection_confidence = 1.0
                st.session_state.last_image_source = "manual"
                st.session_state.page = "Edit Ingredients"
                st.rerun()

# ============================================================================
# PAGE: EDIT INGREDIENTS
# ============================================================================

def page_edit_ingredients():
    """Review and edit detected ingredients"""
    
    st.markdown("<h1>✏️ Review & Edit Ingredients</h1>", unsafe_allow_html=True)
    
    # Step indicator
    st.markdown("<div class='step-header'>Step 2️⃣: Review Your Ingredients</div>", unsafe_allow_html=True)
    
    # Show detected ingredients if any
    if st.session_state.detected_ingredients:
        col1, col2 = st.columns([2, 1])
        
        with col1:
            st.markdown("### 📦 Detected Ingredients")
            display_ingredients_as_tags(st.session_state.detected_ingredients)
        
        with col2:
            confidence = st.session_state.detection_confidence
            st.markdown("### Confidence")
            st.markdown(get_confidence_badge_html(confidence), unsafe_allow_html=True)
    
    st.markdown("---")
    
    # Edit section
    st.markdown("### ✏️ Edit Ingredients")
    st.markdown("Add, remove, or modify ingredients below:")
    
    manual_input = st.text_area(
        "Ingredients (one per line):",
        value="\n".join(st.session_state.edited_ingredients or st.session_state.detected_ingredients or []),
        height=120,
        placeholder="Tomato\nOnion\nGarlic\n..."
    )
    
    # Process ingredients
    edited_list = [item.strip() for item in manual_input.split('\n') if item.strip()]
    st.session_state.edited_ingredients = edited_list
    
    # Validate ingredients
    if edited_list:
        is_valid, message, cleaned = validate_ingredients_list(edited_list)
        
        if is_valid:
            st.markdown(f'<div class="success-box">{message}</div>', unsafe_allow_html=True)
            st.session_state.edited_ingredients = cleaned
        else:
            st.markdown(f'<div class="error-box">{message}</div>', unsafe_allow_html=True)
            return
        
        # Check for junk food
        is_junk, junk_msg = handle_junk_food_only(cleaned)
        if is_junk:
            st.markdown(f'<div class="warning-box">{junk_msg}</div>', unsafe_allow_html=True)
        
        st.markdown("---")
        
        # Freshness status
        st.markdown("### 🕐 Freshness Status")
        
        fresh_cols = st.columns(min(3, len(cleaned)))
        for i, ingredient in enumerate(cleaned[:3]):
            with fresh_cols[i % len(fresh_cols)]:
                freshness = estimate_freshness(ingredient)
                st.markdown(f"**{ingredient}**\n\n{freshness}")
        
        st.markdown("---")
        
        # Health score
        health = get_health_score(cleaned)
        st.markdown("### 💪 Health Score")
        
        st.progress(health / 10)
        
        if health > 7:
            st.markdown(f'<div class="success-box">🟢 Great! Your ingredients are healthy!</div>', unsafe_allow_html=True)
        elif health > 4:
            st.markdown(f'<div class="info-box">🔵 Balanced mix of ingredients</div>', unsafe_allow_html=True)
        else:
            st.markdown(f'<div class="warning-box">⚠️ Consider adding more vegetables or protein!</div>', unsafe_allow_html=True)
        
        st.markdown("---")
        
        # Preferences section
        st.markdown("<div class='step-header'>Step 3️⃣: Choose Your Preferences</div>", unsafe_allow_html=True)
        
        pref_cols = st.columns(3)
        
        with pref_cols[0]:
            st.markdown("**🥗 Health Mode**")
            health_mode = st.selectbox(
                "Select your goal:",
                ["None", "Weight Loss", "Gym Diet", "Diabetic Friendly"],
                key="health_mode_select",
                label_visibility="collapsed"
            )
            st.session_state.health_mode = health_mode
        
        with pref_cols[1]:
            st.markdown("**💰 Budget**")
            budget = st.selectbox(
                "Select your budget:",
                ["No Preference", "Under ₹100", "₹100-₹200", "₹200+"],
                key="budget_select",
                label_visibility="collapsed"
            )
            st.session_state.budget_mode = budget
        
        with pref_cols[2]:
            st.markdown("**🌍 Cuisine**")
            cuisine = st.selectbox(
                "Select cuisine preference:",
                ["Any", "Indian", "Italian", "Asian", "Mexican", "Mediterranean"],
                key="cuisine_select",
                label_visibility="collapsed"
            )
            st.session_state.cuisine_pref = cuisine
        
        st.markdown("---")
        
        # Action buttons
        col1, col2, col3 = st.columns(3)
        
        with col1:
            if st.button("🍳 Generate Smart Recipes", key="gen_recipe", use_container_width=True):
                st.session_state.page = "Generate Recipes"
                st.rerun()
        
        with col2:
            if st.button("🔄 Clear & Retry", use_container_width=True):
                st.session_state.detected_ingredients = []
                st.session_state.edited_ingredients = []
                st.session_state.page = "Analyze Fridge"
                st.rerun()
        
        with col3:
            if st.button("🏠 Go Home", use_container_width=True):
                st.session_state.page = "Home"
                st.rerun()
    else:
        st.markdown('<div class="error-box">❌ Please enter at least one ingredient to continue.</div>', unsafe_allow_html=True)

# ============================================================================
# PAGE: GENERATE RECIPES
# ============================================================================

def page_generate_recipes():
    """Display generated recipes with cards"""
    
    st.markdown("<h1>🍲 Your Smart Recipes</h1>", unsafe_allow_html=True)
    
    ingredients = st.session_state.edited_ingredients or st.session_state.detected_ingredients
    
    if not ingredients:
        st.markdown('<div class="error-box">❌ No ingredients found. Please go back and add ingredients.</div>', unsafe_allow_html=True)
        if st.button("Go back"):
            st.session_state.page = "Edit Ingredients"
            st.rerun()
        return
    
    st.markdown("### 👨‍🍳 Using Ingredients:")
    display_ingredients_as_tags(ingredients)
    
    # Generate recipes with loading animation
    if not st.session_state.generated_recipes:
        with st.spinner("👨‍🍳 Cooking up smart recipes for you..."):
            client = get_groq_client()
            
            health_mode_normalized = st.session_state.health_mode.lower().replace(" ", "_") if st.session_state.health_mode != "None" else None
            
            recipe = generate_recipe_with_fallback(
                client,
                ingredients,
                health_mode=health_mode_normalized,
                cuisine=st.session_state.cuisine_pref,
                budget=st.session_state.budget_mode
            )
            
            if recipe:
                st.session_state.generated_recipes = [recipe]
                st.session_state.total_recipes += 1
        
        # Success message
        if st.session_state.generated_recipes:
            st.markdown(f'''
            <div class="success-box">
            🎉 You created 1 meal recipe! 
            
            ♻️ This recipe helps prevent food waste by using {len(ingredients)} ingredients!
            </div>
            ''', unsafe_allow_html=True)
    
    st.markdown("---")
    
    # Display recipes
    if st.session_state.generated_recipes:
        st.markdown("### 🍽️ Your Recipes")
        
        for i, recipe in enumerate(st.session_state.generated_recipes, 1):
            st.markdown(create_recipe_card(recipe, i), unsafe_allow_html=True)
    
    # Stats update
    st.session_state.waste_reduction_score = calculate_waste_reduction(
        st.session_state.total_recipes,
        ingredients
    )
    
    st.markdown("---")
    
    # Action buttons
    col1, col2, col3 = st.columns(3)
    
    with col1:
        if st.button("🔄 New Recipes", key="new_recipes", use_container_width=True):
            st.session_state.generated_recipes = []
            st.rerun()
    
    with col2:
        if st.button("✏️ Edit Ingredients", key="edit_again", use_container_width=True):
            st.session_state.page = "Edit Ingredients"
            st.rerun()
    
    with col3:
        if st.button("🏠 Home", key="home_final", use_container_width=True):
            st.session_state.page = "Home"
            st.rerun()

# ============================================================================
# SIDEBAR NAVIGATION
# ============================================================================

def render_sidebar():
    """Render sidebar with navigation and stats"""
    
    st.sidebar.markdown("# 🍳 Smart Kitchen")
    st.sidebar.markdown("---")
    
    # Navigation buttons
    st.sidebar.markdown("## Navigation")
    
    pages = {
        "🏠 Home": "Home",
        "📸 Add Ingredients": "Analyze Fridge",
        "✏️ Review Items": "Edit Ingredients",
        "🍲 View Recipes": "Generate Recipes"
    }
    
    for label, page in pages.items():
        if st.sidebar.button(label, use_container_width=True, key=f"nav_{page}"):
            st.session_state.page = page
            st.rerun()
    
    st.sidebar.markdown("---")
    
    # Impact statistics
    st.sidebar.markdown("## 📊 Your Impact")
    
    col1, col2 = st.sidebar.columns(2)
    with col1:
        st.metric("📝 Recipes", st.session_state.total_recipes)
    with col2:
        st.metric("♻️ Saved", f"{st.session_state.waste_reduction_score}%")
    
    st.sidebar.markdown("---")
    
    # About section
    st.sidebar.markdown("""
    ## ℹ️ About
    
    **Smart AI Kitchen Assistant**
    
    Reduce food waste using AI-powered recipe suggestions.
    
    ✨ **Features**
    - 📸 Camera & photo upload
    - 🤖 AI ingredient detection
    - 🥗 Healthy recipes
    - 💰 Budget-aware
    - ♻️ Waste tracking
    
    **Built with:** Streamlit + Groq AI
    """)

# ============================================================================
# MAIN APPLICATION
# ============================================================================

def main():
    """Main application entry point"""
    
    render_sidebar()
    
    # Route to correct page
    page_map = {
        "Home": page_home,
        "Analyze Fridge": page_analyze_fridge,
        "Edit Ingredients": page_edit_ingredients,
        "Generate Recipes": page_generate_recipes
    }
    
    current_page = st.session_state.page
    page_func = page_map.get(current_page, page_home)
    page_func()

if __name__ == "__main__":
    main()
