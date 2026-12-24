"""A small offline nutrition table, so recipes can show an estimate with no network.

Every value is per 100 g of the ingredient as it is normally cooked or eaten
(see the note on each entry). Numbers are rounded averages from public Indian
food composition tables (ICMR/NIN) and USDA, kept close to what a home cook
would actually use. They are estimates, not lab measurements.

Nothing here imports Streamlit or touches the network.
"""

# (kcal, protein g, carbs g, fat g, fibre g) per 100 g
NUTRITION_PER_100G = {
    # ---- grains, flours, breakfast ----
    "rice": (345, 6.8, 78.2, 0.6, 0.6),            # raw, milled
    "cooked rice": (130, 2.7, 28.2, 0.3, 0.4),
    "brown rice": (362, 7.9, 76.2, 2.7, 3.5),
    "wheat flour": (341, 12.1, 69.4, 1.7, 11.0),   # atta
    "maida": (348, 8.9, 76.2, 0.9, 2.7),
    "chapati": (297, 9.6, 46.4, 7.5, 6.0),         # cooked, no ghee
    "bread": (265, 9.0, 49.0, 3.2, 2.7),
    "oats": (389, 16.9, 66.3, 6.9, 10.6),
    "poha": (346, 6.6, 77.3, 1.2, 1.0),            # flattened rice, raw
    "rava": (360, 12.4, 72.8, 1.3, 3.9),           # sooji
    "pasta": (371, 13.0, 74.7, 1.5, 3.2),
    "noodles": (384, 10.0, 75.0, 4.0, 2.0),
    "vermicelli": (350, 9.0, 75.0, 0.5, 1.5),
    "besan": (387, 22.0, 58.0, 6.7, 10.8),         # gram flour
    "ragi flour": (328, 7.3, 72.0, 1.3, 3.6),
    "jowar flour": (349, 10.4, 72.6, 1.9, 9.7),
    "bajra flour": (361, 11.6, 67.0, 5.0, 11.3),
    "corn flour": (381, 0.3, 91.0, 0.1, 0.9),
    "sabudana": (348, 0.2, 87.0, 0.1, 0.4),        # tapioca pearls
    "idli": (145, 5.0, 26.0, 1.0, 1.0),            # cooked
    "dosa": (168, 4.0, 28.0, 4.5, 1.6),            # cooked, plain
    "biscuits": (450, 7.0, 70.0, 15.0, 3.0),       # packaged, generic
    "chips": (536, 7.0, 53.0, 34.0, 4.0),
    "samosa": (262, 4.5, 30.0, 14.0, 2.0),

    # ---- dals, beans, pulses (raw weights) ----
    "dal": (343, 22.3, 57.6, 1.7, 11.5),           # toor/arhar
    "moong dal": (334, 24.0, 59.0, 1.2, 8.0),
    "masoor dal": (352, 24.6, 60.0, 1.1, 10.8),
    "chana dal": (360, 20.8, 59.6, 5.3, 12.0),
    "rajma": (333, 24.0, 60.0, 0.8, 15.0),
    "chickpeas": (364, 19.0, 61.0, 6.0, 17.0),     # chole
    "soy chunks": (336, 52.0, 33.0, 0.5, 13.0),

    # ---- dairy and eggs ----
    "milk": (62, 3.2, 4.8, 3.5, 0.0),              # full fat
    "curd": (60, 3.1, 4.7, 3.3, 0.0),              # yogurt/dahi
    "paneer": (265, 18.3, 3.4, 20.8, 0.0),
    "cheese": (402, 25.0, 1.3, 33.0, 0.0),         # cheddar
    "mozzarella": (280, 22.0, 2.2, 17.0, 0.0),
    "butter": (717, 0.9, 0.1, 81.0, 0.0),
    "ghee": (900, 0.0, 0.0, 100.0, 0.0),
    "cream": (345, 2.1, 2.8, 37.0, 0.0),
    "milk powder": (496, 26.0, 38.0, 27.0, 0.0),
    "condensed milk": (321, 7.9, 54.4, 8.7, 0.0),
    "egg": (143, 12.6, 0.7, 9.5, 0.0),             # whole egg
    "tofu": (76, 8.0, 1.9, 4.8, 0.3),

    # ---- meat and fish (raw, edible portion) ----
    "chicken": (165, 31.0, 0.0, 3.6, 0.0),         # skinless breast
    "chicken curry cut": (215, 18.6, 0.0, 15.5, 0.0),
    "mutton": (258, 18.5, 0.0, 20.0, 0.0),
    "fish": (97, 16.6, 0.0, 3.4, 0.0),             # rohu
    "prawns": (99, 20.3, 0.2, 1.4, 0.0),

    # ---- vegetables ----
    "potato": (77, 2.0, 17.0, 0.1, 2.2),
    "onion": (40, 1.1, 9.3, 0.1, 1.7),
    "tomato": (18, 0.9, 3.9, 0.2, 1.2),
    "garlic": (149, 6.4, 33.0, 0.5, 2.1),
    "ginger": (80, 1.8, 17.8, 0.8, 2.0),
    "green chilli": (40, 2.0, 9.0, 0.2, 1.5),
    "coriander leaves": (23, 2.1, 3.7, 0.5, 2.8),
    "mint": (44, 3.3, 8.4, 0.7, 6.8),
    "spinach": (23, 2.9, 3.6, 0.4, 2.2),
    "cabbage": (25, 1.3, 5.8, 0.1, 2.5),
    "cauliflower": (25, 1.9, 5.0, 0.3, 2.0),
    "carrot": (41, 0.9, 9.6, 0.2, 2.8),
    "peas": (81, 5.4, 14.5, 0.4, 5.1),
    "beans": (31, 1.8, 7.0, 0.2, 3.4),             # green beans
    "brinjal": (25, 1.0, 5.9, 0.2, 3.0),
    "okra": (33, 1.9, 7.5, 0.2, 3.2),
    "capsicum": (31, 1.0, 6.0, 0.3, 2.1),          # bell pepper
    "cucumber": (15, 0.7, 3.6, 0.1, 0.5),
    "pumpkin": (26, 1.0, 6.5, 0.1, 0.5),
    "mushroom": (22, 3.1, 3.3, 0.3, 1.0),
    "corn": (86, 3.3, 19.0, 1.4, 2.7),
    "lettuce": (15, 1.4, 2.9, 0.2, 1.3),

    # ---- fruit ----
    "banana": (89, 1.1, 22.8, 0.3, 2.6),
    "apple": (52, 0.3, 13.8, 0.2, 2.4),
    "mango": (60, 0.8, 15.0, 0.4, 1.6),
    "orange": (47, 0.9, 11.8, 0.1, 2.4),
    "lemon": (29, 1.1, 9.3, 0.3, 2.8),
    "grapes": (69, 0.7, 18.1, 0.2, 0.9),
    "papaya": (43, 0.5, 10.8, 0.3, 1.7),
    "coconut": (354, 3.3, 15.2, 33.5, 9.0),

    # ---- fats, nuts, sweeteners, condiments ----
    "oil": (884, 0.0, 0.0, 100.0, 0.0),
    "olive oil": (884, 0.0, 0.0, 100.0, 0.0),
    "mustard oil": (884, 0.0, 0.0, 100.0, 0.0),
    "peanuts": (567, 25.8, 16.1, 49.2, 8.5),
    "peanut butter": (588, 25.0, 20.0, 50.0, 6.0),
    "cashew": (553, 18.2, 30.2, 43.8, 3.3),
    "almond": (579, 21.2, 21.6, 49.9, 12.5),
    "coconut milk": (230, 2.3, 5.5, 23.8, 2.2),
    "sugar": (387, 0.0, 100.0, 0.0, 0.0),
    "jaggery": (383, 0.4, 98.0, 0.1, 0.0),
    "honey": (304, 0.3, 82.4, 0.0, 0.2),
    "salt": (0, 0.0, 0.0, 0.0, 0.0),
    "water": (0, 0.0, 0.0, 0.0, 0.0),
    "soy sauce": (53, 8.1, 4.9, 0.6, 0.8),
    "ketchup": (101, 1.2, 27.0, 0.1, 0.3),
    "mayonnaise": (680, 1.0, 0.6, 75.0, 0.0),
    "mustard": (66, 4.0, 5.0, 3.3, 4.0),
    "jam": (278, 0.4, 69.0, 0.1, 1.1),
    "pickle": (90, 1.5, 8.0, 6.0, 2.0),            # achaar, oily
    "tamarind": (239, 2.8, 62.5, 0.6, 5.1),
    "vinegar": (21, 0.0, 0.9, 0.0, 0.0),
    "dark chocolate": (546, 4.9, 61.0, 31.0, 7.0),
    "ice cream": (207, 3.5, 24.0, 11.0, 0.7),
    "soft drink": (42, 0.0, 10.6, 0.0, 0.0),
    "tea": (60, 1.0, 9.0, 2.0, 0.0),               # milk tea, sweetened
    "coffee": (2, 0.1, 0.0, 0.0, 0.0),             # black, no sugar

    # ---- spices (small quantities, but real calories in bulk) ----
    "turmeric": (312, 9.7, 67.1, 3.3, 22.7),
    "chilli powder": (282, 13.5, 49.7, 14.3, 34.8),
    "cumin": (375, 17.8, 44.2, 22.3, 10.5),
    "coriander powder": (298, 12.4, 55.0, 17.8, 41.9),
    "garam masala": (379, 14.8, 45.0, 15.0, 25.0),
    "mustard seeds": (508, 26.1, 28.1, 36.3, 12.2),
    "curry leaves": (108, 6.1, 18.7, 1.0, 6.8),
    "asafoetida": (297, 4.0, 67.0, 0.4, 4.1),
    "spices": (300, 12.0, 50.0, 12.0, 25.0),       # generic masala mix
    "herbs": (40, 3.0, 6.0, 0.8, 3.5),             # generic fresh herbs
}

