"""
Generate realistic CSV test data for a 3-location Chicago pizzeria ("Brick & Ember Pizzeria").

    python sample_data/make_pizzeria_data.py

Writes to sample_data/pizzeria/. Dates end yesterday so the data always looks current.
The numbers are simulated (weekday/holiday/weather patterns + noise); they are NOT real sales.
"""
import csv
import os
from datetime import date, timedelta

import numpy as np

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pizzeria")
DAYS = 150
rng = np.random.default_rng(2026)
END = date.today() - timedelta(days=1)
START = END - timedelta(days=DAYS - 1)

# name, category, price, food cost, serving size (oz), avg units/day at a scale-1.0 store, weekday weights, dayparts
MENU = [
    ("Margherita Pizza", "main", 14.00, 3.60, 16, 34),
    ("Pepperoni Pizza", "main", 16.00, 4.40, 18, 62),
    ("Supreme Pizza", "main", 18.00, 5.60, 22, 28),
    ("BBQ Chicken Pizza", "main", 17.00, 5.10, 20, 24),
    ("Veggie Pizza", "main", 15.00, 4.20, 18, 18),
    ("Cheese Slice", "main", 3.99, 0.90, 6, 70),
    ("Garlic Knots", "side", 6.00, 1.20, 8, 38),
    ("Buffalo Wings (10 pc)", "side", 13.00, 4.80, 14, 22),
    ("Caesar Salad", "side", 9.00, 2.60, 8, 14),
    ("Tiramisu", "dessert", 7.50, 2.30, 5, 12),
    ("Fountain Soda", "beverage", 2.99, 0.40, 16, 95),
]
PRICE = {m[0]: m[2] for m in MENU}
WEEKDAY = [0.80, 0.85, 0.90, 1.00, 1.50, 1.60, 1.25]            # Mon..Sun (pizza peaks Fri/Sat)
DAYPARTS = {"lunch": 0.30, "dinner": 0.58, "late_night": 0.12}
SLICE_DAYPARTS = {"lunch": 0.58, "dinner": 0.27, "late_night": 0.15}   # slices sell at lunch
LOCATIONS = [  # file tag, display name, scale, header style
    ("downtown", "Downtown Loop", 1.25, "plain"),
    ("lincoln_park", "Lincoln Park", 1.0, "toast"),   # headers like a Toast export
    ("naperville", "Naperville", 0.78, "plain"),
]


def thanksgiving(y):
    d = date(y, 11, 1)
    d += timedelta(days=(3 - d.weekday()) % 7 + 21)
    return d


def day_factor(d):
    """Return (multiplier, is_holiday, label). Multiplier None = closed."""
    if d == date(d.year, 12, 25) or d == thanksgiving(d.year):
        return None, True, "closed"
    special = {(7, 4): 0.65, (12, 24): 0.55, (12, 31): 1.45, (10, 31): 1.30, (2, 14): 1.30, (1, 1): 0.7}
    if (d.month, d.day) in special:
        return special[(d.month, d.day)], True, "holiday"
    if d == thanksgiving(d.year) + timedelta(days=1):
        return 1.2, True, "holiday"
    return 1.0, False, ""


def build_sales(scale):
    rows, logs = [], []
    for k in range(DAYS):
        d = START + timedelta(days=k)
        mult, holiday, _ = day_factor(d)
        if mult is None:
            continue
        rainy = rng.random() < 0.22
        weather = "rainy" if rainy else ("cloudy" if rng.random() < 0.3 else "clear")
        trend = 1 + 0.0004 * k
        weather_f = 1.10 if rainy else 1.0            # delivery goes up when it rains
        totals = {"breakfast": 0, "lunch": 0, "dinner": 0}
        for name, _c, price, _cost, _sz, base in MENU:
            mean = base * scale * WEEKDAY[d.weekday()] * mult * trend * weather_f
            day_qty = max(0, rng.normal(mean, mean * 0.09))
            split = SLICE_DAYPARTS if name == "Cheese Slice" else DAYPARTS
            for part, share in split.items():
                q = int(round(day_qty * share * rng.uniform(0.92, 1.08)))
                if q <= 0:
                    continue
                rows.append((d.isoformat(), name, q, part, round(q * price, 2)))
                totals["dinner" if part == "late_night" else part] += q
        for meal, count in totals.items():
            if count:
                logs.append((d.isoformat(), meal, count, "TRUE" if holiday else "FALSE", weather))
    return rows, logs


