# 🍳 Smart AI Kitchen & Sustainability Assistant

**Advanced FridgeFusion Upgrade - Hackathon Winner Ready**

---

## 🚀 What's New

### Core Features

✅ **Intelligent Ingredient Detection**
- AI-powered image recognition
- Confidence scores for detection accuracy
- Handles blurry/invalid images gracefully

✅ **Food Waste Reduction System**
- Freshness estimation for each ingredient
- Waste reduction tracking score
- Smart ingredient usage suggestions

✅ **Health-Conscious Recipes**
- Weight Loss mode
- Gym Diet mode (high protein)
- Diabetic-Friendly options

✅ **Budget-Aware Suggestions**
- Recipes under ₹100
- ₹100-200 range
- Premium options

✅ **Robust Fallback System**
- Works offline with local recipe database
- Automatic API failure recovery
- Never crashes due to API issues

✅ **Manual Ingredient Input**
- No image? No problem!
- Easy ingredient editing
- Freshness status for each item

---

## 📁 Project Structure

```
fridgefusion-st-main/
├── app_upgraded.py          # 🔥 NEW: Main upgraded app (recommended)
├── utils.py                 # 🔥 NEW: Utility functions & error handling
├── fallback_recipes.py       # 🔥 NEW: Offline recipe database
├── app.py                   # Original app (still available)
├── openai.py                # Alternative simpler version
├── requirements.txt         # Dependencies
├── .env                     # API key configuration
└── README.md
```

---

## 🎯 Key Improvements

### 1. **Edge Case Handling** ✅

| Scenario | Handling |
|----------|----------|
| **Blurry Image** | User-friendly message + option to retry or enter manually |
| **No Items Detected** | Suggests basic recipes or manual input |
| **Single Item** | Shows 3-4 recipe variations |
| **Too Many Items** | Intelligently filters to top 12 items |
| **Junk Food Only** | Suggests healthier alternatives |
| **API Fails** | Automatically uses offline recipe database |
| **Invalid Response** | Regenerates or falls back to local recipes |

### 2. **Real-World Impact Features**

- **Waste Reduction Score**: Tracks how many meals you generate to prevent food waste
- **Freshness Alerts**: Know which items to use first (Fresh / Use Soon / Expiring)
- **Health Score**: Calculates nutrition based on ingredients
- **Budget Tracking**: Suggest recipes within your spending limit

### 3. **User Experience Enhancements**

```
Before: Basic image upload → AI detection → Recipe
After:  
  1. Upload OR Manual input
  2. Edit detected ingredients (add/remove)
  3. Set preferences (health mode, budget, cuisine)
  4. View confidence scores
  5. See freshness status
  6. Get smart recommendations
```

### 4. **Error Handling & Resilience**

✅ Comprehensive try-except blocks  
✅ Graceful API failures  
✅ Offline mode with fallback recipes  
✅ Proper logging for debugging  
✅ User-friendly error messages  

### 5. **Code Quality**

