# Colson baseline (owner fills in by hand)

`pages.json` is a trimmed crawl of colsongroup.com (crawled 2026-12-11 from the robotics selection guide and the Robotics overview, <=40 pages, <=3 hops). It holds 29 product-relevant pages: 17 from that crawl and 12 product pages (`page_041`-`page_052`) added on 2026-12-11 from links on the listing pages. Each page has id, url, title and passages only. Excerpts and links, no full page copies. For public pushes it was trimmed again (2026-12-12): all 29 pages are kept, but only 821 of the 1,980 passages remain: every passage cited by `catalog.json` or named by a test or data file, plus all passages of the pages the T9 dev questions used. Ids were not renumbered, so gaps in the `_pN` numbers are expected.

`catalog.json` (`{"skus": []}`) and `questions.json` (`{"questions": []}`) are empty on purpose. You fill them. Nothing here has been checked against the live site.

## Where page_id and passage_id come from

Open `pages.json`. Each page has an `id` (`page_033`) and `passages`, each with its own `id` (`page_033_p33`). A SKU field cites the page and the passage that states the value. Table rows are one passage, cells joined with ` | ` (for example `Wheel Diameter | 8`). Find a part by searching the file for its part number.

## Fill-in task

- 8-12 SKUs in `catalog.json`. Check every field value against its cited passage. If the passage does not state a value, leave it `null`; never infer.
- 16 questions in `questions.json`: 4 with `split: "dev"`, 12 with `split: "heldout"`, covering all four question types (see below).
- Commit as `data: Colson baseline (hand-checked)`.

SKU shape: `{sku, product_type, fields: {<name>: {value, unit, page_id, passage_id, scope: "exact"|"series", conditions}}}`
Question shape: `{id, text, constraints: [{field, value, unit, op: "eq"|"gte"|"lte"}], acceptable_skus: [], expected_response: "recommend"|"clarify"|"no_match", split: "dev"|"heldout"}`. `op` defaults to `"eq"` when missing; `"gte"` means the SKU's value must be at least `value`.

Question types (from the 2026-12-08 audit notes). Cover all four, across dev and held-out:

1. One qualifying part: `expected_response: "recommend"`, `acceptable_skus` has exactly 1.
2. Several acceptable parts: `expected_response: "recommend"`, `acceptable_skus` has 2 or more.
3. Incomplete buyer requirements: `expected_response: "clarify"`, `acceptable_skus: []`.
4. No verified match in the subset: `expected_response: "no_match"`, `acceptable_skus: []`.

Rules:
- Record all acceptable SKU ids within your catalog subset, not just one.
- Freeze the dev/held-out split before any tuning.
- Keep near-paraphrases of a question in the same split.
- Introduce load capacity only where a source ties the rating and its operating conditions to the configuration.
- Ground-truth units (decider D11). The 12 catalog SKUs give wheel_diameter and tread_width with unit null (passages say `Wheel Diameter | 8`). To compute acceptable_skus only, `scripts/check_questions.py` reads those unitless values as inches: a constraint on either field must use unit `in` or no unit, and any other unit is an error. catalog.json keeps unit null, and scoring is unchanged (owner D1: a claimed unit against a unitless catalog value goes to the judge). The rule covers these 12 SKUs only, not other parts or sites: the Tango casters on page_051/page_052 say `Wheel Diameter | 125`, which is millimetres.
- Several vs clarify (decider D12). When 2 or more SKUs meet every constraint, compare the values those SKUs state; a field that is null on one SKU is not a difference.
  - `recommend` (several acceptable parts): the matches differ only on minor fields (hardness, swivel_lock, bearing_type, tread_material, wheel_material, or an option with no field, such as a toe guard), or the question text accepts each other difference in words ("any size is fine" covers wheel_diameter and tread_width; "swivel or rigid is fine" covers fastening_type and caster_type).
  - `clarify` (incomplete requirements): the matches differ on product_type, fastening_type, caster_type, wheel_diameter, tread_width or wheel_type, and the question neither constrains nor waives that field. A clarify question asks for a pick ("which should I use", "what do you recommend"), not for a list of what is sold.

## Worked SKU example (example - owner must verify)

Built from real crawled passages on `page_033` (the 38PM08228STO caster page). Verify each cited passage yourself before use.

```json
{
  "sku": "38PM08228STO",
  "product_type": "caster",
  "fields": {
    "wheel_diameter": {"value": 8, "unit": "in", "page_id": "page_033", "passage_id": "page_033_p18", "scope": "exact", "conditions": null},
    "tread_width":    {"value": 2, "unit": "in", "page_id": "page_033", "passage_id": "page_033_p19", "scope": "exact", "conditions": null},
    "capacity":       {"value": 1500, "unit": null, "page_id": "page_033", "passage_id": "page_033_p25", "scope": "exact", "conditions": null}
  }
}
```

Caveats to settle: the passage `Capacity | 1500` gives no unit or operating conditions, and the unit `in` for diameter is not stated in the passage either (the title says "8 x 2"). Per the no-inference rule, leave `unit` null unless a passage states it. `capacity` is a candidate to skip.

## Worked question example (example - owner must verify)

```json
{
  "id": "q_example_1",
  "text": "I need a swivel caster with an 8 inch wheel diameter and a 2 inch tread width.",
  "constraints": [
    {"field": "wheel_diameter", "value": 8, "unit": "in"},
    {"field": "tread_width", "value": 2, "unit": "in"}
  ],
  "acceptable_skus": ["38PM08228STO"],
  "expected_response": "recommend",
  "split": "dev"
}
```

Check `acceptable_skus` is complete: other SKUs in your catalog that satisfy every constraint must be listed too. Wheel AN0822808MAX (`page_037`, passages `page_037_p18`, `page_037_p19`, `page_037_p26`) is also 8 x 2 but is a wheel, not a swivel caster, so it should not be acceptable here.
