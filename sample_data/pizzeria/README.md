# Brick & Ember Pizzeria: test data (simulated)

Three Chicago-area locations, 150 days of item sales ending yesterday. All numbers are simulated
(weekday, holiday and weather patterns plus noise). Do not present them as real results.
Regenerate with `python sample_data/make_pizzeria_data.py`.

## Setup
1. Sign up, then add 3 locations: Downtown Loop, Lincoln Park, Naperville.
2. Import Wizard, once per location (pick that location at the import step):

| Order | File | Import type | Location |
|---|---|---|---|
| 1 | `menu.csv` | Menu | each of the 3 |
| 2 | `inventory_<store>.csv` | Inventory | matching store |
| 3 | `item_sales_<store>.csv` | Item sales | matching store |
| 4 | `meal_logs_<store>.csv` | Sales (meal logs) | matching store (optional, feeds the classic Dashboard and Predictions) |

`item_sales_lincoln_park.csv` uses Toast-style headers (Business Date, Menu Item, Day Part, Item Qty, Net Amount)
to test column mapping.

3. Forecast page: Update forecast for each location (150 days of history allows the 30-day horizon).
4. Recipes page: enter `manual_entry/recipes.csv` for each location's menu items.
   The app has no recipe CSV import. Units mix oz, fl oz, lb and gal on purpose to test conversion.
5. Waste page: enter rows from `manual_entry/waste_log_<store>.csv`. The app has no waste CSV import.

## What each store tests
- Downtown Loop: busiest store. Mozzarella and Fresh Basil start below reorder level.
- Lincoln Park: Toast-style headers. Pepperoni starts low.
- Naperville: smallest store. Bone-in Wings and Romaine start low.
- Closed Thanksgiving and Dec 25 (no rows), plus July 4, Dec 24, Dec 31, Oct 31, Feb 14 and Jan 1 volume swings,
  when they fall in the date range.
