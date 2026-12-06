# 2026 Key Numbers (PROVISIONAL year)

Status as of 2026-12-06: the federal computation (Rev. Proc. 2025-32 / 2025-19) and NYS/NYC tax rate
schedules, recapture worksheets, standard deductions, and NYC school credits (IT-2105-I 2026) are in.
The return forms, field mapping, and 2026 IT-196-I are not final yet: there are no blank PDFs or `.keys`
here yet, and `2026` is not in `main.py` `all_years`.

## Federal (final)

Sources: Rev. Proc. 2025-32 (2026 inflation adjustments, incl. OBBBA amendments),
Rev. Proc. 2025-19 (HSA), IRC 164(b)(7) (SALT), 170(p), 170(b)(1)(I), 68 as amended by OBBBA.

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
| Non-itemizer charitable cap | $1,000 | $2,000 |
| HSA limit | $4,400 self-only | $8,750 family |

New rules in `forms_core_impl.py`, gated by config keys, so 2024/2025 are unchanged:
- `amt_phaseout_rate`: 0.50 (0.25 before 2026), on Form 6251 line 5.
- `charitable_nonitemizer_limit`: cash gifts deducted on top of the standard deduction.
  `Charitable` entries flagged `"DonorAdvisedFund": true` are excluded.
- `charitable_agi_floor_rate`: Schedule A line 14 reduced by 0.5% of AGI.
- `itemized_limitation_rate`: IRC 68 2/37 reduction of Schedule A line 17 (`ItemizedDeductionLimitation`
  worksheet). It does not apply for AMT, so Form 6251 subtracts it back.

## Provisional, revisit when published (usually December or January)

- **Field names.** `charitable_nonitemizer` (f1040) and `itemized_limitation_adjustment` (f6251) are
  placeholder keys, and `field_maps` is copied from 2025. Map them once the final 2026 PDFs are in
  `forms/2026/` and the `.fields` files exist. `trades_per_page_limit` is also the 2025 value.
- **Non-itemizer charitable deduction for AMT**: Form 6251 line 1b is computed after it (treated as allowed
  for AMT, like the 2025 senior deduction); check against the 2026 Form 6251.
- **NY / NYC.** NYS rate schedules (five lowest brackets cut 0.1% to 3.90%–5.90%), recapture
  worksheets 1–11, standard deductions ($8,000 / $16,050), NYC rate schedules, and NYC school tax
  credits are updated from the official **IT-2105-I (2026)**. Still provisional until 2026 IT-196-I is
  published: `ny_itemized_deduction_threshold` ($340,700 / $408,850, 2025 values) and NY's treatment of
  the new federal charitable floor / IRC 68 limitation.