# How much of an ingredient one portion means, in grams, when a recipe gives
# no quantity. Chosen to match ordinary Indian home cooking.
DEFAULT_PORTION_G = {
    "rice": 75, "cooked rice": 150, "brown rice": 75, "wheat flour": 60,
    "maida": 60, "chapati": 80, "bread": 60, "oats": 40, "poha": 50,
    "rava": 50, "pasta": 80, "noodles": 70, "vermicelli": 50, "besan": 50,
    "ragi flour": 60, "jowar flour": 60, "bajra flour": 60, "corn flour": 15,
    "sabudana": 50, "idli": 120, "dosa": 120, "biscuits": 30, "chips": 30,
    "samosa": 60,
    "dal": 60, "moong dal": 60, "masoor dal": 60, "chana dal": 60,
    "rajma": 60, "chickpeas": 60, "soy chunks": 30,
    "milk": 200, "curd": 150, "paneer": 100, "cheese": 30, "mozzarella": 50,
    "butter": 10, "ghee": 10, "cream": 30, "milk powder": 15,
    "condensed milk": 30, "egg": 50, "tofu": 100,
    "chicken": 150, "chicken curry cut": 150, "mutton": 150, "fish": 150,
    "prawns": 100,
    "potato": 150, "onion": 100, "tomato": 100, "garlic": 10, "ginger": 8,
    "green chilli": 5, "coriander leaves": 10, "mint": 8, "spinach": 100,
    "cabbage": 100, "cauliflower": 100, "carrot": 80, "peas": 60,
    "beans": 80, "brinjal": 100, "okra": 100, "capsicum": 80, "cucumber": 100,
    "pumpkin": 100, "mushroom": 80, "corn": 80, "lettuce": 50,
    "banana": 118, "apple": 150, "mango": 150, "orange": 140, "lemon": 15,
    "grapes": 100, "papaya": 150, "coconut": 30,
    "oil": 10, "olive oil": 10, "mustard oil": 10, "peanuts": 25,
    "peanut butter": 20, "cashew": 20, "almond": 20, "coconut milk": 60,
    "sugar": 8, "jaggery": 10, "honey": 15, "salt": 3, "water": 200,
    "soy sauce": 10, "ketchup": 15, "mayonnaise": 15, "mustard": 8,
    "jam": 20, "pickle": 15, "tamarind": 10, "vinegar": 10,
    "dark chocolate": 20, "ice cream": 60, "soft drink": 330, "tea": 150,
    "coffee": 150,
    "turmeric": 2, "chilli powder": 3, "cumin": 3, "coriander powder": 3,
    "garam masala": 3, "mustard seeds": 3, "curry leaves": 3,
    "asafoetida": 1, "spices": 4, "herbs": 8,
}
DEFAULT_PORTION_G_FALLBACK = 100

