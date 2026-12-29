# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Project Does

Python tool that computes and fills IRS Form 1040 and related federal/state tax forms (2018-2025). 
It reads financial input data (W2, 1099, 1098), performs tax computations, and outputs filled PDF forms plus JSON summaries.

Inputs: the initial version was parsing raw `pdf`/`xml`/`csv` files - a lot of wasted energy - now inputs are `json` filled by the user

Outputs: initially focused on the `pdf` itself (and focusing on printing `pdf` with annotations) - now `json` is more readable and useful (shows clearly what numbers to write on the actual form + summary of important figures)

## How to Run

```bash
# Activate virtualenv
source venv/Scripts/activate   # Windows/Git Bash

# Install dependencies
pip install -r requirements.txt

# Run full pipeline (computation + PDF output)
python main.py

# Dev mode: set dev_mode = True in main.py to regenerate .keys from .fields

# Compute marginal tax rates
python marginal_rates.py                  # default: 2025
python marginal_rates.py --year 2024      # different year

# Real data: never in input_data/ or output/ (tracked, example data only).
# --data-dir points to a folder with its own input_data/{year}/input.json; output/{year}/ is written there.
# Use a folder outside the repo, or /private/ (gitignored).
python -m pipeline.fill_taxes 2026 --data-dir ../taxes_private
python marginal_rates.py --year 2026 --data-dir ../taxes_private

# Run tests
python -m unittest tests.test_computation -v
python -m unittest tests.test_marginal_rates -v

# Regenerate test expected outputs after computation changes
python tests/generate_scenarios_2025.py
python tests/generate_scenarios_2024.py
python tests/generate_scenarios_2026.py
```

The entry point is `main.py` with two modes:
- **Default** (`dev_mode = False`) - runs `fill_taxes.main()` and `make_pdf_output.main()` (tax computation, PDF filling, JSON output)
- **Dev mode** (`dev_mode = True`) - first regenerates `.keys` files from `.fields` mappings for each year in `all_years`, cleans up intermediate artifacts (`key_mapping/` folder and debug PDFs), then runs the full pipeline (same as default mode). Use when adding a new form PDF, editing a `.fields` file, or adding a new tax year.

### Dev mode pipeline
1. **Key matching** (`pipeline/key_matcher.py`) - opens each blank IRS PDF, iterates over annotation widgets, and produces raw `.keys` files in `key_mapping/` mapping each annotation name to a sequential integer index and its type (`/Tx` text or `/Btn` checkbox). Also generates debug PDFs with integers filled in so you can visually identify which index corresponds to which box.
2. **Field filling** (`pipeline/fill_keys.py`) - reads the static `.fields` files from `fields_mapping/{year}/` and rewrites the `.keys` files, replacing integer indices with human-readable names:
   - `.fields` files are committed to the repo and edited directly. Each line is a positional format: a single word (e.g. `single`) names the next annotation; a multi-word line (e.g. `self first_name_initial last_name ssn`) names the next N annotations with `prefix_suffix` keys
   - `build_keys()` walks the `.fields` file and original `.keys` file in parallel via an iterator, producing a new `.keys` file where the integer index column is replaced by the human-readable name
   - `generate_keys_pdf()` produces debug PDFs in `fields_mapping/{year}/` with human-readable names overlaid for visual verification (gitignored)
   - `move_keys_to_parent()` moves the rewritten `.keys` files into `forms/{year}/` alongside the PDFs, where they are consumed at tax-fill time

### Tax computation (`pipeline/fill_taxes.py`)
Reads input data, computes taxes, outputs JSON to `output/{year}/`.

### PDF output (`pipeline/make_pdf_output.py`)
Reads `output/{year}/data.json`, fills blank PDFs using `.keys` mappings, merges into `output/{year}/forms.pdf`. Logs errors for computation keys that don't match any `.keys` entry (detects field name mismatches between computation and PDF layout).

The `all_years` list in `main.py` controls which years are processed - dev mode (key regeneration), tax computation (`fill_taxes`), and PDF output (`make_pdf_output`) all receive this same list.