# Recipe per serving: item -> [(ingredient, qty, unit, yield%, waste allowance%)]
DOUGH = ("Pizza Dough Ball (14in)", 1, "each", 100, 3)
RECIPES = {
    "Margherita Pizza": [DOUGH, ("Pizza Sauce", 4, "fl oz", 100, 2), ("Mozzarella", 8, "oz", 100, 2), ("Fresh Basil", 0.3, "oz", 80, 5)],
    "Pepperoni Pizza": [DOUGH, ("Pizza Sauce", 4, "fl oz", 100, 2), ("Mozzarella", 8, "oz", 100, 2), ("Pepperoni", 4, "oz", 100, 1)],
    "Supreme Pizza": [DOUGH, ("Pizza Sauce", 4, "fl oz", 100, 2), ("Mozzarella", 8, "oz", 100, 2), ("Pepperoni", 2, "oz", 100, 1),
                      ("Italian Sausage", 3, "oz", 90, 2), ("Bell Peppers", 2, "oz", 85, 4), ("Mushrooms", 2, "oz", 90, 4), ("Red Onion", 1.5, "oz", 88, 3)],
    "BBQ Chicken Pizza": [DOUGH, ("BBQ Sauce", 3, "fl oz", 100, 2), ("Mozzarella", 7, "oz", 100, 2), ("Chicken Breast", 4, "oz", 75, 3), ("Red Onion", 1.5, "oz", 88, 3)],
    "Veggie Pizza": [DOUGH, ("Pizza Sauce", 4, "fl oz", 100, 2), ("Mozzarella", 7, "oz", 100, 2), ("Bell Peppers", 2, "oz", 85, 4),
                     ("Mushrooms", 2, "oz", 90, 4), ("Black Olives", 1.5, "oz", 100, 1), ("Red Onion", 1.5, "oz", 88, 3)],
    "Cheese Slice": [("Pizza Dough Ball (14in)", 0.125, "each", 100, 3), ("Pizza Sauce", 0.5, "fl oz", 100, 2), ("Mozzarella", 1, "oz", 100, 2)],
    "Garlic Knots": [("Pizza Dough Ball (14in)", 0.5, "each", 100, 3), ("Butter", 0.5, "oz", 100, 1), ("Fresh Garlic", 0.25, "oz", 85, 3), ("Parmesan", 0.25, "oz", 100, 1)],
    "Buffalo Wings (10 pc)": [("Bone-in Wings", 1.1, "lb", 100, 3), ("Buffalo Sauce", 2, "fl oz", 100, 2)],
    "Caesar Salad": [("Romaine Lettuce", 5, "oz", 85, 6), ("Parmesan", 0.5, "oz", 100, 1)],
    "Tiramisu": [("Tiramisu (prepared tray portion)", 1, "each", 100, 2)],
    "Fountain Soda": [("Soda Syrup (BIB)", 2, "fl oz", 100, 1)],
}
# ingredient -> (inventory unit, unit cost per inventory unit, supplier, lead-time days)
INGREDIENTS = {
    "Pizza Dough Ball (14in)": ("each", 0.62, "Gordon Food Service", 2),
    "Pizza Sauce": ("gal", 11.50, "Sysco", 3), "Mozzarella": ("lb", 3.95, "Sysco", 2),
    "Fresh Basil": ("lb", 14.00, "Midwest Produce Co", 1), "Pepperoni": ("lb", 5.80, "Sysco", 3),
    "Italian Sausage": ("lb", 4.10, "Gordon Food Service", 2), "Bell Peppers": ("lb", 1.90, "Midwest Produce Co", 1),
    "Mushrooms": ("lb", 2.60, "Midwest Produce Co", 1), "Red Onion": ("lb", 0.95, "Midwest Produce Co", 1),
    "Black Olives": ("lb", 3.20, "Sysco", 3), "Chicken Breast": ("lb", 3.35, "Gordon Food Service", 2),
    "BBQ Sauce": ("gal", 13.50, "Sysco", 3), "Butter": ("lb", 3.80, "Sysco", 3), "Fresh Garlic": ("lb", 4.50, "Midwest Produce Co", 1),
    "Parmesan": ("lb", 7.20, "Sysco", 3), "Bone-in Wings": ("lb", 2.85, "Gordon Food Service", 2),
    "Buffalo Sauce": ("gal", 15.00, "Sysco", 3), "Romaine Lettuce": ("lb", 1.70, "Midwest Produce Co", 1),
    "Tiramisu (prepared tray portion)": ("each", 1.55, "Sweet Street Desserts", 3), "Soda Syrup (BIB)": ("gal", 24.00, "Coca-Cola Distributor", 4),
}
TO_INV = {("oz", "lb"): 1 / 16, ("fl oz", "gal"): 1 / 128, ("lb", "lb"): 1, ("each", "each"): 1}
LOW_STOCK = {"downtown": {"Mozzarella", "Fresh Basil"}, "lincoln_park": {"Pepperoni"}, "naperville": {"Bone-in Wings", "Romaine Lettuce"}}