# Words people and models use for the same ingredient.
ALIASES = {
    "rice": ["basmati", "basmati rice", "chawal", "white rice", "steamed rice", "leftover rice"],
    "cooked rice": ["boiled rice", "cooked basmati"],
    "brown rice": ["brown basmati"],
    "wheat flour": ["atta", "whole wheat flour", "gehun", "chakki atta", "wheat"],
    "maida": ["all purpose flour", "refined flour"],
    "chapati": ["roti", "phulka", "whole wheat roti", "tortilla"],
    "bread": ["toast", "pav", "bun", "sandwich bread", "bread slices", "baguette"],
    "oats": ["oatmeal", "rolled oats", "porridge oats"],
    "poha": ["flattened rice", "aval", "chivda rice"],
    "rava": ["sooji", "suji", "semolina"],
    "pasta": ["penne", "spaghetti", "macaroni", "fusilli"],
    "noodles": ["instant noodles", "maggi", "hakka noodles", "ramen"],
    "besan": ["gram flour", "chickpea flour"],
    "ragi flour": ["ragi", "finger millet flour"],
    "jowar flour": ["jowar", "sorghum flour"],
    "bajra flour": ["bajra", "pearl millet flour"],
    "corn flour": ["cornstarch", "corn starch"],
    "sabudana": ["tapioca", "sago"],
    "idli": ["idly", "idlis"],
    "dosa": ["dosai", "masala dosa"],
    "biscuits": ["biscuit", "cookies", "cookie", "parle-g"],
    "chips": ["potato chips", "crisps", "namkeen"],
    "samosa": ["samosas"],
    "dal": ["lentils", "lentil", "toor dal", "arhar dal", "tur dal", "daal", "dhal"],
    "moong dal": ["mung dal", "green gram", "moong"],
    "masoor dal": ["masoor", "red lentils", "pink lentils"],
    "chana dal": ["bengal gram", "split chickpeas"],
    "rajma": ["kidney beans", "red kidney beans"],
    "chickpeas": ["chole", "chana", "garbanzo beans", "kabuli chana"],
    "soy chunks": ["soya chunks", "soya nuggets", "textured soy"],
    "milk": ["doodh", "whole milk", "toned milk", "full cream milk"],
    "curd": ["yogurt", "yoghurt", "dahi", "greek yogurt", "plain curd"],
    "paneer": ["cottage cheese", "paneer cubes"],
    "cheese": ["cheddar", "cheese slice", "processed cheese"],
    "mozzarella": ["mozzarella cheese"],
    "butter": ["makhan", "salted butter", "unsalted butter"],
    "ghee": ["clarified butter", "desi ghee"],
    "cream": ["fresh cream", "malai", "whipping cream"],
    "milk powder": ["dairy whitener"],
    "condensed milk": ["milkmaid", "sweetened condensed milk"],
    "egg": ["eggs", "anda", "egg whites", "egg white", "boiled egg"],
    "tofu": ["bean curd"],
    "chicken": ["chicken breast", "chicken breast fillet", "murgh"],
    "chicken curry cut": ["chicken thigh", "chicken legs", "chicken pieces", "chicken with bone"],
    "mutton": ["goat meat", "lamb", "mutton pieces"],
    "fish": ["salmon", "tuna", "rohu", "machli", "fish fillet"],
    "prawns": ["shrimp", "jhinga"],
    "potato": ["potatoes", "aloo", "aloo cubes"],
    "onion": ["onions", "pyaz", "pyaj", "red onion", "shallot"],
    "tomato": ["tomatoes", "tamatar", "cherry tomato"],
    "garlic": ["lehsun", "lasan", "garlic cloves", "garlic paste"],
    "ginger": ["adrak", "ginger paste", "ginger garlic paste"],
    "green chilli": ["green chili", "hari mirch", "chillies", "green chillies"],
    "coriander leaves": ["cilantro", "coriander", "dhania leaves", "fresh coriander"],
    "mint": ["pudina", "mint leaves"],
    "spinach": ["palak", "baby spinach"],
    "cabbage": ["patta gobi", "green cabbage"],
    "cauliflower": ["gobi", "phool gobi"],
    "carrot": ["carrots", "gajar"],
    "peas": ["green peas", "matar", "frozen peas"],
    "beans": ["green beans", "french beans", "string beans"],
    "brinjal": ["eggplant", "aubergine", "baingan"],
    "okra": ["bhindi", "lady finger"],
    "capsicum": ["bell pepper", "green pepper", "red pepper", "shimla mirch", "bell peppers"],
    "cucumber": ["kheera", "cucumbers"],
    "pumpkin": ["kaddu", "butternut squash"],
    "mushroom": ["mushrooms", "button mushroom"],
    "corn": ["sweetcorn", "sweet corn", "bhutta", "corn kernels"],
    "lettuce": ["salad leaves", "arugula", "rocket"],
    "banana": ["bananas", "kela"],
    "apple": ["apples"],
    "mango": ["mangoes", "aam"],
    "orange": ["oranges", "santra"],
    "lemon": ["lime", "nimbu", "lemons"],
    "grapes": ["angoor"],
    "papaya": ["papita"],
    "coconut": ["nariyal", "desiccated coconut", "grated coconut"],
    "oil": ["cooking oil", "sunflower oil", "vegetable oil", "refined oil", "rice bran oil", "canola oil"],
    "olive oil": ["extra virgin olive oil"],
    "mustard oil": ["sarson oil", "kachi ghani mustard oil"],
    "peanuts": ["peanut", "groundnuts", "moongphali"],
    "peanut butter": ["peanut spread"],
    "cashew": ["cashews", "kaju", "cashew nuts"],
    "almond": ["almonds", "badam"],
    "coconut milk": ["coconut cream"],
    "sugar": ["cheeni", "white sugar", "granulated sugar"],
    "jaggery": ["gur", "gud"],
    "honey": ["shahad"],
    "salt": ["namak", "sea salt", "rock salt"],
    "water": ["hot water", "warm water", "cold water"],
    "soy sauce": ["soya sauce"],
    "ketchup": ["tomato ketchup", "tomato sauce", "tomato puree"],
    "mayonnaise": ["mayo"],
    "mustard": ["mustard sauce", "yellow mustard"],
    "jam": ["jelly", "marmalade", "fruit jam"],
    "pickle": ["achaar", "achar", "mango pickle"],
    "tamarind": ["imli", "tamarind paste"],
    "vinegar": ["white vinegar", "apple cider vinegar"],
    "dark chocolate": ["chocolate", "cocoa"],
    "ice cream": ["vanilla ice cream"],
    "soft drink": ["coke", "cola", "soda", "pepsi", "cold drink"],
    "tea": ["chai", "milk tea", "tea leaves"],
    "coffee": ["filter coffee", "instant coffee"],
    "turmeric": ["haldi", "turmeric powder"],
    "chilli powder": ["chili powder", "lal mirch", "red chilli powder", "kashmiri chilli"],
    "cumin": ["jeera", "cumin seeds"],
    "coriander powder": ["dhania powder", "ground coriander"],
    "garam masala": ["garam masala powder", "kitchen king masala"],
    "mustard seeds": ["rai", "sarson seeds"],
    "curry leaves": ["kadi patta", "meetha neem"],
    "asafoetida": ["hing"],
    "spices": ["masala", "mixed spices", "spice mix"],
    "herbs": ["mixed herbs", "parsley", "basil", "oregano", "thyme"],
}