## Project Structure

```
taxes1040/
|-- main.py                     # entry point
|-- marginal_rates.py           # marginal tax rate analysis (standalone)
|-- pipeline/                   # pipeline scripts
|   |-- fill_keys.py            # .fields -> .keys rewriting
|   |-- fill_taxes.py           # tax computation orchestration + JSON output
|   |-- key_matcher.py          # PDF annotation -> raw .keys extraction
|   +-- make_pdf_output.py      # .keys + data.json -> filled PDFs
|-- computation/                # tax logic
|   |-- legacy/                 # frozen monoliths (2018-2023), one per year
|   |-- forms_core_2024.py      # thin config wrapper -> forms_core_impl
|   |-- forms_core_2025.py      # thin config wrapper -> forms_core_impl (with field_maps)
|   |-- forms_core_2026.py      # final federal + NY numbers, field_maps; a few rules provisional (forms/2026/notes.md)
|   |-- forms_core_impl.py      # shared computation engine for 2024+
|   |-- forms_functions.py      # tax bracket functions + get_main_info
|   +-- form_worksheet_names.py # form key constants (k_1040, k_6251, etc.)
|-- utils/                      # infrastructure
|   |-- forms_constants.py      # PDF annotation constants, folder/extension names
|   |-- forms_utils.py          # PDF read/write via pdfrw, key file loading
|   +-- logger.py               # root logger configuration (single file: logs/taxes1040.log)
|-- tests/                      # test suite
|   |-- test_computation.py     # scenario-based tests (discovers scenarios/<year>/) + real data test
|   |-- test_marginal_rates.py  # marginal rate checks on a few scenarios
|   |-- generate_scenarios_2025.py  # generates/regenerates 2025 expected outputs
|   |-- generate_scenarios_2024.py  # 2024 subset (reuses 2025 inputs), single + MFJ
|   |-- generate_scenarios_2026.py  # 2026 subset + 2026 law-change scenarios
|   +-- scenarios/              # scenarios organized by year
|       +-- 2024/, 2025/, 2026/ # each scenario has input.json + expected JSONs
|-- forms/                      # blank PDFs + committed .keys files, by year
|-- fields_mapping/             # .fields files (positional annotation mappings), by year
|-- input_data/                 # input JSON, by year
|-- output/{year}/              # all generated output per year
|   |-- data.json               # all computed form field values (tracked)
|   |-- summary.json            # human-readable key results (tracked)
|   |-- worksheet.json          # intermediate worksheet computations (tracked)
|   |-- carryover.json          # values passed to next year (tracked)
|   |-- marginal_rates.json     # marginal tax rates by income category (tracked)
|   |-- forms.pdf               # merged PDF (gitignored)
|   +-- Federal/, ny/           # individual filled PDFs (gitignored)
+-- logs/                       # log files (gitignored)
```

## Architecture

**Pipeline flow:** `forms/{year}/` (blank PDFs) -> `key_mapping/` (raw `.keys` with integer indices) -> `fields_mapping/{year}/` (static `.fields` files rewrite `.keys` with human-readable names) -> rewritten `.keys` committed in `forms/{year}/` -> `output/{year}/` (filled PDFs + JSON)

**PDF generation happens at three stages:**
1. **Debug PDF (integer indices)** - `key_matcher.py` fills each blank PDF with sequential integers and writes it to `key_mapping/{year}/`. Used to visually identify which integer index maps to which box on the form. Gitignored.
2. **Debug PDF (human-readable names)** - `fill_keys.py:process_fields()` loads the original keys (integers), overlays the rewritten keys (human-readable names), checks all `/Btn` checkboxes, and writes a PDF to `fields_mapping/{year}/`. Used to verify the `.fields` positional mapping is correct. Gitignored.
3. **Final output PDFs** - `make_pdf_output.py:fill_pdfs()` reads the rewritten `.keys` from `forms/{year}/`, joins `annotation_name -> human_readable_name` with `forms_state[human_readable_name] -> computed_value`, and fills the blank PDF. Forms with list contents (e.g. multiple 8949 pages) produce suffixed copies (`_0`, `_1`). Then `merge_pdfs()` concatenates all individual PDFs into `output/{year}/forms.pdf`.