def write(name, header, rows):
    os.makedirs(os.path.dirname(os.path.join(OUT, name)), exist_ok=True)
    with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def daily_usage(scale):
    use = {}
    for name, _c, _p, _cost, _sz, base in MENU:
        for ing, qty, unit, yld, allow in RECIPES[name]:
            inv_unit = INGREDIENTS[ing][0]
            amt = base * scale * 1.15 * qty * TO_INV[(unit, inv_unit)] / (yld / 100) * (1 + allow / 100)
            use[ing] = use.get(ing, 0) + amt
    return use


def main():
    write("menu.csv", ["dish_name", "category", "selling_price", "cost_per_serving", "serving_size"],
          [(n, c, p, cost, sz) for n, c, p, cost, sz, _ in MENU])
    for tag, loc_name, scale, style in LOCATIONS:
        sales, logs = build_sales(scale)
        if style == "toast":
            write(f"item_sales_{tag}.csv", ["Business Date", "Menu Item", "Day Part", "Item Qty", "Net Amount"],
                  [(d, n, p.replace("_", " ").title(), q, r) for d, n, q, p, r in sales])
        else:
            write(f"item_sales_{tag}.csv", ["date", "menu_item", "quantity", "daypart", "revenue"], sales)
        write(f"meal_logs_{tag}.csv", ["date", "meal_type", "actual_count", "is_holiday", "weather"], logs)
        inv = []
        for ing, use in daily_usage(scale).items():
            unit, cost, supplier, lead = INGREDIENTS[ing]
            reorder = use * (lead + 1.5)
            stock = reorder * rng.uniform(0.35, 0.8) if ing in LOW_STOCK[tag] else use * rng.uniform(lead + 2, lead + 6)
            inv.append((ing, unit, round(stock, 1), round(reorder, 1), round(use, 2), cost, supplier))
        write(f"inventory_{tag}.csv", ["name", "unit", "current_stock", "reorder_level", "avg_daily_usage", "unit_cost", "supplier"], inv)
        # Waste log: reference sheet for manual entry (the app has no waste CSV import)
        waste = []
        reasons = [("overproduction", "Pepperoni Pizza", "menu_item", 0.32), ("overproduction", "Cheese Slice", "menu_item", 0.20),
                   ("spoilage", "Fresh Basil", "ingredient", 0.8), ("expiration", "Romaine Lettuce", "ingredient", 1.5),
                   ("prep_error", "Pizza Dough Ball (14in)", "ingredient", 1.5), ("storage", "Mushrooms", "ingredient", 2.0),
                   ("customer_return", "Supreme Pizza", "menu_item", 1.4), ("spoilage", "Bell Peppers", "ingredient", 1.2)]
        for k in range(30):
            d = END - timedelta(days=k)
            for reason, item, kind, lbs in reasons:
                if rng.random() < 0.28:
                    q = round(lbs * rng.uniform(0.6, 1.8) * scale, 2)
                    unit_cost = INGREDIENTS[item][1] if item in INGREDIENTS else PRICE[item] * 0.3
                    waste.append((d.isoformat(), loc_name, item, kind, q, round(q * (unit_cost if kind == "ingredient" else unit_cost * 1.2), 2), reason, ""))
        write(f"manual_entry/waste_log_{tag}.csv", ["waste_date", "location", "item_name", "item_type", "waste_lbs", "waste_cost", "reason", "notes"], waste)
    rec = [(m, ing, q, u, y, a) for m, lst in RECIPES.items() for ing, q, u, y, a in lst]
    write("manual_entry/recipes.csv", ["menu_item", "ingredient", "quantity_per_serving", "unit", "yield_pct", "waste_allowance_pct"], rec)
    print("done:", OUT, "|", START, "to", END)


if __name__ == "__main__":
    main()