- Modular architecture (separate utils, fallback, main)
- Detailed logging throughout
- Type hints in docstrings
- Comments explaining logic
- DRY principle (Don't Repeat Yourself)

---

## 🛠️ Technical Details

### Groq API Integration

```python
from utils import get_groq_client, detect_ingredients_from_image, generate_recipe_with_fallback

# It handles everything:
# - Client initialization with fallback
# - Image processing with validation
# - Recipe generation with automatic fallback
# - All error handling built-in
```

### Fallback System

When API fails:
1. Local recipe database activated
2. Uses ingredient hints to pick recipes
3. Returns same format as API
4. User doesn't notice the switch

### Logging

```
INFO: Detecting ingredients from image...
INFO: Detected 5 items with confidence 0.85
WARNING: API recipe generation failed. Using fallback...
ERROR: Failed to initialize Groq client: Invalid API key
```

---

## 🚀 How to Run

### Option 1: New Upgraded Version (Recommended)
```bash
cd c:\Users\siddi\OneDrive\Desktop\fridgefusion-st-main\fridgefusion-st-main
python -m streamlit run app_upgraded.py
```

### Option 2: Original Version
```bash
python -m streamlit run app.py
```

### Option 3: Simpler Version
```bash
python -m streamlit run openai.py
```

---

## 📋 Configuration

### Required: Set API Key

Edit `.env` file:
```
GROQ_API_KEY=your_api_key_here
```

Get your key from: https://console.groq.com/

---

## 🎮 How to Use

1. **Home Page**: Introduction & impact tracking
2. **Upload/Analyze**: Take photo or enter ingredients manually
3. **Edit**: Review detected items, add/remove as needed
4. **Preferences**: Choose health mode, budget, cuisine
5. **Recipes**: View generated recipes with confidence scores

---

## 🏆 Why This Wins Hackathons

### ✅ Real Impact
- Solves actual food waste problem
- Practical health & budget features
- Works offline (impressive!)

### ✅ Robust Code
- No crashes under edge cases
- Graceful error handling
- Comprehensive logging

### ✅ User-Centric
- Beautiful UI
- Clear instructions
- Confidence scores
- Manual override options

### ✅ Professional Quality
- Clean architecture
- Well-commented code
- Proper error messages
- Fallback systems

---

## 🔧 Troubleshooting

### "API Key not found"
→ Set `GROQ_API_KEY` in `.env` file

### "Model decommissioned"
→ Already using latest Groq model: `llama-3.3-70b-versatile`

### "Image upload fails"
→ Try simpler image, ensure JPEG/PNG format

### "No ingredients detected"
→ Use manual ingredient input option

### "App crashes"
→ Check logs, restart app, verify API key

---

## 📊 Metrics Being Tracked

- Total recipes generated
- Waste reduction percentage
- Health score of meals
- Detection confidence
- Ingredient usage patterns
- Budget adherence

---

## 🎨 UI/UX Highlights

✨ **Gradient Background**: Modern purple gradient  
✨ **Color-Coded Tags**: Ingredients shown as badges  
✨ **Progress Indicators**: Confidence scores visible  
✨ **Health Meter**: Visual representation of meal health  
✨ **Impact Dashboard**: See your sustainability impact  
✨ **Clear Navigation**: Easy page switching  

---

## 🚀 Future Enhancements

- Recipe history & saved favorites
- Nutritional information display
- Shopping list generation
- Integration with grocery stores
- Multi-user accounts
- Recipe ratings & reviews
- Meal planning for week

---

## 💡 Tips for Hackathon Presentation

1. **Show the offline feature** - Generate recipe when API is "down"
2. **Highlight impact metrics** - Show waste reduction in action
3. **Demonstrate edge cases** - Blurry image, junk food, manual input
4. **Show clean code structure** - Explain modular design
5. **Mention logging** - Show debugging capability
6. **Talk about failures** - Explain how it prevents crashes
7. **Demo health modes** - Show different recipe types

---

## 🔧 Recipe model and API errors

Groq retired `llama-3.3-70b-versatile` on 16 August 2026. Requests to that model id
now return `404 model_not_found`, which is why recipe generation used to drop to the
offline database with a vague "API unavailable" note.

- The recipe model is configurable: set `GROQ_TEXT_MODEL` to a comma-separated list
  (default `qwen/qwen3.8-27b,openai/gpt-oss-120b`). Each model is tried in order, so a
  retired model id falls through to a working one.
- Requests use `max_completion_tokens`; `max_tokens` is deprecated on Groq.
  `gpt-oss` models are asked for `reasoning_effort="low"` so they spend their budget
  on the recipe instead of on reasoning.
- A rate limit (HTTP 429) is retried once after the wait Groq asks for, then reported.
- Every failure is classified (bad key, retired model, rate limit, daily quota, timeout,
  connection, server error, empty reply) and logged, and the app shows that reason above
  the offline recipe instead of hiding it. The offline database is still the last resort.

Tests: `python3 -m unittest tests.test_recipe_errors -v`

---

## 🧺 Pantry and the date on the pack

The pantry is what makes this a weekly app rather than a one-off scan. Each item
keeps its name, a quantity if the pack gives one, the date it went in, and the
date it goes off.

**Adding an item**

- **From a pack photo.** Photograph the packet with the printed date in view. The
  same Groq vision model that reads your fridge reads the product name and copies
  the date exactly as printed. The app then works out what that date means, shows
  it, and you confirm or correct it before it is saved. If the pack has no readable
  date, the app says so and fills the date in from the default shelf life instead.
- **By hand.** Type the name, and either type the printed date (`12/03/27`,
  `05/2027`, `12 JAN 2027`, `2027-03-12`) or tick the box to use the default.

**Dates it understands**

`dd/mm/yyyy`, `dd-mm-yy`, `dd.mm.yyyy`, `mm/yyyy` (read as the last day of that
month), `yyyy-mm-dd`, `12 JAN 2027`, `JAN 2027`, `12/26`, and the same with
`BEST BEFORE`, `BEST BEFORE END`, `USE BY`, `EXP` or `MFG` in front. Indian packs
print day first, so an ambiguous `12/03/27` is read as 12 March 2027 and the app
says so, because a month-first pack would mean 3 December. A packing date is not
used as an expiry date: the shelf life is counted from it instead. Dates that are
not real (`31/02/2027`) or far outside the plausible range are refused rather than
guessed.

**Default shelf life, when a pack has no date**

Milk 3 days, paneer 4, curd 5, bread 4, eggs 21, onions 14, tomatoes 5, leafy
greens 3, and 5 days for anything else. Every number is editable on the Pantry
page, and the saved numbers are used for items added afterwards.

**The countdown**

Each item shows the days left. Anything within 2 days is flagged, and the wording
stays on the date: "goes off tomorrow, check it", "date passed 2 days ago, check
it". The app never claims food has spoiled, because a date cannot tell it that.

**Use these tonight**

The home page lists the items closest to their date, with a button that starts a
recipe from them, the ones about to go off first.

**Where the pantry is kept**

A local SQLite file, `data/pantry.db`, in the app's own folder. It survives moving
between pages and a browser refresh. Streamlit Community Cloud wipes the folder
when the app is redeployed or its container restarts, so the app says this on the
page and the pantry can be downloaded as JSON and imported back. It is a file, not
an account.

Tests: `python3 -m unittest tests.test_pantry -v` (storage, export/import, every
date format and failure path, the shelf-life defaults, the countdown wording, and
the pack reader with a stubbed model).

---

## 📝 License

Open source - MIT License

---

**Built with ❤️ for Hackathons**  
*Transform ingredients into impact!*