**Marginal rate analysis (`marginal_rates.py`):** Standalone script that measures marginal tax rates numerically from the real computation, so every rule (AMT, Form 1116 limitation, NY worksheets and recapture, 2026 OBBBA rules, Schedule 1-A, ...) is reflected without a second model. For each input category (W2 wages, short/long-term gains, qualified/ordinary dividends, interest, 1256 contracts, HSA contributions up to the remaining limit, charitable gifts, property tax, mortgage interest, foreign tax paid, 401(k) in-plan Roth conversion when the input has a `1099R`) it adds $x to the input, re-runs `forms_core_impl.fill_taxes` with `exact=True` (no rounding) and `field_maps=None` (canonical names), and splits total tax into federal (1040 line 24), NY state (IT-201 line 46) and NYC (line 58 minus school credits 69/69a). Tax is piecewise linear in x (except the slight curve of Form 8960 line 9b, a NII / AGI ratio, so rates there are segment averages): knots are found by recursive subdivision, placed at the intersection of the left/right lines, and jumps (cliffs, e.g. NY recapture) are located by bisection; the jump is measured between the left and right lines at the located knot. `_locate` measures those lines a dollar outside the interval and accepts a kink only if the total tax fits it, so two cliffs in different components a dollar apart (a Schedule 1-A step and the NYC fixed school credit) are both kept: knots within $2 are shown as one with their jumps added. Knots are labelled with the thresholds crossed on either side (brackets on ordinary taxable income, capital gain bands, SALT, AMT exemption phaseout, AMT 26%/28% and Part III bands on Form 6251 line 6, NIIT cap at net investment income, IRC 68 limitation, 2026 charitable AGI floor, NY worksheets/recapture, NYC school credits, ...) and with flips (itemizing, AMT, NIIT, Additional Medicare Tax, SALT cap, Form 1116 limit, AMT foreign tax credit limit, non-itemizer charitable cap); the scenario fixtures have no knot left labelled only "rate change". Stepped phaseouts (Schedule 1-A: a cliff every $1,000) are collapsed: three or more equal cliffs at equal spacing with the same rate in between become one segment at the averaged rate ("stepped phaseout: N steps of +$X every $1,000"). Every step is still located individually (~40 runs each), so a return in a Schedule 1-A phaseout takes far longer than one without. Years: `YEAR_CONFIGS` (2024, 2025, 2026). Outputs to `output/{year}/marginal_rates.json` and `.txt`. Runs independently of the main pipeline (a few seconds per year).

**Core computation:** Each tax year has its own `computation/forms_core_{year}.py` containing a single `fill_taxes_{year}(d)` function. Old years (2018-2023) are frozen monoliths in `computation/legacy/` - large single functions that compute every form line by line. Years 2024+ use thin config wrappers that call `computation/forms_core_impl.py` - the shared implementation - with a `CONFIG_{year}` dict specifying year-specific constants (standard deduction, AMT thresholds, bracket functions, etc.). All years use an inner `Form` class to accumulate field values into `forms_state` dict. Prior year output can be passed in for carryover values (e.g., capital loss carryover).

**Field mapping layer:** The shared computation (`forms_core_impl.py`) uses 2024 as the canonical year for field names. When PDF forms change layout between years (e.g., f1040 line 11 became 11a in 2025), the year config includes a `field_maps` dict that translates canonical names to the year's actual field names. The mapping is applied as a bulk rename after all computation is done (so cross-form reads during computation use consistent 2024 names). Only forms that changed need mapping entries; stable forms pass through untouched. See `CONFIG_2025` in `forms_core_2025.py` for an example. A `None` value in the mapping means the field was removed. A tuple value copies the field to several boxes (e.g. 2025 f1040 AGI goes to both 11a and 11b).

