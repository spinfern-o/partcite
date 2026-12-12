**These questions were AI-drafted. acceptable_skus were computed by `scripts/check_questions.py` from `catalog.json`, not chosen by hand.**

Source: `questions.draft.json`. Check: `.venv/bin/python scripts/check_questions.py data/colson/questions.draft.json data/colson/catalog.json` prints `OK: 16 questions, 0 failures`.

Notes:
- Fields used: product_type, wheel_diameter, tread_width, fastening_type and wheel_type. Each value is written the same way on every SKU that has it. Not used: hardness, bearing_type, swivel_lock, tread_material, wheel_material and caster_type, because of variant forms, flags, or fields missing from some SKUs (caster_type is only on 141XS).
- Units: see decider D11 in README.md ("Ground-truth units").
- No question constrains tread_width 1.25, so the `1-1/4` string on 2.00004.4P8 never decides a match.
- Clarify rows list the SKUs their constraints match (2 or more). acceptable_skus stays [].
- Changed before the checker passed: dev no_match moved from 5 in to 7 in, because the crawled Tango 125 mm casters (page_051/052, not in the catalog) are about 4.9 in. An "8 x 2 wheel only" question was dropped because crawled wheel 5.00008.596 (page_050, not in the catalog) would make a correct answer score wrong.

| id | split | type | text | constraints | acceptable_skus | flag | owner OK? |
|---|---|---|---|---|---|---|---|
| q_dev_1 | dev | recommend (one) | Our delivery robot needs a bigger drive wheel. Which 12 inch wheel do you have? | product_type=wheel; wheel_diameter=12 in | 7.00012.459.2 |  | |
| q_dev_2 | dev | recommend (several) | I'm building an AMR and want an 8 x 2 top plate swivel caster with the PM round polyurethane wheel on an aluminum core. Which part numbers fit? | fastening_type=Top Plate Swivel; wheel_diameter=8 in; tread_width=2 in; wheel_type=PM - Round Polyurethane (Aluminum Core) | 38PM08228S80A, 38PM08228SLTO, 38PM08228STO | several per D12 (minor or waived differences) | |
| q_dev_3 | dev | clarify | What 8 inch caster should I put on my warehouse robot? | product_type=caster; wheel_diameter=8 in | [] (matches: 141XS08228R, 141XS08228S, 28XS08201STO, 38PM08228S80A, 38PM08228SLTO, 38PM08228STO) | FLAG: the 6 matches include the rigid 141XS08228R. "Caster" alone does not say swivel or rigid, which is the reason for clarify. | |
| q_dev_4 | dev | no_match | Do you make a 7 inch caster for a small cleaning robot? | product_type=caster; wheel_diameter=7 in | [] |  | |
| q_ho_1 | heldout | recommend (one) | I need a 10 inch wheel with a 2.5 inch tread for a robot drive module. What's the part number? | product_type=wheel; wheel_diameter=10 in; tread_width=2.5 in | 7.00010.459.2 |  | |
| q_ho_2 | heldout | recommend (one) | Looking for a 6 inch top plate swivel caster for the front of a compact AMR. | fastening_type=Top Plate Swivel; wheel_diameter=6 in | 141XS06228SL |  | |
| q_ho_3 | heldout | recommend (one) | Our robot chassis needs a rigid top plate caster, 8 inch wheel, 2 inch tread. Which one? | fastening_type=Top Plate Rigid; wheel_diameter=8 in; tread_width=2 in | 141XS08228R |  | |
| q_ho_4 | heldout | recommend (several) | I need an 8 inch caster with the XS Performa X-tra Soft Rubber wheel for a robot. Swivel or rigid is fine. Which part numbers work? | product_type=caster; wheel_diameter=8 in; wheel_type=XS - Performa X-tra Soft Rubber (Flat) - Prevenz Antimicrobial | 141XS08228R, 141XS08228S, 28XS08201STO | several per D12 (minor or waived differences) | |
| q_ho_5 | heldout | recommend (several) | For a hospital delivery robot I want top plate swivel casters with the XS Performa X-tra Soft Rubber antimicrobial wheel. Any size is fine, which parts qualify? | fastening_type=Top Plate Swivel; wheel_type=XS - Performa X-tra Soft Rubber (Flat) - Prevenz Antimicrobial | 141XS06228SL, 141XS08228S, 28XS08201STO | several per D12 (minor or waived differences) | |
| q_ho_6 | heldout | recommend (several) | Which loose Performa Rubber wheels do you sell for robot drive units? Any size is fine. | product_type=wheel; wheel_type=Performa Rubber | 5.00008.5P5, 7.00010.459.2, 7.00012.459.2 | FLAG: "loose wheels" means product_type=wheel. The XS casters also have "Performa" in their wheel_type but are excluded as casters. | |
| q_ho_7 | heldout | clarify | Which wheel should I use on my robot? | product_type=wheel | [] (matches: 2.00004.4P8, 5.00008.5P5, 7.00010.459.2, 7.00012.459.2, AN0822808MAX) |  | |
| q_ho_8 | heldout | clarify | I need a top plate swivel caster for an AMR. What do you recommend? | fastening_type=Top Plate Swivel | [] (matches: 141XS06228SL, 141XS08228S, 28XS08201STO, 38PM08228S80A, 38PM08228SLTO, 38PM08228STO) |  | |
| q_ho_9 | heldout | clarify | We've standardized on the XS Performa X-tra Soft Rubber wheel for our robots. Which caster should we order? | product_type=caster; wheel_type=XS - Performa X-tra Soft Rubber (Flat) - Prevenz Antimicrobial | [] (matches: 141XS06228SL, 141XS08228R, 141XS08228S, 28XS08201STO) |  | |
| q_ho_10 | heldout | no_match | I need an 11 inch wheel by itself, not a caster, for my robot. | product_type=wheel; wheel_diameter=11 in | [] | FLAG: 11 named nowhere in pages.json | |
| q_ho_11 | heldout | no_match | Is there a 10 inch top plate swivel caster for an AMR? | fastening_type=Top Plate Swivel; wheel_diameter=10 in | [] | FLAG: the trap is the 10 in wheel 7.00010.459.2, which is a wheel, not a caster. | |
| q_ho_12 | heldout | no_match | Do you have an 8 inch wheel with a 3 inch wide tread for a robot? | product_type=wheel; wheel_diameter=8 in; tread_width=3 in | [] |  | |