# Volume/weight units a recipe line may use, in grams. Where a unit depends on
# the ingredient (a cup of rice is heavier than a cup of spinach), the per
# ingredient override wins.
UNIT_GRAMS = {
    "g": 1.0, "gm": 1.0, "gms": 1.0, "gram": 1.0, "grams": 1.0, "gr": 1.0,
    "kg": 1000.0, "kgs": 1000.0, "kilogram": 1000.0, "kilograms": 1000.0,
    "mg": 0.001,
    "ml": 1.0, "millilitre": 1.0, "millilitres": 1.0, "milliliter": 1.0,
    "l": 1000.0, "litre": 1000.0, "litres": 1000.0, "liter": 1000.0, "liters": 1000.0,
    "tsp": 5.0, "teaspoon": 5.0, "teaspoons": 5.0,
    "tbsp": 15.0, "tablespoon": 15.0, "tablespoons": 15.0,
    "cup": 240.0, "cups": 240.0,
    "glass": 240.0, "glasses": 240.0,
    "katori": 150.0, "bowl": 200.0, "bowls": 200.0,
    "pinch": 1.0, "pinches": 1.0,
    "handful": 30.0, "handfuls": 30.0,
    "slice": 30.0, "slices": 30.0,
    "packet": 70.0, "packets": 70.0, "sachet": 20.0,
    "can": 330.0, "bottle": 500.0,
}

# Units that mean "one of the ingredient", so the ingredient's own portion wins.
COUNT_UNITS = {"", "piece", "pieces", "pc", "pcs", "no", "nos", "medium", "small",
               "large", "whole", "unit", "units", "each"}
