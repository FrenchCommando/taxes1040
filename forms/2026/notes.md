# 2026 Key Numbers

Status as of 2026-12-26:
- **Final 2026 PDFs saved in `forms/2026/`:** Federal Form 1040, Schedules 1, 1-A, 2, 3, B, D, Forms 1116, 6251, 6781, 8889, 8959, 8960, and NY Form IT-196.
- **Computation rules:** Federal numbers (Rev. Proc. 2025-32 / 2025-19), NYS/NYC rate schedules, recapture worksheets, standard deductions, and NYC school credits (IT-2105-I 2026), and NY IT-196 Line 40 thresholds + 0.5% charitable floor (IT-196 / IT-196-I 2026) are all in.
- **Still pending before enabling 2026 PDF filling in `main.py`:** Final 2026 IRS Schedule A, Form 8949, Form 6251 instructions, and NY IT-201 PDF (currently draft/unavailable on irs.gov & tax.ny.gov), plus creating `fields_mapping/2026/` `.fields` -> `.keys`.

## Federal (final)

Sources: Rev. Proc. 2025-32 (2026 inflation adjustments, incl. OBBBA amendments),
Rev. Proc. 2025-19 (HSA), IRC 164(b)(7) (SALT), 170(p), 170(b)(1)(I), 68 as amended by OBBBA,
and the final 2026 Form 1040 / Schedule 1-A / Form 6251 + draft 2026 Schedule A / instructions.

| Item | Single | MFJ |
|------|--------|-----|
| Standard deduction | $16,100 | $32,200 |
| 37% bracket starts | $640,600 | $768,700 |
| 0% cap gains ceiling | $49,450 | $98,900 |
| 15%/20% boundary | $545,500 | $613,700 |
| AMT exemption | $90,100 | $140,200 |
| AMT phaseout start (50% rate) | $500,000 | $1,000,000 |
| AMT 28% threshold | $244,500 | $244,500 |
| SALT cap / phaseout start | $40,400 / $505,000 | same |
| Non-itemizer charitable cap (1040 line 12f) | $1,000 | $2,000 |
| HSA limit | $4,400 self-only | $8,750 family |

Rules verified against the 2026 forms/drafts:
- `amt_phaseout_rate`: 0.50 (Form 6251 Exemption Worksheet line 5).
- `charitable_nonitemizer_limit`: cash gifts deducted on **Form 1040 line 12f** (not DAFs). Confirmed allowed for AMT on final 2026 Form 6251 (line 1a uses 1040 line 14 minus Schedule 1-A line 43; line 2a adds back only 1040 line 12e).
- `charitable_agi_floor_rate`: 0.5% of AGI on **Schedule A line 15** (Charitable Contribution Limitation Worksheet, applied to lines 11 + 12 + 14).
- `itemized_limitation_rate`: **5.4% (`0.054`)** per draft 2026 Schedule A *Itemized Deduction Worksheet — Line 18*, line 8 (rounding IRC 68's 2/37).
- **Form 1040 layout changes (final):** `12f` = non-itemizer charitable, `13a` = Schedule 1-A line 44, `13b` = QBI (swapped from 2025), `24a`/`24b`/`24c` = total tax split, `32a`/`32b`/`32c` = refundable credits split.
- **Schedule 1-A layout changes (final):** expanded to 3 pages; senior deduction moved from line 37 -> **43**, total from line 38 -> **44**.

## NY / NYC (final IT-2105-I & IT-196 / IT-196-I 2026)

- NYS rate schedules (five lowest brackets cut 0.1% to 3.90%–5.90%), recapture worksheets 1–11, standard deductions ($8,000 / $16,050 / $11,200), NYC rate schedules, and NYC school tax credits from **IT-2105-I (2026)**.
- **IT-196 Line 40 thresholds** from **IT-196-I (2026)**: $349,750 Single / $419,700 MFJ / $384,750 HoH / $209,850 MFS (and Line 40 worksheet line 2 drops line 16a).
- **IT-196 0.5% charitable AGI floor**: final 2026 IT-196 conforms to the 0.5% federal AGI floor (lines `16a` cash, `16c` non-cash, `16d` carryover, `17` sum, `18a` federal AGI, `18b` 0.5% floor, `19` net). NY still uses its own 3%/80% Line 40 worksheet rather than federal IRC 68.

## Still provisional / pending final PDFs

- **Form 6251 & IRC 68**: Final 2026 Form 6251 has no dedicated line for IRC 68 and draft `i6251` (Nov 19, 2026) does not yet mention it under Line 3; `itemized_limitation_adjustment` remains provisional under IRC 56(b)(1)(F) until final `i6251.pdf` clarifies.
- **Schedule A, Form 8949, and NY IT-201 PDFs**: still draft/unavailable; once final, verify `trades_per_page_limit` and generate `fields_mapping/2026/` `.fields`/`.keys` and add `'2026'` to `main.py` `all_years`.
