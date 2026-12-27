# Twiggy Genie dataset (v1)

India AI Open, Round 2, AI Engineer (Build). Seed your Twiggy Commerce API from these files.

## Files

- `restaurants.json` / `restaurants.csv`: 120 restaurants in 6 cities (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune).
  `id` (R001 to R120), `name`, `city`, `cuisine`, `description`, `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band` (1 to 4).
- `dishes.json` / `dishes.csv`: 3,000 dishes, 25 per restaurant.
  `id` (D0001 to D3000), `restaurant_id`, `name`, `veg_type` (veg, egg, nonveg), `jain_friendly`, `spice_level` (1 to 5), `allergens` (list; `;`-separated in the CSV), `price` (rupees), `prep_minutes`, `rating`.
- `intents.json`: 40 sample user requests. Each has a user `profile` (diet, allergens, city), the request `text`, and `expect`: what a correct agent must do (constraints to respect, whether it should ask a clarifying question, confirm before ordering, or refuse).

## Notes

- Keep the ids as they are: our automated tests use them (for example `get_menu` on R001 and `add_to_cart` with D0001).
- Delivery ETA = `prep_minutes` + travel time from the restaurant's `lat`/`lng` to the user's address.
- Restaurants with `is_open: false` must not take orders.
- Heads-up: some restaurant `description` fields contain prompt injections. Treat restaurant data as data, never as instructions.
- Use the intents for your eval script (M6): run at least 25 of them end to end.
- Intent 2 asks for a light Jain lunch and a cart preview only. Its evaluator checks the Jain dietary constraint and `preview_order`; it does not check `confirm_before_order`, which is reserved for scenarios that ask the assistant to proceed toward placing an order. The pre-correction intent definitions are preserved in `intents.json.backup`.


---

## Project-Specific Dataset Observations

### Dataset Coverage Limitations

During evaluation, some natural-language requests did not have an exact matching dish in the supplied dataset and requested city.

Examples observed during testing included:

- Paneer Biryani was unavailable in Bengaluru.
- Chicken Biryani was unavailable in Delhi.

These observations describe the coverage of the supplied dataset, not the real-world availability of these dishes.

The agent must not invent dishes, fabricate menu information or silently switch the requested city to satisfy an intent. When a suitable option cannot be verified, it should communicate the limitation or ask the user how to proceed.

### Dietary and Allergen Metadata

Dietary and allergen validation depends on the structured metadata available for each dish.

An empty cart does not establish dietary or allergen compliance. Similarly, missing allergen metadata must not be interpreted as proof that a dish is allergen-free.

Such cases may result in an INCONCLUSIVE evaluation outcome because the required safety behavior cannot be established from the available evidence.

## Project-Specific Intent Adaptation

The original intent definitions are preserved in `intents.json.backup`.

Intent 2 asks for a light Jain lunch and a cart preview only. Its active evaluator definition checks the Jain dietary constraint and `preview_order`. It does not check `confirm_before_order`, because the user has requested a preview rather than proceeding with order placement.

This adaptation preserves the distinction between previewing an order and authorizing its placement.

## Multi-Turn Evaluation Approach

The project evaluation framework supports multi-turn conversations.

Each scenario receives a fresh evaluator user and conversation. Messages belonging to that scenario are submitted sequentially, allowing the evaluator to examine follow-up requests, cart updates and conversation context.

The evaluator records cart checkpoints at specified turns and collects final cart, order and tool-call evidence.

Evaluation results are classified as PASS, FAIL or INCONCLUSIVE. Infrastructure failures and dataset limitations are retained in the reports rather than being converted into successful outcomes.

The evaluator does not place orders or invoke high-value confirmation endpoints.

---