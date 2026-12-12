**This draft was made by AI. Check each row against the live page before you move it into `catalog.json`.**

Source: `catalog.draft.json`, which `scripts/check_draft.py` checks mechanically. The checker only shows that the quote is in the crawled passage. It does not show that the passage matches the live site.

Notes before you review:
- **12 SKUs (3 original + 9 added 2026-12-11).** A second crawl (`backend/audit/crawl.py`, default caps, robots.txt respected) fetched 12 product pages linked from the listing pages (`page_030`, `032`, `034`, `039`, `040`). They are `page_041`-`page_052` in `pages.json`, and each has its own `SKU |` row. Nine were drafted. Three crawled pages are in `pages.json` but not drafted, to stay within 12: `page_050` (5.00008.596), `page_051` (GPR-S-125-PTE/K-TS60-W, Manner brand, dropped by owner decision 2026-12-11 and replaced with 7.00010.459.2 from `page_048`) and `page_052` (GKR-J-S-125-NP/K-TS05-W).
- **Shared sizes on purpose.** Eight SKUs state `Wheel Diameter | 8` and `Tread Width | 2`: six casters and two wheels. Five of the casters are top-plate swivel and one (141XS08228R) is rigid. Different sizes are 6 x 2 (141XS06228SL), 12 x 3 (7.00012.459.2), 10 x 2.5 (7.00010.459.2) and 4 x 1-1/4 (2.00004.4P8).
- **New field names.** `fastening_type`, `caster_type`, `swivel_lock` and `wheel_material` are each the value of the same-named spec row. `fastening_type` was also added to the original 38PM08228STO (page_033_p23) so the 8 x 2 swivel casters can be compared.
- **Strings are verbatim and not normalized.** Hardness shows as `95 Shore A`, `85A`, `65A`, `65-75 Shore A` and `65(+/-5) Shore A`. Bearing type shows as `Roller` and `Roller Bearing`. Pick a normal form before you write questions that compare them.
- **Units are null throughout.** No spec row gives a unit (`Wheel Diameter | 8`). This follows the README's no-inference rule.
- **No capacity field.** `Capacity | 1500` (page_033_p25), `Capacity | 300` (page_036_p28) and every capacity row on the new pages (for example `Capacity | 675` on page_044) give no unit or operating conditions, so under the README rule they were left out.
- **What scope "exact" means here.** The value comes from the spec table of a page that names only this SKU (its `SKU | ...` row). The passage itself does not repeat the part number. If you want stricter evidence, re-mark these rows "series".
- **Rows marked FLAG** are calls I was unsure about. There are 8 of them: 3 from the first draft and 5 from the extension.