**Logging:** Configured once in `utils/logger.py` (root logger -> `logs/taxes1040.log`). Each module/function uses `logging.getLogger('descriptive_name')` - the logger name in the output identifies the source (e.g., `key_mapping`, `fields_mapping`, `output_pdf`, `computation`, `fill_pdf`, `load_keys`, `map_folders`).

## Adding a New Tax Year

### Phase 1: Computation

1. **Create the config wrapper** - `computation/forms_core_{year}.py`. Define `CONFIG_{year}` with updated constants (standard deduction, AMT thresholds, bracket limits, etc.) and a one-liner `fill_taxes_{year}(d)` that calls `forms_core_impl.fill_taxes(d, config=CONFIG_{year})`. Use `forms_core_2025.py` as a template.
2. **Update bracket functions** - if tax brackets changed, add `computation_{year}`, `computation_{year}_ny`, etc. to `computation/forms_functions.py`.
3. **Register the year in the pipeline** - add the new fill function to `FILL_FUNCTIONS` in `pipeline/fill_taxes.py` and import it. Add the year string to `all_years` in `main.py`.

### Phase 2: PDF Forms and Field Mapping

4. **Place blank IRS PDFs** in `forms/{year}/Federal/` (and `forms/{year}/ny/` for NY state forms).
5. **Create `.fields` files** in `fields_mapping/{year}/` for each form. Copy from the previous year and adjust for any layout changes. Each `.fields` file is positional - it maps PDF annotation widgets to human-readable field names (see existing files for the format).
6. **Run dev mode** - set `dev_mode = True` in `main.py` and run `python main.py`. This runs `key_matcher` (extracts raw `.keys` from PDFs) then `fill_keys` (rewrites `.keys` using `.fields`). Check the debug PDFs generated in `fields_mapping/{year}/` to verify field names land on the correct boxes.
7. **Add field maps if PDF layout changed** - compare the new year's `.keys` against the previous year's. Any computation field names that changed need a `field_maps` entry in the config. The computation uses 2024 as canonical field names; the mapping translates them after computation. Use `None` to drop a removed field. Only include fields that actually changed.

### Phase 3: Input Data and Validation

8. **Create input data** - `input_data/{year}/input.json` with that year's W2, 1099, 1098, etc.
9. **Run the full pipeline** - set `dev_mode = False` and run `python main.py`. This runs computation (`fill_taxes`) then PDF output (`make_pdf_output`).
10. **Check for field mismatches** - look for `output_pdf` ERROR logs in `logs/taxes1040.log`. These indicate computation keys not found in the `.keys` file, meaning either a missing `field_maps` entry or a new field needing computation logic in `forms_core_impl.py`.
11. **Inspect output** - review `output/{year}/data.json` (all form fields), `summary.json` (key figures), `worksheet.json` (intermediate calculations), and `carryover.json` (values for next year). Open `output/{year}/forms.pdf` and verify values appear in the correct boxes.

### Phase 4: Tests

12. **Create a year-specific scenario generator** - copy `tests/generate_scenarios_2025.py` to `tests/generate_scenarios_{year}.py`, update the import and `SCENARIOS_DIR` path. Scenarios live in `tests/scenarios/{year}/`.
13. **Regenerate test scenarios** - run `python tests/generate_scenarios_{year}.py` to generate expected outputs. The test runner auto-discovers year subfolders.
14. **Run tests** - `python -m unittest tests.test_computation -v` to verify all scenarios pass.
15. **Add new scenarios** if the year introduced new logic paths - add entries to `SCENARIOS` in the year's generator, regenerate, and re-run.

### Notes

- Add form name constants to `computation/form_worksheet_names.py` only if new forms are needed.
- The `trades_per_page_limit` config parameter controls how many trades fit per f8949 page (changed from 14 to 11 in 2025). Check the new year's PDF and update if needed.

## Important Caveats