| sku | field | value | unit | scope | conditions | page url | quote | flag | owner OK? |
|---|---|---|---|---|---|---|---|---|---|
| 38PM08228STO | part_number | 38PM08228STO | | exact | | https://www.colsongroup.com/38-series-maintenance-free-top-plate-swivel-caster-with-8-x-2-green-tread-on-aluminum-core-pm-round-polyurethane-aluminum-core-wheel-38pm08228sto | `SKU \| 38PM08228STO` | | |
| 38PM08228STO | product_type | caster | | exact | | (same as above) | `Top Plate Swivel Caster` | | |
| 38PM08228STO | wheel_diameter | 8 | | exact | | (same) | `Wheel Diameter \| 8` | | |
| 38PM08228STO | tread_width | 2 | | exact | | (same) | `Tread Width \| 2` | | |
| 38PM08228STO | wheel_type | PM - Round Polyurethane (Aluminum Core) | | exact | | (same) | `Wheel Type \| PM - Round Polyurethane (Aluminum Core)` | FLAG: kept verbatim. I did not split it into tread_material=polyurethane, because that would be my reading of it. Decide whether to add that field. | |
| 38PM08228STO | bearing_type | Precision Ball | | exact | | (same) | `Bearing Type \| Precision Ball` | | |
| 38PM08228STO | hardness | 95 Shore A | | exact | | (same) | `Hardness \| 95 Shore A` | | |
| 38PM08228STO | fastening_type | Top Plate Swivel | | exact | | (same) | `Fastening Type \| Top Plate Swivel` | added 2026-12-11 | |
| AN0822808MAX | part_number | AN0822808MAX | | exact | | https://www.colsongroup.com/cg-max-orange-8-x-2-wheel-with-precision-ball-bearing-an0822808max | `SKU \| AN0822808MAX` | | |
| AN0822808MAX | product_type | wheel | | exact | | (same) | `CG-MAX Orange 8 x 2 Wheel` | | |
| AN0822808MAX | wheel_diameter | 8 | | exact | | (same) | `Wheel Diameter \| 8` | | |
| AN0822808MAX | tread_width | 2 | | exact | | (same) | `Tread Width \| 2` | | |
| AN0822808MAX | bearing_type | Precision Ball | | exact | | (same) | `Bearing Type \| Precision Ball` | | |
| AN0822808MAX | hardness | 85A | | exact | | (same) | `Hardness \| 85A` | | |
| AN0822808MAX | tread_material | polyurethane | | series | | https://www.colsongroup.com/robotics-caster-wheel-selection-guide/ | `The CG-MAX Orange 8 × 2 in. wheel pairs a polyurethane tread with a precision ball bearing.` | FLAG: the selection guide names the product line and size, not the part number. The SKU's own page (page_037) states no tread material. The guide also says "8 × 2 in.", which you could use as a unit source, but I did not use it. Keep this row, re-mark it exact, or drop it. | |
| 2.00004.4P8 | part_number | 2.00004.4P8 | | exact | | https://www.colsongroup.com/performa-flat-gray-tread-tpe-tpr-polyolefin-4-x-1-1-4-wheel-with-precision-bearing-2-00004-4p8 | `SKU \| 2.00004.4P8` | | |
| 2.00004.4P8 | product_type | wheel | | exact | | (same) | `4 x 1-1/4 Wheel` | | |
| 2.00004.4P8 | wheel_diameter | 4 | | exact | | (same) | `Wheel Diameter \| 4` | | |
| 2.00004.4P8 | tread_width | 1-1/4 | | exact | | (same) | `Tread Width \| 1-1/4` | FLAG: kept as the string "1-1/4". It was not converted to 1.25, which is a conversion. Choose a numeric form before writing questions that compare widths. | |
| 2.00004.4P8 | tread_material | TPE/TPR | | exact | | (same) | `Tread Detail \| TPE/TPR` | | |
| 2.00004.4P8 | bearing_type | Precision | | exact | | (same) | `Bearing Type \| Precision` | | |
| 2.00004.4P8 | hardness | 65A | | exact | | (same) | `Hardness \| 65A` | | |
| 38PM08228SLTO | part_number | 38PM08228SLTO | | exact | | https://www.colsongroup.com/38-series-maintenance-free-top-plate-swivel-caster-with-8-x-2-green-tread-on-aluminum-core-pm-round-polyurethane-aluminum-core-wheel-38pm08228slto | `SKU \| 38PM08228SLTO` |  | |
| 38PM08228SLTO | product_type | caster | | exact | | (same) | `Top Plate Swivel Caster` |  | |
| 38PM08228SLTO | wheel_diameter | 8 | | exact | | (same) | `Wheel Diameter \| 8` |  | |
| 38PM08228SLTO | tread_width | 2 | | exact | | (same) | `Tread Width \| 2` |  | |
| 38PM08228SLTO | wheel_type | PM - Round Polyurethane (Aluminum Core) | | exact | | (same) | `Wheel Type \| PM - Round Polyurethane (Aluminum Core)` |  | |
| 38PM08228SLTO | bearing_type | Precision Ball | | exact | | (same) | `Bearing Type \| Precision Ball` |  | |
| 38PM08228SLTO | fastening_type | Top Plate Swivel | | exact | | (same) | `Fastening Type \| Top Plate Swivel` |  | |
| 38PM08228SLTO | swivel_lock | Hand Operated Swivel Lock (L) | | exact | | (same) | `Swivel Lock \| Hand Operated Swivel Lock (L)` |  | |
| 38PM08228SLTO | hardness | 95 Shore A | | exact | | (same) | `Hardness \| 95 Shore A` |  | |
| 38PM08228S80A | part_number | 38PM08228S80A | | exact | | https://www.colsongroup.com/38-series-maintenance-free-top-plate-swivel-caster-with-8-x-2-butterscotch-tread-on-aluminum-core-pm-round-polyurethane-aluminum-core-wheel-38pm08228s80a | `SKU \| 38PM08228S80A` |  | |
| 38PM08228S80A | product_type | caster | | exact | | (same) | `Top Plate Swivel Caster` |  | |
| 38PM08228S80A | wheel_diameter | 8 | | exact | | (same) | `Wheel Diameter \| 8` |  | |
| 38PM08228S80A | tread_width | 2 | | exact | | (same) | `Tread Width \| 2` |  | |
| 38PM08228S80A | wheel_type | PM - Round Polyurethane (Aluminum Core) | | exact | | (same) | `Wheel Type \| PM - Round Polyurethane (Aluminum Core)` |  | |
| 38PM08228S80A | bearing_type | Precision Ball | | exact | | (same) | `Bearing Type \| Precision Ball` |  | |
| 38PM08228S80A | fastening_type | Top Plate Swivel | | exact | | (same) | `Fastening Type \| Top Plate Swivel` |  | |
| 38PM08228S80A | hardness | 80 Shore A | | exact | | (same) | `Hardness \| 80 Shore A` |  | |
| 28XS08201STO | part_number | 28XS08201STO | | exact | | https://www.colsongroup.com/28-series-maintenance-free-top-plate-swivel-caster-with-8-x-2-grey-tread-on-grey-core-xs-performa-x-tra-soft-rubber-flat-prevenz-antimicrobial-wheel-28xs08201sto | `SKU \| 28XS08201STO` |  | |
| 28XS08201STO | product_type | caster | | exact | | (same) | `Top Plate Swivel Caster` |  | |
| 28XS08201STO | wheel_diameter | 8 | | exact | | (same) | `Wheel Diameter \| 8` |  | |
| 28XS08201STO | tread_width | 2 | | exact | | (same) | `Tread Width \| 2` |  | |
| 28XS08201STO | wheel_type | XS - Performa X-tra Soft Rubber (Flat) - Prevenz Antimicrobial | | exact | | (same) | `Wheel Type \| XS - Performa X-tra Soft Rubber (Flat) - Prevenz Antimicrobial` |  | |
| 28XS08201STO | bearing_type | Roller Bearing | | exact | | (same) | `Bearing Type \| Roller Bearing` | FLAG: the page says "Roller Bearing" and the Performa pages say "Roller". Kept verbatim. Normalize before you compare. | |
| 28XS08201STO | fastening_type | Top Plate Swivel | | exact | | (same) | `Fastening Type \| Top Plate Swivel` |  | |
| 28XS08201STO | hardness | 65-75 Shore A | | exact | | (same) | `Hardness \| 65-75 Shore A` |  | |
| 141XS08228S | part_number | 141XS08228S | | exact | | https://www.colsongroup.com/141-series-top-plate-swivel-caster-with-8-x-2-grey-tread-on-grey-core-xs-performa-x-tra-soft-rubber-flat-prevenz-antimicrobial-wheel-141xs08228s | `SKU \| 141XS08228S` |  | |
| 141XS08228S | product_type | caster | | exact | | (same) | `Top Plate Swivel Caster` |  | |
| 141XS08228S | caster_type | Swivel | | exact | | (same) | `Caster Type \| Swivel` |  | |
| 141XS08228S | wheel_diameter | 8 | | exact | | (same) | `Wheel Diameter \| 8` |  | |
| 141XS08228S | tread_width | 2 | | exact | | (same) | `Tread Width \| 2` |  | |
| 141XS08228S | wheel_type | XS - Performa X-tra Soft Rubber (Flat) - Prevenz Antimicrobial | | exact | | (same) | `Wheel Type \| XS - Performa X-tra Soft Rubber (Flat) - Prevenz Antimicrobial` | FLAG: wheel_material left out. The page says `Wheel Material \| Rubber` (p33/p34) but also `Wheel Category \| Polyurethane on Polypropylene`, which conflicts. Decide which one, if either, to use. | |
| 141XS08228S | bearing_type | Precision Ball | | exact | | (same) | `Bearing Type \| Precision Ball` |  | |
| 141XS08228S | fastening_type | Top Plate Swivel | | exact | | (same) | `Fastening Type \| Top Plate Swivel` |  | |
| 141XS08228S | hardness | 65-75 Shore A | | exact | | (same) | `Hardness \| 65-75 Shore A` |  | |
| 141XS08228R | part_number | 141XS08228R | | exact | | https://www.colsongroup.com/141-series-top-plate-rigid-caster-with-8-x-2-grey-tread-on-grey-core-xs-performa-x-tra-soft-rubber-flat-prevenz-antimicrobial-wheel-141xs08228r | `SKU \| 141XS08228R` |  | |
| 141XS08228R | product_type | caster | | exact | | (same) | `Top Plate Rigid Caster` |  | |
| 141XS08228R | caster_type | Rigid | | exact | | (same) | `Caster Type \| Rigid` |  | |
| 141XS08228R | wheel_diameter | 8 | | exact | | (same) | `Wheel Diameter \| 8` |  | |
| 141XS08228R | tread_width | 2 | | exact | | (same) | `Tread Width \| 2` |  | |
| 141XS08228R | wheel_type | XS - Performa X-tra Soft Rubber (Flat) - Prevenz Antimicrobial | | exact | | (same) | `Wheel Type \| XS - Performa X-tra Soft Rubber (Flat) - Prevenz Antimicrobial` | FLAG: wheel_material left out. The page says `Wheel Material \| Rubber` (p33/p34) but also `Wheel Category \| Polyurethane on Polypropylene`, which conflicts. Decide which one, if either, to use. | |
| 141XS08228R | bearing_type | Precision Ball | | exact | | (same) | `Bearing Type \| Precision Ball` |  | |
| 141XS08228R | fastening_type | Top Plate Rigid | | exact | | (same) | `Fastening Type \| Top Plate Rigid` |  | |
| 141XS08228R | hardness | 65-75 Shore A | | exact | | (same) | `Hardness \| 65-75 Shore A` |  | |
| 141XS06228SL | part_number | 141XS06228SL | | exact | | https://www.colsongroup.com/141-series-top-plate-swivel-caster-with-6-x-2-grey-tread-on-grey-core-xs-performa-x-tra-soft-rubber-flat-prevenz-antimicrobial-wheel-141xs06228sl | `SKU \| 141XS06228SL` |  | |
| 141XS06228SL | product_type | caster | | exact | | (same) | `Top Plate Swivel Caster` |  | |
| 141XS06228SL | caster_type | Swivel | | exact | | (same) | `Caster Type \| Swivel` |  | |
| 141XS06228SL | wheel_diameter | 6 | | exact | | (same) | `Wheel Diameter \| 6` |  | |
| 141XS06228SL | tread_width | 2 | | exact | | (same) | `Tread Width \| 2` |  | |
| 141XS06228SL | wheel_type | XS - Performa X-tra Soft Rubber (Flat) - Prevenz Antimicrobial | | exact | | (same) | `Wheel Type \| XS - Performa X-tra Soft Rubber (Flat) - Prevenz Antimicrobial` | FLAG: wheel_material left out. The page says `Wheel Material \| Rubber` (p33/p34) but also `Wheel Category \| Polyurethane on Polypropylene`, which conflicts. Decide which one, if either, to use. | |
| 141XS06228SL | bearing_type | Precision Ball | | exact | | (same) | `Bearing Type \| Precision Ball` |  | |
| 141XS06228SL | fastening_type | Top Plate Swivel | | exact | | (same) | `Fastening Type \| Top Plate Swivel` |  | |
| 141XS06228SL | swivel_lock | Swivel Lock (L) | | exact | | (same) | `Swivel Lock \| Swivel Lock (L)` | FLAG: "Swivel Lock (L)" here, "Hand Operated Swivel Lock (L)" on 38PM08228SLTO. Both carry the (L) code, but I did not treat them as the same lock. | |
| 141XS06228SL | hardness | 65-75 Shore A | | exact | | (same) | `Hardness \| 65-75 Shore A` |  | |
| 7.00012.459.2 | part_number | 7.00012.459.2 | | exact | | https://www.colsongroup.com/performa-rubber-flat-black-tread-polyolefin-12-x-3-wheel-with-roller-bearing-7-00012-459-2 | `SKU \| 7.00012.459.2` |  | |
| 7.00012.459.2 | product_type | wheel | | exact | | (same) | `12 x 3 Wheel` |  | |
| 7.00012.459.2 | wheel_diameter | 12 | | exact | | (same) | `Wheel Diameter \| 12` |  | |
| 7.00012.459.2 | tread_width | 3 | | exact | | (same) | `Tread Width \| 3` |  | |
| 7.00012.459.2 | wheel_type | Performa Rubber | | exact | | (same) | `Wheel Type \| Performa Rubber` |  | |
| 7.00012.459.2 | wheel_material | High-Performance Rubber | | exact | | (same) | `Wheel Material \| High-Performance Rubber` |  | |
| 7.00012.459.2 | bearing_type | Roller | | exact | | (same) | `Bearing Type \| Roller` |  | |
| 7.00012.459.2 | hardness | 65(+/-5) Shore A | | exact | | (same) | `Hardness \| 65(+/-5) Shore A` |  | |
| 5.00008.5P5 | part_number | 5.00008.5P5 | | exact | | https://www.colsongroup.com/performa-rubber-round-gray-tread-polyolefin-8-x-2-wheel-with-precision-sealed-ball-bearing-5-00008-5p5 | `SKU \| 5.00008.5P5` |  | |
| 5.00008.5P5 | product_type | wheel | | exact | | (same) | `8 x 2 Wheel` |  | |
| 5.00008.5P5 | wheel_diameter | 8 | | exact | | (same) | `Wheel Diameter \| 8` |  | |
| 5.00008.5P5 | tread_width | 2 | | exact | | (same) | `Tread Width \| 2` |  | |
| 5.00008.5P5 | wheel_type | Performa Rubber | | exact | | (same) | `Wheel Type \| Performa Rubber` |  | |
| 5.00008.5P5 | wheel_material | High-Performance Rubber | | exact | | (same) | `Wheel Material \| High-Performance Rubber` |  | |
| 5.00008.5P5 | bearing_type | Precision Sealed Ball | | exact | | (same) | `Bearing Type \| Precision Sealed Ball` |  | |
| 5.00008.5P5 | hardness | 65(+/-5) Shore A | | exact | | (same) | `Hardness \| 65(+/-5) Shore A` |  | |
| 7.00010.459.2 | part_number | 7.00010.459.2 | | exact | | https://www.colsongroup.com/performa-rubber-flat-black-tread-polyolefin-10-x-2-5-wheel-with-roller-bearing-7-00010-459-2 | `SKU \| 7.00010.459.2` |  | |
| 7.00010.459.2 | product_type | wheel | | exact | | (same) | `10 x 2.5 Wheel` |  | |
| 7.00010.459.2 | wheel_diameter | 10 | | exact | | (same) | `Wheel Diameter \| 10` |  | |
| 7.00010.459.2 | tread_width | 2.5 | | exact | | (same) | `Tread Width \| 2.5` |  | |
| 7.00010.459.2 | wheel_type | Performa Rubber | | exact | | (same) | `Wheel Type \| Performa Rubber` |  | |
| 7.00010.459.2 | wheel_material | High-Performance Rubber | | exact | | (same) | `Wheel Material \| High-Performance Rubber` |  | |
| 7.00010.459.2 | bearing_type | Roller | | exact | | (same) | `Bearing Type \| Roller` |  | |
| 7.00010.459.2 | hardness | 65(+/-5) Shore A | | exact | | (same) | `Hardness \| 65(+/-5) Shore A` |  | |