- Tax tables (for taxable income under ~$100k) are not parsed; bracket-based computation is used instead
- Supports **single**, **married filing jointly**, **married filing separately**, and **head of household** (2024+ only; legacy 2018-2023 monoliths are single only), with optional **dependents** (Form 1040 dependent table, Child Tax Credit / Credit for Other Dependents on line 19, refundable Additional Child Tax Credit on line 28, NY IT-201 line 36 `$1,000` exemptions), resident. QSS is not implemented.
- Filing status: input key `filing_status` (`single` default, `married_filing_jointly`, `married_filing_separately`, or `head_of_household`). MFJ needs a `spouse` block (`first_name`, `initial`, `last_name`, `ssn`, `occupation`, `presidential_election`); spouse W2s go in the same `W2` list tagged `"Owner": "spouse"` (excluded from the primary identity check in `get_main_info`, included in all sums). Year configs keep single values at the top level and status-specific values in `filing_status_overrides`; `forms_core_impl.resolve_config()` overlays them (also used by `marginal_rates.py`). Schedule names use "First & Spouse Last" (or both full names when last names differ); the primary SSN is used on schedules.
- NY/NYC MFJ schedules are identical in 2024 and 2025 (`computation_2025_ny_mfj = computation_2024_ny_mfj` aliases in `forms_functions.py`).
- NY IT-196 (itemized deductions) has `.fields`/`.keys` mappings and PDF filling for 2024-2025. Other NY forms (IT-201, IT-2) are "enhanced" PDFs that can't be filled directly; the code computes NY values for JSON output only
- Intermediate artifacts are gitignored: `key_mapping/` (raw `.keys` with integer indices, regenerated from blank PDFs each dev run) and debug PDFs in `fields_mapping/`. The final `.keys` with human-readable names live in `forms/{year}/` and are committed.
- The field mapping layer only handles renamed fields. New fields requiring new computation logic need code additions to `forms_core_impl.py`.
- Form 6251: line 1 is f1040 line 11 - line 14 (2025+ split into 1a = line 14 - Schedule 1-A line 37 senior deduction and 1b = line 11 - 1a, `form_6251_line_1_split`); line 2a adds back Schedule A line 7 when itemizing, otherwise the standard deduction (f1040 line 12). Lines 2b-2t and 3 (other AMT preference items: ISO spread `iso_spread`/`2i`, private activity bond interest `private_activity_bond_interest`/`2g`, depreciation `depreciation`/`2l`, `other`/`3`, etc.) are fed from the optional `amt_adjustments` dict. Part II handles exemption phaseout and Part III applies preferential capital gain rates when qualified dividends or Schedule D gains are present. Line 10 = f1040 line 16 + Schedule 2 line 1z - Schedule 3 line 1 (foreign tax credit); line 8 (AMT foreign tax credit) uses the simplified limitation election (regular Form 1116 line 17 / AMTI x line 7, capped at foreign taxes). AMT goes to Schedule 2 line 2. The 1040 instructions' ShouldFill6251 screening worksheet only exists through 2024 (`should_fill_6251_worksheet`); from 2025 Form 6251 is always computed. Per Who Must File, Form 6251 is kept only when line 11 (AMT) is positive.
- NY IT-196 line 46/47: implements Worksheets 3 and 4 (itemized deduction adjustment for NYAGI `ny_itemized_adjustment_start` ($100k single, $200k MFJ) to $1M) and the high-income rules (50% of charitable gifts for NYAGI $1M-$10M, 25% for >$10M per IT-196 line 47 instructions referencing IT-196 line 19). The `ny_itemized_deduction_threshold` config controls the line 40/41 overall limit threshold.
- Form 6781: supports both `Contract1256` (individual contracts) and `Realized1256`/`Unrealized1256` (aggregate broker amounts) in 1099 input. The 40/60 split (lines 8/9) flows directly to Schedule D lines 4 (short-term) and 11 (long-term), bypassing Form 8949. When only 1256 contracts exist (no regular trades), Form 8949 is omitted.
- Schedule D is filed for any 1099 (`schedule_d_filed = has_1099` in `forms_core_impl`); the QDCG worksheet line 3 and Form 6251 Part III read it from there, not from the `scheduleD` input flag, which only the legacy 2018-2023 modules still read. Form 1040 line 7's "Schedule D not required" box (2024 `7_n`) stays unchecked: capital gain distributions always go through Schedule D here.
- 1099 input: `InterestBondsObligations` (US government bond interest) flows to federal Schedule B and is subtracted on NY IT-201 line 28. `Interest` and `InterestBondsObligations` are separate amounts (Box 1 and Box 3 on 1099-INT).
- Charitable contributions: Schedule A line 11 (cash), line 12 (non-cash: `Charitable` entry with `"Type": "non_cash"`), and line 13 (carryover: `charitable_carryover` or `prior_year.charitable_carryover`) are implemented and summed into line 14. NY IT-196 lines 16-18 mirror federal lines 11-13. Non-cash gifts are excluded from the 2026+ non-itemizer deduction.
- Mortgage interest: the MortgageInterestDeductionWorksheet (IRS Pub 936) prorates interest when the mortgage balance exceeds `mortgage_limit` (federal, $750k TCJA). NY IT-196 line 10 uses `ny_mortgage_limit` ($1M pre-TCJA) separately. The worksheet also has a $1M pre-TCJA grandfathered debt ceiling (line 3) which is hardcoded since it is part of the IRS worksheet structure.
- Form 1116: computes the foreign tax credit limitation for passive category income, including the qualified dividend / capital gain rate-differential adjustment (`0.5405` on 20% tier, `0.4054` on 15% tier, and Worksheet for Line 18 worldwide adjustment) whenever the Adjustment Exception (foreign QDCG < $20,000 AND QDCG line 5 <= 24% bracket ceiling) does not apply, plus Schedule B (Form 1116) FIFO carryover tracking (line 10, 10-year expiration, `foreign_tax_carryovers` buckets saved in `carryover.json` and `ScheduleBForm1116` worksheet).
- State and local income tax deduction (Schedule A line 5a, IT-196 line 5): withholding plus the `EstimatedIncomeTax` `State` payments whose `Date` (`YYYY/MM/DD` or `YYYY-MM-DD`) is in the tax year. The January payment still counts on IT-201 line 75 but is deducted the year it is paid: list it the next year in `PriorYearStateTaxPaid` (`[{"Date", "Amount"}]`), with any balance paid with last year's NY return. Those are deducted but are not payments of this year's NY tax.
- State tax refund: `1099G` entry `StateRefund` (box 2). The refund worksheet limits it to last year's benefit, using `prior_year` `itemized_deductions` (0 with the standard deduction), `standard_deduction`, `salt_paid` (Schedule A 5d), `salt_deduction` (5e), all saved in `carryover.json`; it raises an error if they are missing. Flows to Schedule 1 line 1, IT-201 lines 4 and 25, and is removed on Form 6251 line 2b. Assumes income tax rather than sales tax was deducted.
- ESPP / stock compensation: trade key `OrdinaryIncome` is the part of the sale taxed as pay, when the reported `Cost` leaves it out. It goes to 1040 line 1h (unless `OrdinaryIncomeOnW2` is true) and is a negative Form 8949 adjustment with code B. The split itself (Form 3922 prices) is not computed.
- Covered trades (box A/D) go directly to Schedule D line 1a/8a; those with an adjustment (wash sale or `OrdinaryIncome`) go on Form 8949 and line 1b/8b.
- Standard deduction: `birth_date` (before `senior_birth_cutoff`) and `blind`, also in `spouse`, each add `additional_standard_deduction`. Being claimed as a dependent (1040 line 12a) is not supported.
- Form 2210 Part I: `RequiredAnnualPayment` worksheet, only when withholding is below the required annual payment (90% of the tax, or 100%/110% of `prior_year.total_tax`). The penalty is not computed; the IRS figures it when line 38 is blank.
- Prior-year carryovers: `pipeline/fill_taxes.py` chains each year's carryover into the next year's `prior_year`, unless `input.json` has its own `prior_year` block, which replaces the chained one entirely. For foreign tax, use `foreign_tax_carryovers` (`[{"Year", "Amount"}]`); a single `foreign_tax_credit_carryforward` amount is treated as all from the previous year.
- Merge conflicts in `output/{year}/`: these files are generated, so do not pick a side or merge by hand. Resolve code and `input_data/` first, then run `python -m pipeline.fill_taxes` (2023-2026, JSON only; `main.py` skips 2026) and `python marginal_rates.py --year {year}` for each year whose `marginal_rates.*` conflicted, then run the tests.
- Form 8889: HSA deduction. Input keys: `health_savings_account` (bool), `health_savings_account_contributions`, `health_savings_account_employer_contributions`, `health_savings_account_distributions`, `health_savings_account_coverage` (`self` default or `family`). Max contribution is `hsa_max_contribution` in config ($4,300 self-only for 2025) or `hsa_max_contribution_family` ($8,550 for 2025); a family limit split between spouses is not supported. Deduction flows to Schedule 1 line 13 -> 1040 line 10; taxable distributions (line 16) and Part III testing-period income (line 20) flow to Schedule 1 line 8f -> 1040 line 8. Line 15 comes from `health_savings_account_qualified_medical_expenses` (defaults to all distributions, i.e. nothing taxable). Line 17b (20% additional tax -> Schedule 2 line 17c) applies unless `health_savings_account_distribution_exception` is true (age 65+/disabled/death, all-or-nothing; checks box 17a). Part III: `health_savings_account_last_month_rule_income` (line 18) and `health_savings_account_funding_distribution_income` (line 19), 10% tax on line 21 -> Schedule 2 line 17d unless `health_savings_account_testing_period_exception`; one Part III per return (separate spouse Part IIIs not supported). Blank PDF + `.fields`/`.keys` exist for 2024-2025. Excess contributions (6% tax) belong on Form 5329, not implemented.
- NY IT-201 federal-income lines: line 16 (other income) = 1040 line 8 (Schedule 1 additional income) and line 18 (federal adjustments) = 1040 line 10, so line 19 matches federal AGI and HSA deductions/distributions reach NYAGI.
- Form 8960: computes Net Investment Income Tax (NIIT) at 3.8% on the lesser of net investment income (interest + dividends + capital gains) or MAGI - `niit_threshold` ($200k single, $250k MFJ). Flows to Schedule 2 line 12. Skipped when NIIT is zero. The threshold is not inflation-indexed. Form 8959 uses `additional_medicare_threshold` ($200k single, $250k MFJ). Line 9b allocates the state and local income tax deducted on Schedule A (after the SALT cap) by NII / AGI. Passive activity income, annuities, and Part II lines 9a (investment interest) and 9c (misc expenses) are not implemented.
- Schedule 1-A (2025-2028, `schedule_1a` config, `.fields`/`.keys` for 2025): follows the form line by line into 1040 line 13b. Inputs (optional): `qualified_tips` (line 4c), `qualified_tips_business` (line 5), `qualified_overtime` (14a), `qualified_overtime_1099` (14b), `vehicle_loans` list of `{VIN, Interest, DeductedOnBusinessSchedule}` (line 22, two rows), `birth_date` and `spouse.birth_date` (`YYYY-MM-DD`, senior deduction when before `senior_birth_cutoff`). MAGI = AGI (Puerto Rico / Form 2555 / Form 4563 exclusions not supported). Valid SSNs, tipped-occupation and vehicle eligibility are assumed. The senior deduction stays allowed for AMT (Form 6251 line 1a); the other Schedule 1-A deductions are added back.
- Form 1099-R & Form 8606: input list `1099R`, each entry `GrossDistribution` (box 1), `TaxableAmount` (box 2a), `DistributionCode` (box 7), `IRA` (box 7 IRA/SEP/SIMPLE, default false), `RothConversion` (bool, Form 8606 Part II), optional `Federal_tax`/`State_tax`/`Local_tax` (boxes 4, 14, 17), `Payer`, `Owner`. When Form 8606 inputs (`ira_nondeductible_contributions`, `ira_prior_basis` / `prior_year.ira_basis`, `ira_year_end_value`, or an IRA `RothConversion`) are present, Form 8606 Parts I & II compute the pro-rata nontaxable ratio, taxable IRA distributions/conversions (1040 line 4b), and remaining basis (`carryover.ira_basis`). NY IT-201 line 29 excludes up to `$20,000` per eligible spouse age 59 1/2+ (`birth_date <= "{year-59}-06-30"`).
- Form 1099-G: input list `1099G`, each entry `Unemployment` (box 1), optional `Federal_tax` (box 4, 1040 line 25b) and `State_tax` (box 11, joins state withholding), `Payer`, `Owner`. Unemployment goes to Schedule 1 line 7 (2025+ `7_value` via `field_maps`) -> 1040 line 8, and to IT-201 line 14 (line 16 is 1040 line 8 minus it). Repaid unemployment is not handled.
- Excess social security withholding (Schedule 3 line 11 -> line 15 -> 1040 line 31): figured per person (W2 `Owner`), each employer's withholding (W2 `Company`) capped at `social_security_max_withholding` (6.2% of the wage base) before summing, since one employer's over-withholding must be refunded by that employer. Schedule 3 is built when there is foreign tax or excess social security. Tier 1 RRTA is not handled.
- `make_pdf_output` filters out `custom_missing_*` keys from `data.json` with a warning log before PDF filling. These are computation-only flags that have no corresponding `.keys` entry (none are produced today).
- `make_pdf_output` logs an error and skips when a computed form has no .keys file, rather than crashing.
- Config `exact=True` (only used by `marginal_rates.py`) turns off rounding in the computation: whole dollars in `push_to_dict` and the form-specified decimals (Form 1116 fractions, NY worksheet and recapture phase-in fractions via `exact` on the `computation_*_ny_recapture` functions). Normal runs are unchanged.
- Widgets that share an annotation name (Form 1116 income category boxes a-g, Form 1040 HoH/QSS filing status) are told apart by `utils.forms_utils.iter_widgets`, which suffixes repeats with `#2`, `#3`, ... in page order; `key_matcher` and `fill_pdf_from_keys` both use it, so `.keys` and filling stay aligned.
- 2026 (see `forms/2026/notes.md`): federal numbers (Rev. Proc. 2025-32 / 2025-19), NYS/NYC rate schedules, recapture worksheets, standard deductions, and NYC school credits (IT-2105-I 2026), and NY IT-196 thresholds ($349,750 / $419,700 / $384,750 / $209,850) + 0.5% charitable floor (IT-196 / IT-196-I 2026) are in. Final 2026 PDFs for Form 1040, Schedules 1/1-A/2/3/B/D, Forms 1116/6251/6781/8889/8959/8960, and NY IT-196 are in `forms/2026/`; `2026` is in `FILL_FUNCTIONS`, `marginal_rates.py` `YEAR_CONFIGS`, `pipeline/fill_taxes.py`, and the tests, but not yet in `main.py` `all_years` until final Schedule A / Form 8949 / NY IT-201 PDFs and `.keys` are mapped. The 2026 rules are gated by config keys whose defaults reproduce 2024-2025: `amt_phaseout_rate` (0.50 in 2026), `charitable_nonitemizer_limit` (Form 1040 line 12f; DAFs excluded; confirmed allowed for AMT on final 2026 Form 6251), `charitable_agi_floor_rate` & `ny_charitable_agi_floor_rate` (0.5% AGI floor on Schedule A line 15 and NY IT-196 lines 18a-19), and `itemized_limitation_rate` (5.4% per draft 2026 Schedule A Line 18 worksheet line 8; `itemized_limitation_adjustment` on Form 6251 remains provisional until final `i6251.pdf`).
