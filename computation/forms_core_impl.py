from itertools import islice
from computation.forms_functions import get_main_info
from computation.form_worksheet_names import *
import logging
logger = logging.getLogger('computation')


def _remap_dict(d, field_map):
    """Rename keys: a str renames, None drops, a tuple copies the value to several fields."""
    result = {}
    for key, value in d.items():
        if key not in field_map:
            result[key] = value
            continue
        new_key = field_map[key]
        if isinstance(new_key, tuple):
            for each_key in new_key:
                result[each_key] = value
        elif new_key is not None:
            result[new_key] = value
    return result


def apply_field_maps(forms_state, field_maps):
    for form_key, field_map in field_maps.items():
        if form_key not in forms_state:
            continue
        form_data = forms_state[form_key]
        if isinstance(form_data, list):
            forms_state[form_key] = [_remap_dict(page, field_map) for page in form_data]
        elif isinstance(form_data, dict):
            forms_state[form_key] = _remap_dict(form_data, field_map)


FILING_STATUSES = ('single', 'married_filing_jointly', 'married_filing_separately', 'head_of_household')
FILING_STATUS_BOXES = {
    'single': 'single',
    'married_filing_jointly': 'married_filling_jointly',
    'married_filing_separately': 'married_filling_separately',
    'head_of_household': 'head_of_household',
}


def resolve_config(config, filing_status):
    """Overlay the filing-status-specific values on top of the (single) defaults."""
    if filing_status not in FILING_STATUSES:
        raise ValueError(f"Unsupported filing status {filing_status!r} - expected one of {FILING_STATUSES}")
    overrides = config.get('filing_status_overrides', {}).get(filing_status, {})
    return config | overrides


def get_filing_status(d):
    return d.get('filing_status', 'single')


AMT_ADJUSTMENT_ALIASES = {
    'tax_refund': '2b',
    'investment_interest': '2c',
    'depletion': '2d',
    'net_operating_loss': '2e',
    'amt_net_operating_loss': '2f',
    'private_activity_bond_interest': '2g',
    'qsbs': '2h',
    'iso_spread': '2i',
    'estates_and_trusts': '2j',
    'disposition_of_property': '2k',
    'depreciation': '2l',
    'passive_activities': '2m',
    'loss_limitations': '2n',
    'circulation_costs': '2o',
    'long_term_contracts': '2p',
    'mining_costs': '2q',
    'research_and_experimental': '2r',
    'installment_sales': '2s',
    'intangible_drilling_costs': '2t',
    'other': '3',
}
AMT_ADJUSTMENT_LINES = {f'2{c}' for c in 'bcdefghijklmnopqrst'} | {'3'}


def _parse_amt_adjustments(d):
    """Normalize input d['amt_adjustments'] (line keys like '2i' or aliases like 'iso_spread') -> {line: amount}."""
    raw = d.get('amt_adjustments', {})
    result = {}
    for key, value in raw.items():
        if not value:
            continue
        line = AMT_ADJUSTMENT_ALIASES.get(key, key)
        if line in AMT_ADJUSTMENT_LINES:
            result[line] = result.get(line, 0) + value
        else:
            logger.warning("Unknown Form 6251 amt_adjustments key %r ignored", key)
    return result


def _load_foreign_tax_carryovers(d, year):
    """Return unexpired (<=10 years) prior-year FTC carryover buckets [{Year, Amount}]."""
    tax_year = int(year)
    prior_year = d.get('prior_year') or {}
    buckets = prior_year.get('foreign_tax_carryovers')
    if buckets is not None:
        return [
            {'Year': int(b['Year']), 'Amount': b['Amount']}
            for b in sorted(buckets, key=lambda item: int(item['Year']))
            if b.get('Amount', 0) > 0 and 0 < tax_year - int(b['Year']) <= 10
        ]
    scalar = d.get('foreign_tax_credit_carryover', prior_year.get('foreign_tax_credit_carryforward', 0))
    if scalar > 0:
        return [{'Year': tax_year - 1, 'Amount': scalar}]
    return []


def extract_carryover(forms_state):
    """Extract carryover values from a year's forms_state (for bridging legacy years)."""
    return {
        'taxable_income': forms_state[k_1040].get('15', 0),
        'schedule_d_net_short_term': forms_state.get(k_1040sd, {}).get('7', 0),
        'schedule_d_net_long_term': forms_state.get(k_1040sd, {}).get('15', 0),
        'schedule_d_loss_deduction': forms_state.get(k_1040sd, {}).get('21', 0),
    }


def fill_taxes(d, config):
    """Shared tax computation logic parameterized by year-specific constants.

    config keys:
        year, computation, computation_ny, computation_ny_recapture, computation_nyc,
        standard_deduction, amt_exemption, amt_28pct_threshold, amt_28pct_excess,
        qualified_div_0pct, qualified_div_20pct,
        should_fill_6251_exemption, should_fill_6251_phaseout (also the Form 6251 phaseout start),
        should_fill_6251_worksheet, should_fill_6251_28pct (2024 only: 1040 AMT screening worksheet),
        filing_status_overrides: {filing_status: {key: value}} - replaces the single defaults

    d may contain 'prior_year' dict with keys:
        taxable_income, schedule_d_net_short_term, schedule_d_net_long_term, schedule_d_loss_deduction

    d['filing_status'] is 'single' (default) or 'married_filing_jointly'.
    For MFJ, d['spouse'] holds first_name, initial, last_name, ssn, occupation, presidential_election.
    """
    filing_status = get_filing_status(d)
    married_filing_jointly = filing_status == 'married_filing_jointly'
    config = resolve_config(config, filing_status)
    # exact=True skips rounding to whole dollars / form-specified decimals (used by marginal_rates.py,
    # which measures slopes and needs the unrounded piecewise-linear tax)
    exact = config.get('exact', False)

    def rounded(value, digits=None):
        return value if exact else round(value, digits)
    spouse = d.get('spouse', {}) if married_filing_jointly else {}
    if married_filing_jointly and not spouse:
        logger.error("married_filing_jointly requires a 'spouse' block in the input")

    computation = config['computation']
    computation_ny = config['computation_ny']
    computation_ny_recapture = config['computation_ny_recapture']
    computation_nyc = config['computation_nyc']
    year = config['year']

    prior_year = d.get('prior_year')

    main_info = get_main_info(d)
    wages = sum(w['Wages'] for w in d['W2'])
    federal_tax = sum(w['Federal_tax'] for w in d['W2'])
    social_security_tax = sum(w['SocialSecurity_tax'] for w in d['W2'])
    medicare_tax = sum(w['Medicare_tax'] for w in d['W2'])
    medicare_wages = sum(w['Medicare_wages'] for w in d['W2'])
    state_tax = sum(w['State_tax'] for w in d['W2'])
    local_tax = sum(w['Local_tax'] for w in d['W2'])

    # Form 1099-R entries: GrossDistribution (box 1), TaxableAmount (box 2a), Federal_tax / State_tax / Local_tax
    # (boxes 4, 14, 17), DistributionCode (box 7), IRA (box 7 IRA/SEP/SIMPLE checked), RothConversion (bool), Payer, Owner.
    retirement_distributions = d.get('1099R', [])
    retirement_federal_tax = sum(r.get('Federal_tax', 0) for r in retirement_distributions)
    state_tax += sum(r.get('State_tax', 0) for r in retirement_distributions)
    local_tax += sum(r.get('Local_tax', 0) for r in retirement_distributions)

    # Form 8606 (Nondeductible IRAs: basis tracking and pro-rata rule for distributions / Roth conversions)
    ira_nondeductible_contributions = d.get('ira_nondeductible_contributions', 0)
    ira_prior_basis = d.get('ira_prior_basis', (prior_year or {}).get('ira_basis', 0))
    ira_contributions_next_year = d.get('ira_contributions_next_year', 0)
    ira_year_end_value = d.get('ira_year_end_value', 0)
    has_form_8606 = (
        ira_nondeductible_contributions > 0
        or ira_prior_basis > 0
        or ira_year_end_value > 0
        or any(r.get('IRA', False) and r.get('RothConversion', False) for r in retirement_distributions)
    )
    if not has_form_8606 and any(r.get('IRA', False) for r in retirement_distributions):
        logger.warning("1099-R from an IRA without Form 8606 inputs: box 2a taxable amount used as reported")

    # Form 1099-G entries: Unemployment (box 1), Federal_tax (box 4), State_tax (box 11), Payer, Owner
    government_payments = d.get('1099G', [])
    unemployment = sum(g.get('Unemployment', 0) for g in government_payments)
    government_federal_tax = sum(g.get('Federal_tax', 0) for g in government_payments)
    state_tax += sum(g.get('State_tax', 0) for g in government_payments)

    # State and local income taxes paid during the year (Schedule A line 5a, IT-196 line 5): withholding plus the
    # estimated payments made by December 31 (the January one is deducted the year it is paid)
    # PriorYearStateTaxPaid: last year's NY tax paid this year (January estimated payment, balance due with the return),
    # deductible this year but not a payment of this year's NY tax (IT-201 line 75)
    state_local_income_tax_paid = state_tax + local_tax + sum(
        payment["Amount"]
        for payment in d.get("EstimatedIncomeTax", {}).get("State", []) + d.get("PriorYearStateTaxPaid", [])
        if payment["Date"][:4] == str(year)  # YYYY/MM/DD, or YYYY-MM-DD (do-my-taxes exports)
    )

    def taxable_state_refund():
        """State and Local Income Tax Refund Worksheet (Schedule 1 line 1): the refund (1099-G box 2) is taxable up to
        the benefit last year's deduction gave. The income tax rather than sales tax deduction is assumed."""
        refund = sum(g.get('StateRefund', 0) for g in government_payments)
        if refund == 0:
            return 0
        benefit_keys = ('itemized_deductions', 'standard_deduction', 'salt_paid', 'salt_deduction')
        missing = [key for key in benefit_keys if key not in (prior_year or {})]
        if missing:
            raise ValueError(f"1099-G StateRefund needs {', '.join(missing)} in prior_year")
        if prior_year['itemized_deductions'] == 0:
            return 0  # standard deduction last year: no benefit from the state tax
        above_cap = max(0, prior_year['salt_paid'] - prior_year['salt_deduction'])
        return max(0, min(refund - above_cap, prior_year['itemized_deductions'] - prior_year['standard_deduction']))

    state_refund_taxable = taxable_state_refund()

    # Pay included in stock sales (ESPP discount): trade key OrdinaryIncome, on Form 1040 line 1h unless a W-2 already
    # reports it (OrdinaryIncomeOnW2). It raises the basis on Form 8949 (code B) either way.
    trade_ordinary_income = sum(
        t.get('OrdinaryIncome', 0) for i in d.get('1099', []) for t in i.get('Trades', [])
        if not t.get('OrdinaryIncomeOnW2', False)
    )

    def trade_adjustment(trade):
        """Form 8949 columns (f) and (g): wash sale (W) and ordinary income missing from the reported basis (B)."""
        wash_sale = trade.get('WashSaleValue', 0)
        ordinary_income = trade.get('OrdinaryIncome', 0)
        if ordinary_income == 0:
            return trade.get('WashSaleCode', ''), wash_sale
        return ('BW' if wash_sale else 'B'), wash_sale - ordinary_income

    def excess_social_security_withheld():
        """Schedule 3 line 11, figured separately for each spouse (W2 'Owner').
        Withholding above the yearly max by a single employer isn't claimable (the employer must refund it),
        so each employer's withholding is capped at the max before adding across employers."""
        max_withholding = config['social_security_max_withholding']
        withheld = {}  # owner -> employer -> social security tax withheld
        for w2 in d['W2']:
            employers = withheld.setdefault(w2.get('Owner', 'self'), {})
            employers[w2.get('Company', '')] = employers.get(w2.get('Company', ''), 0) + w2['SocialSecurity_tax']
        excess = 0
        for owner, employers in withheld.items():
            claimable = sum(min(amount, max_withholding) for amount in employers.values())
            owner_excess = max(0, claimable - max_withholding)
            if owner_excess > 0:
                summary_info[f"{k_1040s3} 11 Excess social security tax withheld ({owner})"] = round(owner_excess, 2)
            excess += owner_excess
        return excess

    has_1099 = '1099' in d
    # Schedule D is built for any 1099 (Form1040.build); derived here rather than read from a `scheduleD`
    # input flag, which could disagree with the forms actually built
    schedule_d_filed = has_1099
    dividends_qualified = None
    additional_income = unemployment > 0 or state_refund_taxable > 0  # Schedule 1 Part I
    # input keys: health_savings_account (bool), health_savings_account_contributions,
    # health_savings_account_employer_contributions, health_savings_account_distributions
    health_savings_account = d.get('health_savings_account', False)
    capital_gains = None
    contract1256 = None
    foreign_tax = 0
    ftc_carryover_buckets = _load_foreign_tax_carryovers(d, year)
    foreign_tax_carryover = sum(b['Amount'] for b in ftc_carryover_buckets)
    remaining_ftc_carryovers = list(ftc_carryover_buckets)

    if has_1099:
        sum_trades = dict(
            SHORT=dict(
                A=dict(Proceeds=0, Cost=0, Adjustment=0, Gain=0),
                A_adjusted=dict(Proceeds=0, Cost=0, Adjustment=0, Gain=0),  # on Form 8949 -> line 1b, not 1a
                B=dict(Proceeds=0, Cost=0, Adjustment=0, Gain=0),
                C=dict(Proceeds=0, Cost=0, Adjustment=0, Gain=0),
            ),
            LONG=dict(
                D=dict(Proceeds=0, Cost=0, Adjustment=0, Gain=0),
                D_adjusted=dict(Proceeds=0, Cost=0, Adjustment=0, Gain=0),  # on Form 8949 -> line 8b, not 8a
                E=dict(Proceeds=0, Cost=0, Adjustment=0, Gain=0),
                F=dict(Proceeds=0, Cost=0, Adjustment=0, Gain=0),
            ),
        )  # from 8949 to fill 1040sd
        foreign_tax = sum(i.get('Foreign Tax Paid', 0) for i in d['1099'])

    # additional standard deduction for each person age 65+ and each blind person (birth_date, blind)
    standard_deduction_boxes = {
        f'{who}_{box}': True
        for who, person in [('self', d)] + ([('spouse', spouse)] if married_filing_jointly else [])
        for box, checked in [
            ('born_before', person.get('birth_date', '9999-12-31') < config['senior_birth_cutoff']),
            ('blind', person.get('blind', False)),
        ] if checked
    }
    standard_deduction = config['standard_deduction'] \
        + len(standard_deduction_boxes) * config['additional_standard_deduction']
    qualified_business_deduction = 0
    health_savings_account_max_contribution = config.get('hsa_max_contribution', 0)
    # 2026+ (OBBBA) settings; the defaults reproduce the 2024-2025 rules
    amt_phaseout_rate = config.get('amt_phaseout_rate', 0.25)
    charitable_nonitemizer_limit = config.get('charitable_nonitemizer_limit', 0)
    charitable_agi_floor_rate = config.get('charitable_agi_floor_rate', 0)
    ny_charitable_agi_floor_rate = config.get('ny_charitable_agi_floor_rate', 0)
    itemized_limitation_rate = config.get('itemized_limitation_rate', 0)

    forms_state = {}  # mapping name of forms with content
    worksheets = {}  # worksheets need not be printed
    summary_info = {}  # fields with custom labels

    def itemized_limitation_reduction():
        """IRC 68 reduction applied to Schedule A line 17 (0 when not itemizing or before 2026)."""
        if k_1040sa not in forms_state or w_itemized_limitation not in worksheets:
            return 0
        return worksheets[w_itemized_limitation][6]

    excess_social_security = excess_social_security_withheld()

    def first_name_initial(first_name, initial):
        return f"{first_name} {initial}" if initial else first_name

    def return_names():
        """'Name(s) shown on return' for schedules: 'John & Jane Doe' or 'John Doe & Jane Smith' when MFJ."""
        self_first = forms_state[k_1040]['self_first_name_initial']
        self_last = forms_state[k_1040]['self_last_name']
        if not married_filing_jointly:
            return f"{self_first} {self_last}"
        spouse_first = forms_state[k_1040]['spouse_first_name_initial']
        spouse_last = forms_state[k_1040]['spouse_last_name']
        if spouse_last == self_last:
            return f"{self_first} & {spouse_first} {self_last}"
        return f"{self_first} {self_last} & {spouse_first} {spouse_last}"

    class Form:
        def __init__(self, key, get_existing=False):
            self.key = key
            if not get_existing:
                self.d = {}
                forms_state[self.key] = self.d
            else:
                self.d = forms_state[self.key]

        def push_to_dict(self, key, value, round_i=0):
            if value != 0:
                self.d[key] = rounded(value, round_i)

        def push_name_ssn(self, prefix="", suffix=""):
            self.d[prefix + 'name' + suffix] = return_names()
            self.d[prefix + 'ssn' + suffix] = main_info['ssn']

        def push_sum(self, key, it):
            self.d[key] = sum(self.d.get(k, 0) for k in it)

        def revert_sign(self, key):
            if key in self.d:
                self.d[key] = -self.d[key]

        def build(self):
            raise NotImplementedError()

    raw_dependents = d.get('dependents')
    dependents = raw_dependents if isinstance(raw_dependents, list) else []

    def is_qualifying_child(dep):
        if 'child_tax_credit' in dep:
            return bool(dep['child_tax_credit'])
        birth = dep.get('birth_date', '')
        return bool(birth) and birth > f"{int(year) - 17}-12-31"

    class Form1040(Form):
        def __init__(self):
            Form.__init__(self, k_1040)

        def build(self):
            filing_status_box = FILING_STATUS_BOXES[filing_status]
            self.d.update({
                filing_status_box: True,
                'self_first_name_initial': first_name_initial(main_info['first_name'], main_info['initial']),
                'self_last_name': main_info['last_name'],
                'self_ssn': main_info['ssn'],
                'address': main_info['address_street_and_number'],
                'apt': main_info['address_apt'],
                'city': main_info['address_city'],
                'state': main_info['address_state'],
                'zip': main_info['address_zip'],
                # 'full_year_health_coverage_or_exempt': d['full_year_health_coverage_or_exempt'],
                'presidential_election_self': d['presidential_election_self'],
                'self_occupation': d['occupation'],
                'phone': d['phone'],
                'email': d['email'],
            })
            if married_filing_jointly:
                self.d.update({
                    'spouse_first_name_initial': first_name_initial(spouse.get('first_name', ''),
                                                                    spouse.get('initial', '')),
                    'spouse_last_name': spouse.get('last_name', ''),
                    'spouse_ssn': spouse.get('ssn', ''),
                    'presidential_election_spouse': spouse.get('presidential_election', False),
                    'spouse_occupation': spouse.get('occupation', ''),
                })
            summary_info[f"{self.key} Filing status"] = filing_status
            self.d.update(standard_deduction_boxes)

            if d.get('virtual_currency', False):
                self.push_to_dict('virtual_currency_y', True)
                self.push_to_dict('virtual_currency_n', False)
            else:
                self.push_to_dict('virtual_currency_y', False)
                self.push_to_dict('virtual_currency_n', True)

            if dependents:
                if len(dependents) > 4:
                    self.d['more_than_four_dependents'] = True
                split_dep_name = config.get('form_1040_split_dependent_name', False)
                for idx, dep in enumerate(dependents[:4], 1):
                    is_ctc = is_qualifying_child(dep)
                    if split_dep_name:
                        self.d[f'first_{idx}'] = dep.get('first_name', '')
                        self.d[f'last_{idx}'] = dep.get('last_name', '')
                        self.d[f'ssn_{idx}'] = dep.get('ssn', '')
                        self.d[f'relationship_{idx}'] = dep.get('relationship', '')
                        self.d[f'child_tax_credit_{idx}'] = is_ctc
                        self.d[f'credit_other_dependents_{idx}'] = not is_ctc
                    else:
                        full_name = f"{dep.get('first_name', '')} {dep.get('last_name', '')}".strip()
                        self.d[f'dependent_{idx}_first_last'] = full_name
                        self.d[f'dependent_{idx}_ssn'] = dep.get('ssn', '')
                        self.d[f'dependent_{idx}_relationship'] = dep.get('relationship', '')
                        self.d[f'dependent_{idx}_child_tax_credit'] = is_ctc
                        self.d[f'dependent_{idx}_credit_for_other_dependent'] = not is_ctc
                summary_info[f"{self.key} Dependents"] = len(dependents)

            self.push_to_dict('1_a', wages)
            if trade_ordinary_income:
                self.d['1_h_type'] = 'ESPP'
                self.push_to_dict('1_h', trade_ordinary_income)
                summary_info[f"{self.key} 1h Ordinary income from stock sales (ESPP)"] = self.d['1_h']
            self.push_sum('1_z', [
                '1_a', '1_b', '1_c', '1_d', '1_e', '1_f', '1_g', '1_h',
                # '1_i' not i
            ])

            if has_1099:
                Form1040sb().build()

                if forms_state[k_1040sb].get('4_value', 0) == 0 \
                        and forms_state[k_1040sb].get('6_value', 0) == 0 \
                        and 'foreign_account' not in d:
                    del forms_state[k_1040sb]

                nonlocal dividends_qualified
                dividends_qualified = sum(i.get('Qualified Dividends', 0) for i in d['1099'])
                self.push_to_dict('3_a', dividends_qualified)

                nonlocal capital_gains
                capital_gains = sum(i.get('Capital Gain Distributions', 0) for i in d['1099'])

                nonlocal contract1256
                contract1256 = any(
                    i.get('Contract1256', False)
                    or 'Realized1256' in i or 'Unrealized1256' in i
                    for i in d['1099']
                )

                # for Box A, without corrections skip 8949
                if contract1256:
                    Form6781().build()
                Form8949().build()  # build 8949 first
                Form1040sd().build()

            # "Schedule D not required" box: only for capital gain distributions reported directly on line 7;
            # here they always go through Schedule D, and without gains line 7 is simply blank
            self.d["7_n"] = False

            # lines 4a/4b: IRA distributions (using Form 8606 pro-rata rule when applicable);
            # lines 5a/5b: pensions and annuities (401(k), 403(b), 457(b), including in-plan Roth rollovers)
            if has_form_8606:
                Form8606().build()
            for line, ira in (('4', True), ('5', False)):
                entries = [r for r in retirement_distributions if r.get('IRA', False) == ira]
                self.push_to_dict(f'{line}_a', sum(r['GrossDistribution'] for r in entries))
                if ira and has_form_8606:
                    taxable_ira = forms_state[k_8606].get('15_c', 0) + forms_state[k_8606].get('18', 0)
                    self.push_to_dict('4_b', taxable_ira)
                else:
                    self.push_to_dict(f'{line}_b', sum(r['TaxableAmount'] for r in entries))
                # box 1 on line 4c/5c: rollover (code G direct rollover, H designated Roth account to Roth IRA)
                if any(set(r.get('DistributionCode', '')) & set('GH') for r in entries):
                    self.d[f'{line}_c1'] = True
            if '4_b' in self.d:
                summary_info[f"{self.key} 4b Taxable IRA distributions"] = self.d['4_b']
            if '5_b' in self.d:
                summary_info[f"{self.key} 5b Taxable pensions and annuities"] = self.d['5_b']

            if health_savings_account or additional_income:
                # fill 8889 and schedule 1
                Form8889().build()
                Form1040s1().build()
                self.push_to_dict('8', forms_state[k_1040s1].get('10', 0))
                self.push_to_dict('10', forms_state[k_1040s1].get('26', 0))
                if forms_state[k_1040s1].get('10', 0) == 0 \
                        and forms_state[k_1040s1].get('26', 0) == 0:
                    del forms_state[k_1040s1]

            self.push_sum('9', ['1_z', '2_b', '3_b', '4_b', '5_b', '6_b', '7_value', '8'])  # total income
            summary_info[f"{self.key} 9 Total income"] = self.d['9']

            self.push_to_dict('11', self.d['9'] - self.d.get('10', 0))  # Adjusted Gross Income
            summary_info[f"{self.key} 11 adjusted gross income"] = self.d['11']

            # 2025-2028: Schedule 1-A deductions (tips, overtime, car loan interest, seniors) -> line 13b
            if config.get('schedule_1a', False):
                Form1040s1a().build()
                if forms_state[k_1040s1a].get('38', 0) == 0:
                    del forms_state[k_1040s1a]

            Form1040sa().build()
            itemized_deduction = forms_state[k_1040sa].get('17', 0)
            # 2026+: non-itemizers also deduct cash gifts (not non-cash, not donor-advised funds) up to the limit
            charitable_nonitemizer = min(
                charitable_nonitemizer_limit,
                sum(
                    c.get('Amount', 0) for c in d.get('Charitable', [])
                    if c.get('Type', 'cash') != 'non_cash' and not c.get('DonorAdvisedFund', False)
                ),
            )
            if itemized_deduction > standard_deduction + charitable_nonitemizer:
                self.push_to_dict('12', itemized_deduction)
            else:
                self.push_to_dict('12', standard_deduction)
                del forms_state[k_1040sa]
                # the 2026 charitable floor / IRC 68 limitation only matter when itemizing
                summary_info.pop(f"{k_1040sa} 14 Charitable gifts below the AGI floor", None)
                summary_info.pop(f"{w_itemized_limitation} 6 Itemized deduction limitation (IRC 68)", None)
                # PROVISIONAL key until the final 2026 Form 1040 line is known
                self.push_to_dict('charitable_nonitemizer', charitable_nonitemizer)
                if charitable_nonitemizer > 0:
                    summary_info[f"{self.key} Charitable deduction for non-itemizers"] = charitable_nonitemizer
            summary_info[f"{self.key} 12 Standard deduction or itemized deductions"] = self.d['12']

            self.push_to_dict('13', qualified_business_deduction)
            self.push_to_dict('13_b', forms_state.get(k_1040s1a, {}).get('38', 0))
            self.push_sum('14', ['12', '13', '13_b', 'charitable_nonitemizer'])
            self.push_to_dict('15', max(0, self.d.get('11', 0) - self.d.get('14', 0)))  # Taxable income
            self.d.setdefault('15', 0)  # 'If zero or less, enter -0-'
            summary_info[f"{self.key} 15 Taxable income"] = self.d['15']

            # the worksheet applies with qualified dividends (line 3a) or a net capital gain (Schedule D lines 15, 16 > 0)
            schedule_d = forms_state.get(k_1040sd, {})
            if dividends_qualified or min(schedule_d.get('15', 0), schedule_d.get('16', 0)) > 0:
                qualified_dividend_worksheet = QualifiedDividendsCapitalGainTaxWorksheet()
                qualified_dividend_worksheet.build()  # enters value in 16
            else:
                self.push_to_dict('16', computation(self.d['15']))
            self.d.setdefault('16', 0)
            summary_info[f"{self.key} 16 Tax"] = self.d['16']

            # Schedule 3 first: Form 6251 line 10 subtracts the foreign tax credit (Schedule 3 line 1)
            if foreign_tax > 0 or foreign_tax_carryover > 0 or excess_social_security > 0:
                Form1040s3().build()  # fills 20 and 31

            Form1040s2().build()  # fills 17 and 23
            if forms_state[k_1040s2].get('3', 0) == 0 \
                    and forms_state[k_1040s2].get('21', 0) == 0:
                del forms_state[k_1040s2]

            self.push_sum('18', ['16', '17'])
            # Line 19: Child Tax Credit & Credit for Other Dependents (Schedule 8812)
            actc = 0
            if dependents:
                num_ctc = sum(1 for dep in dependents if is_qualifying_child(dep))
                num_odc = len(dependents) - num_ctc
                initial_credit = num_ctc * config.get('ctc_amount', 2_000) + num_odc * config.get('odc_amount', 500)
                excess_magi = max(0, self.d.get('11', 0) - config.get('ctc_phaseout_start', 200_000))
                phaseout_steps = -(-excess_magi // 1_000) if excess_magi > 0 else 0
                phaseout = phaseout_steps * 50
                credit_after_phaseout = max(0, initial_credit - phaseout)
                tax_limit = max(0, self.d.get('18', 0) - self.d.get('20', 0))
                ctc_nonrefundable = min(credit_after_phaseout, tax_limit)
                self.push_to_dict('19', ctc_nonrefundable)
                remaining_for_actc = max(0, credit_after_phaseout - ctc_nonrefundable)
                if num_ctc > 0 and remaining_for_actc > 0:
                    actc = min(
                        remaining_for_actc,
                        num_ctc * config.get('ctc_refundable_max', 1_700),
                        rounded(0.15 * max(0, self.d.get('1_z', 0) - 2_500)),
                    )
                worksheets[w_child_tax_credit_dependents] = {
                    'qualifying_children': num_ctc,
                    'other_dependents': num_odc,
                    'initial_credit': initial_credit,
                    'phaseout': phaseout,
                    'credit_after_phaseout': credit_after_phaseout,
                    'nonrefundable_credit': ctc_nonrefundable,
                    'additional_child_tax_credit': actc,
                }
                if ctc_nonrefundable > 0:
                    summary_info[f"{self.key} 19 Child tax credit / credit for other dependents"] = rounded(ctc_nonrefundable)
                if actc > 0:
                    summary_info[f"{self.key} 28 Additional child tax credit"] = rounded(actc)
            else:
                self.push_to_dict('19', 0)  # child tax credit
            self.push_sum('21', ['19', '20'])
            self.push_to_dict('22', max(0, self.d.get('18', 0) - self.d.get('21', 0)))

            # self.push_to_dict('23', medicare_tax_stuff)  # other taxes from Schedule 2 line 21
            self.push_sum('24', ['22', '23'])  # total tax
            summary_info[f"{self.key} 24 Total Tax"] = self.d['24']

            self.push_to_dict('25_a', federal_tax)  # from W2
            self.push_to_dict('25_b', retirement_federal_tax + government_federal_tax)  # from 1099
            # self.push_to_dict('25_c', medicare_tax_stuff)  # from other
            self.push_sum('25_d', ['25_a', '25_b', '25_c'])

            estimated_payments = 0
            if "EstimatedIncomeTax" in d:
                if "Federal" in d["EstimatedIncomeTax"]:
                    for line in d["EstimatedIncomeTax"]["Federal"]:
                        estimated_payments += line["Amount"]
            self.push_to_dict('26', estimated_payments)

            self.push_to_dict('27_a', 0)  # Earned Income Credit
            self.push_to_dict('27_b', 0)  # Nontaxable combat pay election
            self.push_to_dict('27_c', 0)  # Prior year Earned Income
            self.push_to_dict('28', actc)  # Additional child tax Credit
            self.push_to_dict('29', 0)  # American opportunity credit Form 8863, line 8
            self.push_to_dict('30', 0)  # Recovery rebate credit
            # line 31: Schedule 3 line 15, filled by Form1040s3
            self.push_sum('32', ['27_a', '27_b', '27_c', '28', '29', '30', '31'])
            # total other payments and refundable credit

            self.push_sum('33', ['25_d', '26', '32'])  # total payments
            summary_info[f"{self.key} 33 Total Payments"] = self.d['33']

            # refund
            overpaid = self.d['33'] - self.d['24']
            if overpaid > 0:
                self.push_to_dict('34', overpaid)
                summary_info[f"{self.key} 34 Overpaid"] = self.d['34']
                # all refunded
                self.push_to_dict('35a_value', overpaid)
                self.d['35b'] = d['routing_number']
                if d['checking']:
                    self.d['35c_checking'] = True
                else:
                    self.d['35c_savings'] = True
                self.d['35d'] = d['account_number']
                self.d['36'] = "-0-"
            else:
                self.push_to_dict('37', -overpaid)
                self.push_to_dict('38', 0)
                summary_info[f"{self.key} 37 amount you owe"] = self.d.get('37', 0)

            self.push_to_dict('other_designee_n', True)

    class Form1040s1a(Form):
        """Schedule 1-A Additional Deductions (2025-2028), following the form line by line.
        Input keys (all optional): qualified_tips (line 4c, as an employee), qualified_tips_business (line 5),
        qualified_overtime (line 14a, W-2), qualified_overtime_1099 (line 14b),
        vehicle_loans: [{"VIN", "Interest", "DeductedOnBusinessSchedule"}] (line 22, at most 2 rows),
        birth_date / spouse.birth_date ("YYYY-MM-DD") for the senior deduction.
        Valid SSNs are assumed; the tip occupation and vehicle eligibility rules are on the user."""
        def __init__(self):
            Form.__init__(self, k_1040s1a)

        def build(self):
            self.push_name_ssn()

            # Part I - MAGI (Puerto Rico / Form 2555 / Form 4563 exclusions not supported)
            self.push_to_dict('1', forms_state[k_1040]['11'])
            self.push_to_dict('3', self.d.get('1', 0))
            magi = self.d.get('3', 0)

            # Part II - No tax on tips (disallowed for MFS)
            allow_mfs_restricted = filing_status != 'married_filing_separately'
            if allow_mfs_restricted:
                self.push_to_dict('4_c', d.get('qualified_tips', 0))
                self.push_to_dict('5', d.get('qualified_tips_business', 0))
                self.push_to_dict('6', self.d.get('4_c', 0) + self.d.get('5', 0))
                if '6' in self.d:
                    self.push_to_dict('7', min(self.d['6'], config['tips_deduction_max']))
                    self.push_to_dict('8', magi)
                    self.push_to_dict('9', config['tips_overtime_phaseout_start'])
                    self.push_to_dict('10', max(0, magi - self.d['9']))
                    self.push_to_dict('11', self.d.get('10', 0) // 1_000)  # rounded down
                    self.push_to_dict('12', self.d.get('11', 0) * 100)
                    self.push_to_dict('13', max(0, self.d.get('7', 0) - self.d.get('12', 0)))

            # Part III - No tax on overtime (disallowed for MFS)
            if allow_mfs_restricted:
                self.push_to_dict('14_a', d.get('qualified_overtime', 0))
                self.push_to_dict('14_b', d.get('qualified_overtime_1099', 0))
                self.push_to_dict('14_c', self.d.get('14_a', 0) + self.d.get('14_b', 0))
                if '14_c' in self.d:
                    self.push_to_dict('15', min(self.d['14_c'], config['overtime_deduction_max']))
                    self.push_to_dict('16', magi)
                    self.push_to_dict('17', config['tips_overtime_phaseout_start'])
                    self.push_to_dict('18', max(0, magi - self.d['17']))
                    self.push_to_dict('19', self.d.get('18', 0) // 1_000)
                    self.push_to_dict('20', self.d.get('19', 0) * 100)
                    self.push_to_dict('21', max(0, self.d.get('15', 0) - self.d.get('20', 0)))

            # Part IV - No tax on car loan interest
            vehicle_loans = d.get('vehicle_loans', [])
            if len(vehicle_loans) > 2:
                logger.error("Schedule 1-A line 22: more than two vehicles, attach a statement (only 2 filled)")
            for row, loan in zip('ab', vehicle_loans):
                self.d[f'22{row}_vin'] = loan.get('VIN', '')
                self.push_to_dict(f'22{row}_deducted', loan.get('DeductedOnBusinessSchedule', 0))
                self.push_to_dict(f'22{row}_value', loan.get('Interest', 0) - loan.get('DeductedOnBusinessSchedule', 0))
            self.push_to_dict('23', sum(
                loan.get('Interest', 0) - loan.get('DeductedOnBusinessSchedule', 0) for loan in vehicle_loans))
            if '23' in self.d:
                self.push_to_dict('24', min(self.d['23'], config['car_loan_interest_max']))
                self.push_to_dict('25', magi)
                self.push_to_dict('26', config['car_loan_phaseout_start'])
                self.push_to_dict('27', max(0, magi - self.d['26']))
                # line 28 rounds the count UP (unlike tips/overtime)
                self.push_to_dict('28', -(-self.d.get('27', 0) // 1_000))
                self.push_to_dict('29', self.d.get('28', 0) * 200)
                self.push_to_dict('30', max(0, self.d['24'] - self.d.get('29', 0)))

            # Part V - Enhanced deduction for seniors (disallowed for MFS)
            cutoff = config['senior_birth_cutoff']
            self_senior = allow_mfs_restricted and d.get('birth_date', '9999-12-31') < cutoff
            spouse_senior = married_filing_jointly and spouse.get('birth_date', '9999-12-31') < cutoff
            if self_senior or spouse_senior:
                self.push_to_dict('31', magi)
                self.push_to_dict('32', config['senior_phaseout_start'])
                self.push_to_dict('33', max(0, magi - self.d['32']))
                self.push_to_dict('34', self.d.get('33', 0) * config['senior_phaseout_rate'])
                self.push_to_dict('35', max(0, config['senior_deduction'] - self.d.get('34', 0)))
                if self_senior:
                    self.push_to_dict('36_a', self.d.get('35', 0))
                if spouse_senior:
                    self.push_to_dict('36_b', self.d.get('35', 0))
                self.push_to_dict('37', self.d.get('36_a', 0) + self.d.get('36_b', 0))

            # Part VI - total, to Form 1040 line 13b
            self.push_to_dict('38', sum(self.d.get(k, 0) for k in ['13', '21', '30', '37']))
            if '38' in self.d:
                summary_info[f"{self.key} 38 Additional deductions (Schedule 1-A)"] = self.d['38']

    class Form1040s1(Form):
        def __init__(self):
            Form.__init__(self, k_1040s1)

        def build(self):
            self.push_name_ssn()
            self.push_to_dict('1', state_refund_taxable)
            if state_refund_taxable > 0:
                summary_info[f"{self.key} 1 Taxable state and local income tax refund"] = self.d['1']
            self.push_to_dict('7', unemployment)  # unemployment compensation (1099-G box 1)
            if unemployment > 0:
                summary_info[f"{self.key} 7 Unemployment compensation"] = unemployment
            if k_8889 in forms_state:
                hsa_deduction = forms_state[k_8889].get('13', 0)
                if hsa_deduction > 0:
                    self.push_to_dict('13', hsa_deduction)
                # income from Form 8889: taxable distributions (line 16) + testing period income (line 20)
                hsa_income = forms_state[k_8889].get('16', 0) + forms_state[k_8889].get('20', 0)
                if hsa_income > 0:
                    self.push_to_dict('8_f', hsa_income)
                if forms_state[k_8889].get('13', 0) == 0 and hsa_income == 0:
                    del forms_state[k_8889]
            # 8a, 8d, 8s are losses/subtractions on the IRS form
            self.push_to_dict('9',
                              - self.d.get('8_a', 0)
                              + self.d.get('8_b', 0)
                              + self.d.get('8_c', 0)
                              - self.d.get('8_d', 0)
                              + self.d.get('8_e', 0)
                              + self.d.get('8_f', 0)
                              + self.d.get('8_g', 0)
                              + self.d.get('8_h', 0)
                              + self.d.get('8_i', 0)
                              + self.d.get('8_j', 0)
                              + self.d.get('8_k', 0)
                              + self.d.get('8_l', 0)
                              + self.d.get('8_m', 0)
                              + self.d.get('8_n', 0)
                              + self.d.get('8_o', 0)
                              + self.d.get('8_p', 0)
                              + self.d.get('8_q', 0)
                              + self.d.get('8_r', 0)
                              - self.d.get('8_s', 0)
                              + self.d.get('8_t', 0)
                              + self.d.get('8_u', 0)
                              + self.d.get('8_v', 0)
                              + self.d.get('8_z', 0)
                              )
            self.push_sum('10', ['1', '2_a', '3', '4', '5', '6', '7', '9'])
            # to 1040 line 8

            self.push_sum('25', ['24_a', '24_b', '24_c', '24_d', '24_e', '24_f',
                                 '24_g', '24_h', '24_i', '24_j', '24_k', '24_z', ])
            self.push_sum('26', ['11', '12', '13', '14', '15',
                                 '16', '17', '18', '19_a', '20', '21', '23', '25'])
            # to 1040 line 10a

    class Form1040s2(Form):
        def __init__(self):
            Form.__init__(self, k_1040s2)

        def build(self):
            self.push_name_ssn()
            # Additional Taxes

            # Part I - Tax
            # line 1a-1z: additions to tax (Form 8962 excess advance premium tax credit etc., not implemented)
            # line 2: AMT. The 1040 instructions had a screening worksheet through 2024; from 2025 they
            # point to Form 6251 Who Must File, so the form is always computed.
            if config.get('should_fill_6251_worksheet', False):
                should_fill_6251 = ShouldFill6251Worksheet()
                should_fill_6251.build()
                fill_6251 = should_fill_6251.fill6251
            else:
                fill_6251 = True
            if fill_6251:
                Form6251().build()  # fills 2
                # Who Must File: attach only when line 7 is more than line 10 (i.e. there is AMT)
                if forms_state[k_6251].get('11_value', 0) == 0:
                    del forms_state[k_6251]
            self.push_sum(key='3', it=['1_z', '2'])
            Form(k_1040, get_existing=True).push_to_dict('17', self.d['3'])

            # Part II - Other Taxes
            self.push_sum(key='7', it=['5', '6'])
            Form8959().build()  # Additional Medicare Tax - fills 11
            if forms_state[k_8959]['18'] == 0 \
                    and forms_state[k_8959]['24'] == 0:
                del forms_state[k_8959]

            Form8960().build()  # Net Investment Income Tax - fills 12
            if forms_state.get(k_8960, {}).get('17', 0) == 0:
                if k_8960 in forms_state:
                    del forms_state[k_8960]

            # HSA additional taxes from Form 8889
            if k_8889 in forms_state:
                self.push_to_dict('17_c', forms_state[k_8889].get('17_b', 0))
                self.push_to_dict('17_d', forms_state[k_8889].get('21', 0))

            self.push_sum(key='18', it=[
                f'17_{letter}' for letter in [
                    'a_value',
                    'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i', 'j', 'k', 'l', 'm', 'n', 'o', 'p', 'q',
                    'z_amount',
                ]
            ])

            self.push_sum(key='21', it=[
                '4',
                '7', '8', '9', '10', '11', '12', '13', '14', '15', '16',
                '18',
            ])
            summary_info[f"{self.key} 21 Total Other Taxes"] = self.d['21']
            Form(k_1040, get_existing=True).push_to_dict('23', self.d['21'])

    class Form1116(Form):
        def __init__(self):
            Form.__init__(self, k_1116)

        def build(self):
            nonlocal remaining_ftc_carryovers
            self.push_name_ssn()

            # Passive category income (box c)
            self.d['c'] = True

            # Part I: Foreign source income from 1099s that report foreign tax (or marked ForeignSource)
            foreign_source_dividends = 0
            foreign_source_qualified_dividends = 0
            foreign_source_interest = 0
            foreign_source_cap_gain_dist = 0
            foreign_country = None
            for entry in d.get('1099', []):
                if entry.get('Foreign Tax Paid', 0) > 0 or entry.get('ForeignSource', False):
                    foreign_source_dividends += entry.get('Ordinary Dividends', 0)
                    foreign_source_qualified_dividends += entry.get('Qualified Dividends', 0)
                    foreign_source_interest += entry.get('Interest', 0)
                    foreign_source_cap_gain_dist += entry.get('Capital Gain Distributions', 0)
                    foreign_country = entry.get('Foreign Country', foreign_country)

            foreign_source_income = foreign_source_dividends + foreign_source_interest + foreign_source_cap_gain_dist
            foreign_qdcg = foreign_source_qualified_dividends + foreign_source_cap_gain_dist

            # Qualified Dividends and Capital Gain Adjustment (IRC 904(b)(2)(B), Form 1116 instructions):
            # Exception applies when QDCG worksheet line 5 <= 24% bracket ceiling AND foreign QDCG < $20,000
            taxable_income = forms_state[k_1040]['15']
            qdcg_ws = worksheets.get(w_qualified_dividends_and_capital_gains)
            qdcg_line5 = qdcg_ws[5] if qdcg_ws else taxable_income
            exception_threshold = config['fed_brackets'][3]
            needs_qdcg_adjustment = (
                qdcg_ws is not None
                and (foreign_qdcg >= 20_000 or qdcg_line5 > exception_threshold)
            )
            if needs_qdcg_adjustment:
                world_at_0 = qdcg_ws[9]
                world_at_15 = qdcg_ws[17]
                world_at_20 = qdcg_ws[20]
                foreign_at_20 = min(foreign_qdcg, world_at_20)
                foreign_at_15 = min(foreign_qdcg - foreign_at_20, world_at_15)
                adjusted_foreign_qdcg = rounded(foreign_at_20 * 0.5405 + foreign_at_15 * 0.4054)
                foreign_source_income = (foreign_source_income - foreign_qdcg) + adjusted_foreign_qdcg
                taxable_income_line18 = max(
                    0, rounded(taxable_income - world_at_0 - world_at_15 * 0.5946 - world_at_20 * 0.4595)
                )
                summary_info[f"{self.key} 1a Foreign source income (QDCG adjusted)"] = rounded(foreign_source_income)
                summary_info[f"{self.key} 18 Worldwide taxable income (QDCG adjusted)"] = taxable_income_line18
            else:
                taxable_income_line18 = taxable_income

            if foreign_country:
                self.d['i_a'] = foreign_country
            self.d['i_1a_source1'] = 'Dividends, Interest'
            self.push_to_dict('i_1a_a', foreign_source_income)
            self.push_to_dict('i_1a_total', foreign_source_income)

            # Line 3a: standard deduction or certain itemized deductions, apportioned
            gross_income = forms_state[k_1040]['9']
            if gross_income > 0:
                apportionment_ratio = rounded(foreign_source_income / gross_income, 4)
            else:
                apportionment_ratio = 0

            deduction = forms_state[k_1040]['12']
            line_3a = rounded(deduction * apportionment_ratio, 2) if gross_income > 5000 else deduction
            self.push_to_dict('2_a', line_3a)

            # Line 7 (total): foreign source income minus deductions
            self.push_to_dict('7_total', foreign_source_income - line_3a)

            # Part II: Foreign taxes paid (box j)
            self.push_to_dict('j', True)
            if foreign_country:
                self.d['a_l'] = foreign_country
            self.push_to_dict('a_t', foreign_tax)
            self.push_to_dict('8', foreign_tax)

            # Part III: Figuring the credit
            self.push_to_dict('9', foreign_tax)
            # Line 10: carryover from Schedule B (Form 1116)
            if foreign_tax_carryover > 0:
                self.d['10_check'] = True
                self.push_to_dict('10_value', foreign_tax_carryover)
            total_foreign_tax_available = foreign_tax + foreign_tax_carryover
            self.push_to_dict('11', total_foreign_tax_available)
            # line 12: reductions (not applicable)
            self.push_to_dict('13', 0)  # adjustments for high-taxed income
            self.push_to_dict('14', total_foreign_tax_available)

            # Line 15-17: foreign source taxable income
            self.push_to_dict('15', foreign_source_income - line_3a)
            self.push_to_dict('17', max(0, self.d.get('15', 0)))

            # Line 18: taxable income from all sources (QDCG-adjusted when applicable)
            self.push_to_dict('18', taxable_income_line18)

            # Line 19: line 17 / line 18 (limitation fraction)
            if taxable_income_line18 > 0:
                limitation_fraction = rounded(self.d.get('17', 0) / taxable_income_line18, 4)
                limitation_fraction = min(limitation_fraction, 1.0)
            else:
                limitation_fraction = 0
            self.push_to_dict('19', limitation_fraction, round_i=4)

            # Line 20: US regular tax (form 1040 line 16)
            us_tax = forms_state[k_1040]['16']
            self.push_to_dict('20', us_tax)

            # Line 21: line 19 * line 20 (maximum credit)
            max_credit = rounded(limitation_fraction * us_tax)
            self.push_to_dict('21', max_credit)

            # Line 23: line 21 + line 22
            self.push_to_dict('23', max_credit)

            # Line 24: smaller of line 14 or line 23
            credit = min(self.d.get('14', 0), self.d.get('23', 0))
            self.push_to_dict('24', credit)

            # Schedule B (Form 1116) FIFO carryover tracking: current-year tax used first, then oldest carryovers
            excess_limitation = max(0, max_credit - foreign_tax)
            new_buckets = []
            carryover_used = 0
            for bucket in ftc_carryover_buckets:
                used = min(bucket['Amount'], excess_limitation)
                carryover_used += used
                excess_limitation -= used
                leftover = rounded(bucket['Amount'] - used)
                if leftover > 0:
                    new_buckets.append({'Year': bucket['Year'], 'Amount': leftover})
            unused_current = max(0, rounded(foreign_tax - max_credit))
            if unused_current > 0:
                new_buckets.append({'Year': int(year), 'Amount': unused_current})
            remaining_ftc_carryovers = new_buckets
            if foreign_tax_carryover > 0 or unused_current > 0:
                worksheets[w_schedule_b_1116] = {
                    'prior_carryovers': ftc_carryover_buckets,
                    'carryover_used': rounded(carryover_used),
                    'current_year_excess': unused_current,
                    'carryforward_buckets': new_buckets,
                }

            # Part IV: summary (only one Form 1116)
            self.push_to_dict('25', credit)
            self.push_to_dict('32', credit)
            self.push_to_dict('33', min(us_tax, credit))
            self.push_to_dict('35', 0)  # reduction for international boycott

            # Summary info
            summary_info[f"{self.key} 17 Foreign source taxable income"] = self.d.get('17', 0)
            summary_info[f"{self.key} 19 Limitation fraction"] = limitation_fraction
            summary_info[f"{self.key} 21 Maximum credit"] = max_credit
            summary_info[f"{self.key} 24 Foreign tax credit"] = credit
            if foreign_tax_carryover > 0:
                summary_info[f"{self.key} 10 Foreign tax credit carryover"] = rounded(foreign_tax_carryover)
            total_carryforward = sum(b['Amount'] for b in new_buckets)
            if total_carryforward > 0:
                summary_info[f"{self.key} Excess foreign tax (carryforward)"] = rounded(total_carryforward)

            return credit

    class Form1040s3(Form):
        def __init__(self):
            Form.__init__(self, k_1040s3)

        def build(self):
            self.push_name_ssn()
            # Part I - Nonrefundable credits
            if foreign_tax > 0 or foreign_tax_carryover > 0:
                credit = Form1116().build()
                self.push_to_dict('1', credit)
            self.push_to_dict('8', sum(self.d.get(k, 0) for k in ['1', '2', '3', '4', '5', '7']))  # 1040 line 20
            Form(k_1040, get_existing=True).push_to_dict('20', self.d.get('8', 0))
            # Part II - Other payments and refundable credits
            self.push_to_dict('11', excess_social_security, round_i=2)
            self.push_to_dict('14', sum(self.d.get(k, 0) for k in ['13_a', '13_b', '13_c', '13_d', '13_z_amount']))
            self.push_to_dict('15', sum(self.d.get(k, 0) for k in ['9', '10', '11', '12', '14']),
                              round_i=2)  # 1040 line 31
            Form(k_1040, get_existing=True).push_to_dict('31', self.d.get('15', 0), round_i=2)

    class Form1040sa(Form):
        def __init__(self):
            Form.__init__(self, k_1040sa)

        def build(self):
            self.push_name_ssn()

            self.push_to_dict('1', d.get('medical_expenses', 0))
            self.push_to_dict('2', forms_state[k_1040]['11'])
            self.push_to_dict('3', self.d['2'] * 0.075)
            self.push_to_dict('4', max(0, self.d.get('1', 0) - self.d['3']))

            if d.get('deduct_sales_tax', False):
                self.push_to_dict('5_a_y', True)
                self.push_to_dict('5_a', d.get('deduct_sales_tax_amount', 0))
            else:
                self.push_to_dict('5_a', state_local_income_tax_paid)

            # property tax
            property_tax = 0
            if "Other" in d:
                for line in d["Other"]:
                    property_tax += line.get("PropertyTax", 0)
            self.push_to_dict('5_c', property_tax)


            self.push_sum('5_d', ['5_a', '5_b', '5_c'])
            # Line 5e: SALT deduction limit (worksheet-based for 2025+)
            salt_worksheet = SALTDeductionWorksheet(self.d.get('5_d', 0))
            salt_worksheet.build()
            self.push_to_dict('5_e', salt_worksheet.result)
            # 6 is other
            self.push_sum('7', ['5_e', '6'])

            # mortgage interest - 8a
            mortgage_intest_deduction_worksheet = MortgageInterestDeductionWorksheet()
            mortgage_intest_deduction_worksheet.build()

            self.push_sum('8_e', ['8_a', '8_b', '8_c'])
            self.push_sum('10', ['8_e', '9'])

            # charity (Schedule A lines 11-14)
            # 11: cash, 12: other than cash, 13: carryover
            charitable_entries = d.get('Charitable', [])
            charitable_cash = sum(c.get('Amount', 0) for c in charitable_entries if c.get('Type', 'cash') != 'non_cash')
            charitable_non_cash = sum(c.get('Amount', 0) for c in charitable_entries if c.get('Type', 'cash') == 'non_cash')
            charitable_carryover = d.get('charitable_carryover', (prior_year or {}).get('charitable_carryover', 0))
            self.push_to_dict('11', charitable_cash)
            self.push_to_dict('12', charitable_non_cash)
            self.push_to_dict('13', charitable_carryover)
            self.push_sum('14', ['11', '12', '13'])
            if charitable_agi_floor_rate and self.d['14'] > 0:
                # 2026+: gifts count only above 0.5% of AGI (contribution base)
                charitable_floor = min(self.d['14'], forms_state[k_1040]['11'] * charitable_agi_floor_rate)
                summary_info[f"{self.key} 14 Charitable gifts below the AGI floor"] = round(charitable_floor)
                self.d['14'] = rounded(self.d['14'] - charitable_floor)
            # theft
            # other

            self.push_sum('17', ['4', '7', '10', '14', '15', '16'])
            if itemized_limitation_rate and self.d['17'] > 0:
                limitation_worksheet = ItemizedDeductionLimitationWorksheet(self.d['17'])
                limitation_worksheet.build()
                self.d['17'] = rounded(self.d['17'] - limitation_worksheet.d[6])
            # to 1040 line 12

            # tick 18 if you want to lose money

    class Form1040sb(Form):
        def __init__(self):
            Form.__init__(self, k_1040sb)

        def build(self):
            self.push_name_ssn()

            if len(d['1099']) > 14:
                logger.error("1040sb - too many brokers")

            def fill_value(index, key):
                i = 1
                for f in d['1099']:
                    if key in f and f[key] != 0:
                        if "Institution" in f and f['Institution'] == "Department of the Treasury":
                            summary_info[f"{self.key} Treasury Interest"] = f[key]
                        self.d["{}_{}_payer".format(index, str(i))] = f['Institution']
                        self.push_to_dict("{}_{}_value".format(index, str(i)), f[key])
                        i += 1
                    bonds_key = "InterestBondsObligations"
                    if key == "Interest" and bonds_key in f and f[bonds_key] != 0:
                        self.d["{}_{}_payer".format(index, str(i))] = \
                            " ".join((f['Institution'], "US Govt Bonds"))
                        self.push_to_dict("{}_{}_value".format(index, str(i)), f[bonds_key])
                        summary_info[f"{self.key} {f['Institution']} US Govt Bonds Interest"] = f[bonds_key]
                        i += 1
                    other_key = "Other Income"
                    if key == "Interest" and other_key in f and f[other_key] != 0:
                        self.d["{}_{}_payer".format(index, str(i))] = \
                            " ".join((f['Institution'], f['Other Description']))
                        self.push_to_dict("{}_{}_value".format(index, str(i)), f[other_key])
                        i += 1
            fill_value("1", "Interest")
            fill_value("5", "Ordinary Dividends")

            self.push_sum('2_value', ['1_{}_value'.format(str(i)) for i in range(1, 15)])
            self.push_to_dict('4_value', self.d.get('2_value', 0) - self.d.get('3_value', 0))
            self.push_sum('6_value', ['5_{}_value'.format(str(i)) for i in range(1, 17)])

            Form(k_1040, get_existing=True).push_to_dict('2_b', self.d.get('4_value', 0))
            Form(k_1040, get_existing=True).push_to_dict('3_b', self.d.get('6_value', 0))

            if 'foreign_account' in d:
                self.d['7a_y'] = True
                self.d['7a_yes_y'] = True
                self.d['7b_1'] = d['foreign_account']
                self.d['8_n'] = True
            else:
                self.d['7a_n'] = True
                self.d['8_n'] = True

    class Form1040sd(Form):
        def __init__(self):
            Form.__init__(self, k_1040sd)

        def build(self):
            self.push_name_ssn()

            self.d['dispose_opportunity_n'] = True

            # short / long term gains
            def fill_gains(ls_key, box_index, number_index):
                self.push_to_dict(f'{number_index}_proceeds', sum_trades[ls_key][box_index]['Proceeds'])
                self.push_to_dict(f'{number_index}_cost', sum_trades[ls_key][box_index]['Cost'])
                if 'a' not in number_index:  # lines 1a and 8a have no adjustment column
                    self.push_to_dict(f'{number_index}_adjustments', sum_trades[ls_key][box_index]['Adjustment'])
                self.push_to_dict(f'{number_index}_gain', sum_trades[ls_key][box_index]['Gain'])
            fill_gains("SHORT", "A", "1a")
            fill_gains("SHORT", "A_adjusted", "1b")
            fill_gains("SHORT", "B", "2")
            fill_gains("SHORT", "C", "3")
            fill_gains("LONG", "D", "8a")
            fill_gains("LONG", "D_adjusted", "8b")
            fill_gains("LONG", "E", "9")
            fill_gains("LONG", "F", "10")

            # Form 6781 Section 1256 contracts -> Schedule D lines 4 and 11
            if contract1256 and k_6781 in forms_state:
                if '8' in forms_state[k_6781]:
                    self.push_to_dict('4', forms_state[k_6781]['8'])
                if '9' in forms_state[k_6781]:
                    self.push_to_dict('11', forms_state[k_6781]['9'])

            # fill capital loss carryover worksheet
            capital_loss = CapitalLossCarryoverWorksheet()
            capital_loss.build()

            # '6' and '14' are filled by CapitalLossCarryoverWorksheet
            # loss as positive number, flip sign for the sum
            self.revert_sign('6')
            self.push_sum('7', ['1a_gain', '1b_gain', '2_gain', '3_gain', '4', '5', '6'])
            self.revert_sign('6')
            summary_info[f"{self.key} 7 Net short-term capital gain or (loss)"] = self.d['7']

            if capital_gains:
                self.push_to_dict('13', capital_gains)
            # '6' and '14' are filled by CapitalLossCarryoverWorksheet
            # loss as positive number, flip sign for the sum
            self.revert_sign('14')
            self.push_sum('15', ['8a_gain', '8b_gain', '9_gain', '10_gain', '11', '12', '13', '14'])
            self.revert_sign('14')
            summary_info[f"{self.key} 15 Net long-term capital gain or (loss)"] = self.d['15']

            self.push_sum('16', ['7', '15'])
            if self.d['16'] > 0:
                Form(k_1040, get_existing=True).push_to_dict('7_value', self.d['16'])
                if self.d['15'] > 0 and self.d['16'] > 0:
                    self.d['17_y'] = True

                    # 18 is '28% Rate Gain Worksheet'
                    # 19 is `Unrecaptured Section 1250 Gain Worksheet`
                    # 20 more worksheet and 4952
                    form_4952 = False
                    if self.d.get('18', 0) == 0 and self.d.get('19', 0) == 0 and not form_4952:
                        self.d['20_y'] = True
                    else:
                        self.d['20_n'] = True
                    return  # don't fill 22
                else:
                    self.d['17_n'] = True

            elif self.d['16'] < 0:
                capital_loss_limit = config['capital_loss_limit']  # $3,000 single and MFJ ($1,500 MFS)
                self.push_to_dict('21', - min(capital_loss_limit, -self.d['16']))
                Form(k_1040, get_existing=True).push_to_dict('7_value', self.d['21'])
                self.revert_sign(key='21')  # show amount as positive

            if dividends_qualified is not None and dividends_qualified > 0:
                self.d['22_y'] = True
            else:
                self.d['22_n'] = True

    class Form6251(Form):
        def __init__(self):
            Form.__init__(self, k_6251)

        def build(self):
            self.push_name_ssn()

            # Part I - Alternative Minimum Taxable Income (AMTI)
            # Line 1 (through 2024): f1040 line 15, or line 11 - line 14 (can be negative) when line 15 is zero
            # 2025+: line 1a = f1040 line 14 - Schedule 1-A line 37 (senior deduction, allowed for AMT),
            #        line 1b = f1040 line 11 - line 1a (can be negative); '1_value' holds line 1 / 1b
            senior_deduction = forms_state.get(k_1040s1a, {}).get('37', 0)
            line_1a = forms_state[k_1040].get('14', 0) - senior_deduction
            if config.get('form_6251_line_1_split', False):
                self.push_to_dict('1a_value', line_1a)
            self.push_to_dict('1_value', forms_state[k_1040]['11'] - line_1a)
            # Line 2a: taxes from Schedule A line 7 when itemizing, otherwise the standard deduction (f1040 line 12)
            if k_1040sa in forms_state:
                self.push_to_dict('2a_value', forms_state[k_1040sa]['7'])
            else:
                self.push_to_dict('2a_value', forms_state[k_1040]['12'])
            # Lines 2b-2t, 3: other AMT preference items (ISO spread on 2i, private activity bond interest on 2g, etc.)
            amt_adjustments_total = 0
            for line_key, amount in _parse_amt_adjustments(d).items():
                self.push_to_dict(f'{line_key}_value', amount)
                amt_adjustments_total += amount
            # Line 2b: the taxable state refund (Schedule 1 line 1) isn't AMT income
            if state_refund_taxable > 0:
                self.d['2b_value'] = self.d.get('2b_value', 0) - rounded(state_refund_taxable)
            if '2i_value' in self.d:
                summary_info[f"{self.key} 2i Incentive stock options (ISO spread)"] = self.d['2i_value']
            if amt_adjustments_total != 0:
                summary_info[f"{self.key} Other AMT adjustments (lines 2b-3)"] = rounded(amt_adjustments_total)
            # IRC 68 itemized limitation (2026+) doesn't apply for AMT (IRC 56(b)(1)(F)): subtract it back.
            # PROVISIONAL key until the final 2026 Form 6251 line is known.
            itemized_limitation = itemized_limitation_reduction()
            if itemized_limitation > 0:
                self.push_to_dict('itemized_limitation_adjustment', -itemized_limitation)
            # Line 4: AMTI = sum of lines 1 through 3
            self.push_sum(key='4_value', it=[
                'itemized_limitation_adjustment',
                '1_value',
                '2a_value', '2b_value', '2c_value', '2d_value',
                '2e_value', '2f_value', '2g_value', '2h_value',
                '2i_value', '2j_value', '2k_value', '2l_value',
                '2m_value', '2n_value', '2o_value', '2p_value',
                '2q_value', '2r_value', '2s_value', '2t_value',
                '3_value',
            ])
            if '4_value' in self.d:
                summary_info[f"{self.key} 4 Alternative minimum taxable income"] = self.d['4_value']

            # Part II - AMT Exemption and Computation
            # Line 5: exemption reduced by 25% (50% from 2026) of AMTI exceeding phaseout start
            amti = self.d.get('4_value', 0)
            exemption = config['amt_exemption']
            phaseout_start = config['should_fill_6251_phaseout']
            if amti > phaseout_start:
                exemption = max(0, exemption - amt_phaseout_rate * (amti - phaseout_start))
            self.push_to_dict('5_value', exemption)
            # Line 6: AMTI minus exemption
            self.push_to_dict('6_value', max(0, amti - self.d.get('5_value', 0)))
            if self.d.get('6_value', 0) > 0:
                amt_taxable = self.d['6_value']

                def amt_26_28(amount):
                    """26% up to threshold, 28% above."""
                    if amount <= config['amt_28pct_threshold']:
                        return amount * 0.26
                    return amount * 0.28 - config['amt_28pct_excess']

                # Line 7: Part III (preferential capital gain rates) or flat 26%/28%
                use_part_iii = (
                    (dividends_qualified is not None and dividends_qualified > 0)
                    or (schedule_d_filed
                        and forms_state[k_1040sd].get('15', 0) > 0
                        and forms_state[k_1040sd].get('16', 0) > 0)
                )
                if use_part_iii:
                    # Part III: 0%/15%/20% on qualified dividends and capital gains,
                    # 26%/28% on ordinary portion only
                    qdiv = forms_state[k_1040].get('3_a', 0)
                    if schedule_d_filed:
                        sd15 = forms_state[k_1040sd].get('15', 0)
                        sd16 = forms_state[k_1040sd].get('16', 0)
                        sd_gain = max(0, min(sd15, sd16)) if sd15 > 0 and sd16 > 0 else 0
                    else:
                        sd_gain = max(0, forms_state[k_1040].get('7_value', 0))
                    cap_gains = qdiv + sd_gain
                    ordinary = max(0, amt_taxable - cap_gains)
                    # lines 20 and 27: ordinary income as figured for the regular tax, not for the AMT
                    regular_ordinary = worksheets[w_qualified_dividends_and_capital_gains][5]
                    l21 = max(0, config['qualified_div_0pct'] - regular_ordinary)
                    l22 = min(amt_taxable, cap_gains)
                    at_0 = min(l21, l22)  # line 23
                    l29 = max(0, config['qualified_div_20pct'] - (l21 + regular_ordinary))
                    at_15 = min(l22 - at_0, l29)  # line 30
                    at_20 = l22 - at_0 - at_15
                    preferential = at_15 * 0.15 + at_20 * 0.20 + amt_26_28(ordinary)
                    self.push_to_dict('7_value', min(preferential, amt_26_28(amt_taxable)))
                else:
                    self.push_to_dict('7_value', amt_26_28(amt_taxable))
                # Line 10: f1040 line 16 + Schedule 2 line 1z - Schedule 3 line 1 (foreign tax credit)
                self.push_to_dict('10_value', max(
                    0,
                    forms_state[k_1040]['16']
                    + forms_state[k_1040s2].get('1_z', 0)
                    - forms_state.get(k_1040s3, {}).get('1', 0),
                ))
                # Line 8: AMT foreign tax credit, only needed when line 10 is less than line 7
                if k_1116 in forms_state and self.d.get('10_value', 0) < self.d.get('7_value', 0):
                    self.push_to_dict('8_value', self.amt_foreign_tax_credit(
                        tentative_minimum_tax=self.d['7_value'], amti=amti))
                # Line 9: tentative minimum tax
                self.push_to_dict('9_value', self.d.get('7_value', 0) - self.d.get('8_value', 0))
            else:
                self.push_to_dict('7_value', 0)
                self.push_to_dict('9_value', 0)
                self.push_to_dict('11_value', 0)

            # Line 11: AMT = tentative minimum tax minus regular tax (floor 0)
            self.push_to_dict('11_value', max(0, self.d.get('9_value', 0) - self.d.get('10_value', 0)))
            if '11_value' in self.d:
                summary_info[f"{self.key} 11 AMT"] = self.d['11_value']
                Form(k_1040s2, get_existing=True).push_to_dict('2', self.d['11_value'])

        def amt_foreign_tax_credit(self, tentative_minimum_tax, amti):
            """AMT Form 1116 with the simplified limitation election (i6251 line 8): the AMT foreign source
            income is the regular-tax Form 1116 line 17, the worldwide income is AMTI (Form 6251 line 4),
            and the limitation applies that fraction to Form 6251 line 7. Not attached as a separate form."""
            regular_1116 = forms_state[k_1116]
            fraction = min(1.0, rounded(regular_1116.get('17', 0) / amti, 4)) if amti > 0 else 0
            limitation = rounded(fraction * tentative_minimum_tax)
            credit = min(regular_1116.get('14', 0), limitation)
            summary_info[f"{self.key} 8 AMT foreign tax credit (simplified limitation election)"] = credit
            return credit

    class Form6781(Form):
        def __init__(self):
            Form.__init__(self, k_6781)

        def build(self):
            def yield_contracts():
                for u in d["1099"]:
                    if "Institution" in u:
                        institution = u["Institution"]
                        if "Contract1256" in u:
                            for contract_item in u["Contract1256"]:
                                yield contract_item | dict(Institution=institution)
                        if "Realized1256" in u or "Unrealized1256" in u:
                            pnl = u.get("Realized1256", 0) + u.get("Unrealized1256", 0)
                            yield dict(ProfitOrLoss=pnl, Institution=institution)
            for i, item in enumerate(yield_contracts(), 1):
                if i > 3:
                    raise ValueError("Form6781 more than 3 contracts need a new page")
                self.d[f"1_{i}_a"] = f"Form 1099-B {item['Institution']}"
                if item["ProfitOrLoss"] < 0:
                    self.push_to_dict(f"1_{i}_b", - item["ProfitOrLoss"])
                else:
                    self.push_to_dict(f"1_{i}_c", item["ProfitOrLoss"])

            self.push_name_ssn()
            self.push_sum('2_b', ['1_1_b', '1_2_b', '1_3_b'])
            self.push_sum('2_c', ['1_1_c', '1_2_c', '1_3_c'])
            self.push_to_dict('3', self.d.get('2_c', 0) - self.d.get('2_b', 0))
            self.push_sum('5', ['3', '4'])
            self.push_sum('7', ['5', '6'])
            self.push_to_dict('8', rounded(self.d.get('7', 0) * 0.4))
            self.push_to_dict('9', rounded(self.d.get('7', 0) * 0.6))

    class Form8606(Form):
        """Form 8606 Nondeductible IRAs: Part I (basis & pro-rata rule) and Part II (Roth conversions)."""
        def __init__(self):
            Form.__init__(self, k_8606)

        def build(self):
            self.push_name_ssn()

            # Part I - Nondeductible Contributions to Traditional IRAs and Distributions
            self.push_to_dict('1', ira_nondeductible_contributions)
            self.push_to_dict('2', ira_prior_basis)
            total_basis = self.d.get('1', 0) + self.d.get('2', 0)
            self.push_to_dict('3', total_basis)

            ira_entries = [r for r in retirement_distributions if r.get('IRA', False)]
            line_7 = sum(r['GrossDistribution'] for r in ira_entries if not r.get('RothConversion', False))
            line_8 = sum(r['GrossDistribution'] for r in ira_entries if r.get('RothConversion', False))

            if line_7 == 0 and line_8 == 0:
                # No distributions or conversions: basis carries forward to line 14
                self.push_to_dict('14', total_basis)
                if '14' in self.d:
                    summary_info[f"{self.key} 14 Total IRA basis (carryforward)"] = self.d['14']
                return

            self.push_to_dict('4', ira_contributions_next_year)
            line_5 = max(0, total_basis - self.d.get('4', 0))
            self.push_to_dict('5', line_5)
            self.push_to_dict('6', ira_year_end_value)
            self.push_to_dict('7', line_7)
            self.push_to_dict('8', line_8)
            line_9 = self.d.get('6', 0) + self.d.get('7', 0) + self.d.get('8', 0)
            self.push_to_dict('9', line_9)

            pro_rata = min(1.0, rounded(line_5 / line_9, 5)) if line_9 > 0 else 0
            self.push_to_dict('10', pro_rata, round_i=5)
            line_11 = rounded(line_8 * pro_rata)
            line_12 = rounded(line_7 * pro_rata)
            line_13 = line_11 + line_12
            line_14 = max(0, total_basis - line_13)
            self.push_to_dict('11', line_11)
            self.push_to_dict('12', line_12)
            self.push_to_dict('13', line_13)
            self.push_to_dict('14', line_14)

            line_15a = max(0, line_7 - line_12)
            self.push_to_dict('15_a', line_15a)
            self.push_to_dict('15_c', line_15a)

            # Part II - Conversions from Traditional, SEP, or SIMPLE IRAs to Roth IRAs
            if line_8 > 0:
                self.push_to_dict('16', line_8)
                self.push_to_dict('17', line_11)
                line_18 = max(0, line_8 - line_11)
                self.push_to_dict('18', line_18)
                summary_info[f"{self.key} 18 Taxable Roth IRA conversion"] = line_18

            summary_info[f"{self.key} 10 Nontaxable pro-rata ratio"] = pro_rata
            if line_14 > 0:
                summary_info[f"{self.key} 14 Total IRA basis (carryforward)"] = line_14
            if line_15a > 0:
                summary_info[f"{self.key} 15c Taxable IRA distributions"] = line_15a

    class Form8889(Form):
        def __init__(self):
            Form.__init__(self, k_8889)

        def build(self):
            self.push_name_ssn()

            # input key: health_savings_account_coverage = 'self' (default) or 'family'
            # MFJ with family coverage: one Form 8889 for the family limit, assumed not split with spouse
            family_coverage = d.get('health_savings_account_coverage', 'self') == 'family'
            if family_coverage:
                self.d['1_family'] = True
                max_contribution = config['hsa_max_contribution_family']
            else:
                self.d['1_self'] = True
                max_contribution = health_savings_account_max_contribution

            self.push_to_dict('2', d.get('health_savings_account_contributions', 0))
            self.push_to_dict('3', max_contribution)
            self.push_to_dict('4', 0)
            self.push_to_dict('5', self.d.get('3', 0) - self.d.get('4', 0))
            self.push_to_dict('6', self.d.get('5', 0))  # except if family limit is split with spouse
            self.push_to_dict('7', 0)
            self.push_sum('8', ['6', '7'])
            self.push_to_dict('9', d.get('health_savings_account_employer_contributions', 0))
            self.push_to_dict('10', 0)
            self.push_sum('11', ['9', '10'])
            self.push_to_dict('12', max(0, self.d.get('8', 0) - self.d.get('11', 0)))
            self.push_to_dict('13', min(self.d.get('2', 0), self.d.get('12', 0)))  # to Schedule 1-II-12

            self.push_to_dict('14_a', d.get('health_savings_account_distributions', 0))
            self.push_to_dict('14_b', 0)  # distribution rolled over
            self.push_to_dict('14_c', self.d.get('14_a', 0) - self.d.get('14_b', 0))
            # line 15: qualified medical expenses paid from the HSA (defaults to all distributions)
            self.push_to_dict('15', min(
                self.d.get('14_c', 0),
                d.get('health_savings_account_qualified_medical_expenses', self.d.get('14_c', 0)),
            ))
            self.push_to_dict('16', max(0, self.d.get('14_c', 0) - self.d.get('15', 0)))  # to Schedule 1 line 8f

            # line 17: 20% additional tax on taxable distributions, unless an exception applies
            # (age 65+, disabled, or death - input health_savings_account_distribution_exception, all-or-nothing)
            if d.get('health_savings_account_distribution_exception', False):
                if self.d.get('16', 0) > 0:
                    self.d['17_a'] = True
            else:
                self.push_to_dict('17_b', self.d.get('16', 0) * 0.20)  # to Schedule 2 line 17c

            # Part III: failure to stay HDHP-eligible during the testing period
            self.push_to_dict('18', d.get('health_savings_account_last_month_rule_income', 0))
            self.push_to_dict('19', d.get('health_savings_account_funding_distribution_income', 0))
            self.push_to_dict('20', self.d.get('18', 0) + self.d.get('19', 0))  # to Schedule 1 line 8f
            # line 21: 10% additional tax (none if the failure was due to death or disability)
            if not d.get('health_savings_account_testing_period_exception', False):
                self.push_to_dict('21', self.d.get('20', 0) * 0.10)  # to Schedule 2 line 17d

    class Form8949(Form):  # may need several of them when many transactions
        def __init__(self):
            Form.__init__(self, k_8949)

        def build(self):
            def yield_trades(long_short, form_code):
                # covered trades (A, D) go straight to Schedule D lines 1a/8a, except those with an adjustment
                base_code = form_code.split('_')[0]
                for uu in d['1099']:  # remove crypto transactions
                    if 'Trades' in uu:
                        for tt in uu['Trades']:
                            if long_short in tt['LongShort'] and base_code == tt['FormCode']:
                                if base_code in ('A', 'D') and \
                                        (trade_adjustment(tt)[1] != 0) != form_code.endswith('_adjusted'):
                                    continue
                                yield tt
                # 1256 contracts go directly to Schedule D lines 4/11, not through 8949

            # need a-b-c granularity here
            # a means "Covered/Uncovered" == 'COVERED' --  "FormCode" == "A"
            # b means "Covered/Uncovered" == 'UNCOVERED' --  "FormCode" == "B"

            trades_subsets = []
            trades_per_page_limit = config['trades_per_page_limit']
            for code in ["A", "A_adjusted", "B", "C", "D", "D_adjusted", "E", "F"]:
                trades_short = yield_trades(long_short='SHORT', form_code=code)
                trades_long = yield_trades(long_short='LONG', form_code=code)
                while True:
                    trades = {
                        'SHORT': list(islice(trades_short, trades_per_page_limit)),
                        'LONG': list(islice(trades_long, trades_per_page_limit))
                    }
                    if len(trades['SHORT']) == 0 and len(trades['LONG']) == 0:
                        break
                    trades_subsets.append((code, trades))

            # accumulate the proceeds/cost/adjustment/gain for 1040sd

            if len(trades_subsets) == 0:
                del forms_state[k_8949]
            elif len(trades_subsets) == 1:
                # if few enough trades
                result = self.build_one(trades_subsets[0])
                if result is None:
                    del forms_state[k_8949]
                else:
                    forms_state[k_8949] = result
            else:
                # if many -> use a list of content dictionaries
                ll = [self.build_one(lll) for lll in trades_subsets]
                ll = [lll for lll in ll if lll is not None]
                if len(ll) == 0:
                    del forms_state[k_8949]
                else:
                    forms_state[k_8949] = ll

        def build_one(self, code_trades):
            code, trades = code_trades
            self.d = {}
            self.push_name_ssn(prefix="I_")
            self.push_name_ssn(prefix="II_")

            def fill_trades(ls_key, check_key, index):
                if len(trades[ls_key]) > 0:
                    self.d[check_key] = True
                    s_proceeds, s_cost, s_adj, s_gain = 0, 0, 0, 0
                    for i, t in enumerate(trades[ls_key], 1):
                        self.d['{}_1_{}_description'.format(index, str(i))] = \
                            f"{t['Shares']} {t['SalesDescription']}"
                        self.d['{}_1_{}_date_acq'.format(index, str(i))] = t['DateAcquired']
                        self.d['{}_1_{}_date_sold'.format(index, str(i))] = t['DateSold']

                        proceeds = t['Proceeds']
                        self.push_to_dict('{}_1_{}_proceeds'.format(index, str(i)), proceeds)
                        cost = t['Cost']
                        self.push_to_dict('{}_1_{}_cost'.format(index, str(i)), cost)

                        adj_code, adj = trade_adjustment(t)
                        if 'WashSaleValue' in t or adj != 0:
                            self.push_to_dict('{}_1_{}_adjustment'.format(index, str(i)), adj)
                            self.d['{}_1_{}_code'.format(index, str(i))] = adj_code

                        gain = round(proceeds) - round(cost) + round(adj)
                        self.push_to_dict('{}_1_{}_gain'.format(index, str(i)), gain)

                        s_proceeds += round(proceeds)
                        s_cost += round(cost)
                        s_adj += round(adj)
                        s_gain += round(gain)

                    self.push_to_dict('{}_2_proceeds'.format(index), s_proceeds)
                    self.push_to_dict('{}_2_cost'.format(index), s_cost)
                    self.push_to_dict('{}_2_adjustment'.format(index), s_adj)
                    self.push_to_dict('{}_2_gain'.format(index), s_gain)

                    sum_trades[ls_key][code]['Proceeds'] += round(s_proceeds)
                    sum_trades[ls_key][code]['Cost'] += round(s_cost)
                    sum_trades[ls_key][code]['Adjustment'] += round(s_adj)
                    sum_trades[ls_key][code]['Gain'] += round(s_gain)

            # code is A, B, or C

            box = code.split('_')[0].lower()
            fill_trades('SHORT', f'short_{box}', 'I')
            fill_trades('LONG', f'long_{box}', 'II')
            return self.d.copy() if not (code in ["A", "D"]) else None

    class Form8959(Form):
        def __init__(self):
            Form.__init__(self, k_8959)

        def build(self):
            self.push_name_ssn()

            # Part I
            self.push_to_dict('1', medicare_wages)
            self.push_sum('4', ['1', '2', '3'])
            self.push_to_dict('5', config['additional_medicare_threshold'])
            self.push_to_dict('6', max(0, self.d['4'] - self.d['5']))
            self.push_to_dict('7', self.d.get('6', 0) * 0.009)
            if '7' in self.d:
                summary_info[f"{self.key} 7 Additional Medicare Tax on Medicare wages"] = self.d['7']

            # Part II
            # 8 self-employment income
            self.push_to_dict('9', config['additional_medicare_threshold'])
            self.push_sum('10', ['4'])
            self.push_to_dict('11', max(0, self.d['9'] - self.d['10']))
            self.push_to_dict('12', max(0, self.d.get('8', 0) - self.d.get('11', 0)))
            self.push_to_dict('13', self.d.get('12', 0) * 0.009)
            if '13' in self.d:
                summary_info[f"{self.key} 13 Additional Medicare Tax on self-employment income"] = self.d['13']

            # Part III - Railroad Retirement Tax Act

            # Part IV
            self.push_sum('18', ['7', '13', '17'])
            summary_info[f"{self.key} 18 Total Additional Medicare Tax"] = self.d['18']
            Form(k_1040s2, get_existing=True).push_to_dict('11', self.d['18'])

            # Part V
            self.push_to_dict('19', medicare_tax)
            self.push_sum('20', ['1'])
            self.push_to_dict('21', self.d['20'] * 0.0145)
            if '21' in self.d:
                summary_info[f"{self.key} 21 Regular Medicare Tax withholding on Medicare wages"] = self.d['21']
            self.push_to_dict('22', max(0, self.d['19'] - self.d['21']))
            if '22' in self.d:
                summary_info[f"{self.key} Additional Medicare Tax withholding on Medicare wages"] = self.d['22']

            self.push_sum('24', ['22', '23'])
            if '24' in self.d:
                summary_info[f"{self.key} 24 Total Additional Medicare Tax withholding"] = self.d['24']
            Form(k_1040, get_existing=True).push_to_dict('25_c', self.d['24'])

    class Form8960(Form):
        def __init__(self):
            Form.__init__(self, k_8960)

        def build(self):
            self.push_name_ssn()

            # Part I - Net Investment Income
            # Line 1: taxable interest (1040 line 2b)
            self.push_to_dict('1', forms_state[k_1040].get('2_b', 0))
            # Line 2: ordinary dividends (1040 line 3b)
            self.push_to_dict('2', forms_state[k_1040].get('3_b', 0))
            # Line 3: annuities
            # Line 4a: rental, royalty, partnership, S corp (Schedule 1 lines 3, 5)
            self.push_to_dict('4_a', 0)
            # Line 4b: adjustment for non-section 1411 trade or business
            self.push_to_dict('4_b', 0)
            self.push_sum('4_c', ['4_a', '4_b'])
            # Line 5a: net gain/loss from disposition of property (1040 line 7)
            self.push_to_dict('5_a', forms_state[k_1040].get('7_value', 0))
            # Line 5b-5c: excluded gains/losses, partnership adjustments
            self.push_sum('5_d', ['5_a', '5_b', '5_c'])
            # Line 6: CFC/PFIC adjustments
            # Line 7: other modifications
            self.push_sum('8', ['1', '2', '3', '4_c', '5_d', '6', '7'])

            # Part II - Investment Expenses
            # Line 9a: investment interest expense (Schedule A line 9)
            # Line 9b: state and local income tax allocable to NII: the part deducted on Schedule A (after the SALT cap)
            # times NII / AGI. Sales tax and the foreign tax credit don't qualify.
            schedule_a = forms_state.get(k_1040sa, {})
            agi = forms_state[k_1040].get('11', 0)
            if schedule_a.get('5_a', 0) > 0 and not d.get('deduct_sales_tax', False) \
                    and self.d.get('8', 0) > 0 and agi > 0:
                income_tax_deducted = schedule_a['5_e'] * schedule_a['5_a'] / schedule_a['5_d']
                self.push_to_dict('9_b', income_tax_deducted * min(1, self.d['8'] / agi))
            # Line 9c: miscellaneous investment expenses (suspended through 2025)
            self.push_sum('9_d', ['9_a', '9_b', '9_c'])
            # Line 10: additional modifications
            self.push_to_dict('11', max(0, self.d.get('8', 0) - self.d.get('9_d', 0) - self.d.get('10', 0)))
            summary_info[f"{self.key} 8 Net investment income"] = self.d.get('8', 0)

            # Part III - Tax Computation (Individuals)
            self.push_to_dict('12', self.d.get('11', 0))
            # Line 13: MAGI (= AGI for simple case, no section 911 or CFC/PFIC)
            self.push_to_dict('13', forms_state[k_1040].get('11', 0))
            self.push_to_dict('14', config['niit_threshold'])
            self.push_to_dict('15', max(0, self.d.get('13', 0) - self.d.get('14', 0)))
            self.push_to_dict('16', min(self.d.get('12', 0), self.d.get('15', 0)))
            niit = rounded(self.d.get('16', 0) * 0.038)
            self.push_to_dict('17', niit)
            summary_info[f"{self.key} 17 Net Investment Income Tax"] = niit
            # Push to Schedule 2 line 12
            Form(k_1040s2, get_existing=True).push_to_dict('12', niit)

    class Worksheet:
        def __init__(self, key, n):
            self.key = key
            self.d = [0. for i in range(n + 1)]
            worksheets[self.key] = self.d

        def build(self):
            raise NotImplementedError()

    class SALTDeductionWorksheet(Worksheet):
        """State and Local Tax Deduction Worksheet (Schedule A line 5e).
        For 2025+: cap is $40k single, phased out by 30% of (MAGI - $500k), floor $10k.
        For 2024: salt_limit == salt_floor == $10k, so worksheet trivially caps at $10k.
        """
        def __init__(self, salt_total):
            Worksheet.__init__(self, w_salt_deduction, 10)
            self.salt_total = salt_total  # Schedule A line 5d
            self.result = 0

        def build(self):
            # If total SALT <= floor, deduction isn't limited - skip worksheet
            if self.salt_total <= config['salt_floor']:
                self.result = self.salt_total
                summary_info[f"{self.key} 10 SALT deduction"] = self.result
                return
            # Line 1: SALT deduction limit
            self.d[1] = config['salt_limit']
            # Line 2: MAGI (Form 1040 line 11b; using AGI since foreign exclusions not supported)
            self.d[2] = forms_state[k_1040]['11']
            # Lines 3a-3e: foreign income exclusions (not supported, 0)
            self.d[4] = self.d[2]
            # Line 5: phaseout threshold
            self.d[5] = config['salt_phaseout_start']
            if self.d[4] > self.d[5]:
                # Line 6: MAGI above threshold
                self.d[6] = self.d[4] - self.d[5]
                # Line 7: 30% phaseout
                self.d[7] = self.d[6] * config['salt_phaseout_rate']
                # Line 8: reduced limit
                self.d[8] = self.d[1] - self.d[7]
                # Line 9: max of reduced limit and floor
                self.d[9] = max(self.d[8], config['salt_floor'])
            else:
                # No phaseout - use full limit
                self.d[9] = self.d[1]
            # Line 10: smaller of limit or actual SALT
            self.d[10] = min(self.d[9], self.salt_total)
            self.result = self.d[10]
            summary_info[f"{self.key} 10 SALT deduction"] = self.result

    class ItemizedDeductionLimitationWorksheet(Worksheet):
        """IRC 68 as amended by OBBBA (2026+): itemized deductions are reduced by 2/37 of the lesser of
        the itemized deductions or the amount by which taxable income (before this limitation,
        increased by itemized deductions) exceeds the start of the 37% bracket.
        PROVISIONAL line layout until the 2026 Schedule A instructions are published.
        """
        def __init__(self, itemized_total):
            Worksheet.__init__(self, w_itemized_limitation, 6)
            self.itemized_total = itemized_total  # Schedule A line 17 before the limitation

        def build(self):
            self.d[1] = self.itemized_total
            # taxable income before the limitation + itemized deductions = AGI - QBI - Schedule 1-A deductions
            self.d[2] = forms_state[k_1040]['11'] - qualified_business_deduction \
                - forms_state.get(k_1040s1a, {}).get('38', 0)
            self.d[3] = config['fed_brackets'][-1]  # start of the 37% bracket, filing-status specific
            self.d[4] = max(0, self.d[2] - self.d[3])
            self.d[5] = min(self.d[1], self.d[4])
            self.d[6] = rounded(self.d[5] * itemized_limitation_rate)
            if self.d[6] > 0:
                summary_info[f"{self.key} 6 Itemized deduction limitation (IRC 68)"] = self.d[6]

    # See IRS Publication 936 - Home Mortgage Interest Deduction
    class MortgageInterestDeductionWorksheet(Worksheet):
        def __init__(self):
            Worksheet.__init__(self, w_mortgage_interest_deduction, 16)

        def build(self):
            interest_paid = 0
            balance_start = 0
            principal_payments = 0
            if "1098" in d:
                for item in d["1098"]:
                    balance_start += item.get("PrincipalBalance", 0)
                    for payment in item.get("Payments", []):
                        interest_paid += payment.get("InterestAmount", 0)
                        principal_payments += payment.get("PrincipalAmount", 0)
            # Part I - Qualified Loan Limit
            self.d[1] = 0  # grandfathered
            self.d[2] = 0  # old
            self.d[3] = 1_000_000  # pre-TCJA grandfathered debt ceiling (IRS Pub 936)
            self.d[4] = max(self.d[1], self.d[3])
            self.d[5] = self.d[1] + self.d[2]
            self.d[6] = min(self.d[4], self.d[5])
            self.d[7] = balance_start - 0.5 * principal_payments  # average balance
            self.d[8] = config['mortgage_limit']
            self.d[9] = max(self.d[6], self.d[8])
            self.d[10] = self.d[6] + self.d[7]
            self.d[11] = min(self.d[9], self.d[10])
            summary_info[f"{self.key} 11 Qualified loan limit for {year}"] = self.d[11]

            # Part II - Deductible Home Mortgage Interest
            self.d[12] = self.d[1] + self.d[2] + self.d[7]

            self.d[13] = interest_paid
            if self.d[11] >= self.d[12]:
                # All interest deductible
                Form(k_1040sa, get_existing=True).push_to_dict('8_a', self.d[13])
                summary_info[f"{self.key} 13 All Interest Deductible for {year}"] = self.d[13]
                return

            # Partial deduction - prorate by qualified loan ratio
            self.d[14] = rounded(self.d[11] / self.d[12], 3)
            self.d[15] = self.d[13] * self.d[14]
            Form(k_1040sa, get_existing=True).push_to_dict('8_a', self.d[15])
            summary_info[f"{self.key} 15 Deductible Home Mortgage Interest for {year}"] = self.d[15]
            self.d[16] = self.d[13] - self.d[15]
            summary_info[f"{self.key} 16 Personal (not Deductible) Interest for {year}"] = self.d[16]

    class CapitalLossCarryoverWorksheet(Worksheet):
        def __init__(self):
            Worksheet.__init__(self, w_capital_loss_carryover, 13)

        def build(self):
            if prior_year is None:
                return
            self.d[1] = prior_year['taxable_income']
            self.d[2] = max(0., prior_year['schedule_d_loss_deduction'])  # sign flip
            self.d[3] = max(0., self.d[1] + self.d[2])
            self.d[4] = min(self.d[2], self.d[3])
            if prior_year['schedule_d_net_short_term'] < 0:
                self.d[5] = max(0, -prior_year['schedule_d_net_short_term'])
                self.d[6] = max(0, prior_year['schedule_d_net_long_term'])
                self.d[7] = self.d[4] + self.d[6]
                self.d[8] = max(0., self.d[5] - self.d[7])  # enter this in D 6
                # loss as positive number
                summary_info[f"{self.key} 8 Short-term capital loss carryover for {year}"] = self.d[8]
            if prior_year['schedule_d_net_long_term'] < 0:  # it's ok to repeat
                self.d[9] = max(0., -prior_year['schedule_d_net_long_term'])
                self.d[10] = max(0., prior_year['schedule_d_net_short_term'])
                self.d[11] = max(0., self.d[4] - self.d[5])
                self.d[12] = self.d[10] + self.d[11]
                self.d[13] = max(0., self.d[9] - self.d[12])  # enter in D 14
                # loss as positive number
                summary_info[f"{self.key} 13 Long-term capital loss carryover for {year}"] = self.d[13]
            Form(k_1040sd, get_existing=True).push_to_dict('6', self.d[8])
            Form(k_1040sd, get_existing=True).push_to_dict('14', self.d[13])

    class QualifiedDividendsCapitalGainTaxWorksheet(Worksheet):
        def __init__(self):
            Worksheet.__init__(self, w_qualified_dividends_and_capital_gains, 25)

        def build(self):
            self.d[1] = forms_state[k_1040]['15']  # except if foreign earned income
            self.d[2] = forms_state[k_1040].get('3_a', 0)
            if schedule_d_filed:
                self.d[3] = max(0, min(forms_state[k_1040sd]['15'], forms_state[k_1040sd]['16']))
            else:
                self.d[3] = forms_state[k_1040].get('7_value', 0)  # capital gain distributions (no Schedule D)
            self.d[4] = self.d[2] + self.d[3]
            self.d[5] = max(0., self.d[1] - self.d[4])
            self.d[6] = config['qualified_div_0pct']  # filing-status specific
            self.d[7] = min(self.d[1], self.d[6])
            self.d[8] = min(self.d[5], self.d[7])
            self.d[9] = self.d[7] - self.d[8]  # taxed 0%
            self.d[10] = min(self.d[1], self.d[4])
            self.d[11] = self.d[9]
            self.d[12] = self.d[10] - self.d[11]
            self.d[13] = config['qualified_div_20pct']  # filing-status specific
            self.d[14] = min(self.d[1], self.d[13])
            self.d[15] = self.d[5] + self.d[9]
            self.d[16] = max(0., self.d[14] - self.d[15])
            self.d[17] = min(self.d[12], self.d[16])
            self.d[18] = self.d[17] * 0.15
            self.d[19] = self.d[9] + self.d[17]
            self.d[20] = self.d[10] - self.d[19]
            self.d[21] = self.d[20] * 0.20
            self.d[22] = computation(amount=self.d[5])
            self.d[23] = self.d[18] + self.d[21] + self.d[22]
            self.d[24] = computation(self.d[1])
            self.d[25] = min(self.d[23], self.d[24])
            summary_info[f"{self.key} 25 Tax on all taxable income"] = self.d[25]
            Form(k_1040, get_existing=True).push_to_dict('16', self.d[25])
            # also 2555 if foreign earned income

    class ShouldFill6251Worksheet(Worksheet):
        def __init__(self):
            Worksheet.__init__(self, w_should_fill_6251, 13)
            self.fill6251 = None

        def build(self):
            # IRS 2024 instructions: any Form 6251 lines 2c-3 adjustment requires filling Form 6251
            if any(k != '2b' and v != 0 for k, v in _parse_amt_adjustments(d).items()):
                self.fill6251 = True
                summary_info[f"{self.key} Should fill 6251"] = self.fill6251
                return
            # Line 1-3: if itemizing, start from taxable income + SALT add-back;
            # otherwise start from AGI (standard deduction not allowed for AMT)
            itemized = k_1040sa in forms_state
            if itemized:
                self.d[1] = forms_state[k_1040]['15']
                self.d[2] = forms_state[k_1040sa]['7']
                # IRC 68 limitation (2026+) is not an AMT deduction limit: take it back out
                self.d[3] = self.d[1] + self.d[2] - itemized_limitation_reduction()
            else:
                self.d[3] = forms_state[k_1040]['11']
            self.d[4] = forms_state[k_1040s1].get('1', 0) \
                + forms_state[k_1040s1].get('8_z', 0) \
                if k_1040s1 in forms_state else 0
            self.d[5] = self.d[3] - self.d[4]
            self.d[6] = config['should_fill_6251_exemption']  # filing-status specific
            if self.d[5] <= self.d[6]:
                self.fill6251 = False
                summary_info[f"{self.key} Should fill 6251"] = self.fill6251
                return
            self.d[7] = self.d[5] - self.d[6]
            self.d[8] = config['should_fill_6251_phaseout']  # filing-status specific
            if self.d[5] <= self.d[8]:
                self.d[9] = 0
                self.d[11] = self.d[7]
            else:
                self.d[9] = self.d[5] - self.d[8]
                self.d[10] = min(self.d[9] * amt_phaseout_rate, self.d[6])
                self.d[11] = self.d[7] + self.d[10]
            if self.d[11] >= config['should_fill_6251_28pct']:  # same for single and MFJ (MFS is half)
                self.fill6251 = True
                summary_info[f"{self.key} Should fill 6251"] = self.fill6251
                return
            self.d[12] = self.d[11] * 0.26
            self.d[13] = forms_state[k_1040]['16'] \
                + forms_state[k_1040s2].get('1_z', 0)
            self.fill6251 = (self.d[13] < self.d[12])
            summary_info[f"{self.key} Should fill 6251"] = self.fill6251

    class FormIT201(Form):
        def __init__(self):
            Form.__init__(self, k_it201)

        def build(self):
            self.push_to_dict('1', forms_state[k_1040].get('1_z', 0))
            self.push_to_dict('2', forms_state[k_1040].get('2_b', 0))
            self.push_to_dict('3', forms_state[k_1040].get('3_b', 0))
            self.push_to_dict('7', forms_state[k_1040].get('7_value', 0))
            self.push_to_dict('9', forms_state[k_1040].get('4_b', 0))  # taxable IRA distributions
            self.push_to_dict('10', forms_state[k_1040].get('5_b', 0))  # taxable pensions and annuities
            # line 29: NY pension and annuity income exclusion (up to $20,000 per eligible person age 59 1/2+)
            cutoff_59_half = f"{int(year) - 59}-06-30"
            eligible_owners = set()
            if d.get('birth_date', '9999-12-31') <= cutoff_59_half:
                eligible_owners.add('self')
            if married_filing_jointly and spouse.get('birth_date', '9999-12-31') <= cutoff_59_half:
                eligible_owners.add('spouse')
            if eligible_owners and retirement_distributions:
                taxable_by_owner = {}
                ira_gross_total = sum(r['GrossDistribution'] for r in retirement_distributions if r.get('IRA', False))
                ira_taxable_total = forms_state[k_1040].get('4_b', 0)
                for r in retirement_distributions:
                    owner = r.get('Owner', 'self')
                    if owner not in eligible_owners:
                        continue
                    if r.get('IRA', False) and has_form_8606 and ira_gross_total > 0:
                        amt = ira_taxable_total * (r['GrossDistribution'] / ira_gross_total)
                    else:
                        amt = r.get('TaxableAmount', 0)
                    taxable_by_owner[owner] = taxable_by_owner.get(owner, 0) + amt
                pension_exclusion = sum(min(20_000, amt) for amt in taxable_by_owner.values())
                self.push_to_dict('29', pension_exclusion)
                if pension_exclusion > 0:
                    summary_info[f"{self.key} 29 Pension and annuity income exclusion"] = rounded(pension_exclusion)
            # line 4: taxable state refund, subtracted again on line 25
            self.push_to_dict('4', state_refund_taxable)
            self.push_to_dict('25', state_refund_taxable)
            self.push_to_dict('14', unemployment)
            # line 16: other income = federal Schedule 1 additional income (1040 line 8) not reported on lines 4 and 14,
            # e.g. taxable HSA
            self.push_to_dict('16', forms_state[k_1040].get('8', 0) - unemployment - rounded(state_refund_taxable))
            self.push_sum('17', ['1', '2', '3', '4', '7', '9', '10', '14', '16'])
            # line 18: total federal adjustments to income (1040 line 10), e.g. HSA deduction
            self.push_to_dict('18', forms_state[k_1040].get('10', 0))
            self.push_to_dict('19', self.d.get('17', 0) - self.d.get('18', 0))
            # line 28: interest on U.S. government bonds (subtracted from NY income)
            # TreasuryDirect interest (by institution name) + broker-reported amounts
            if has_1099:
                treasury_interest = sum(
                    i.get('Interest', 0) for i in d['1099']
                    if i.get('Institution') == 'Department of the Treasury'
                )
                broker_bonds = sum(i.get('InterestBondsObligations', 0) for i in d['1099'])
                us_govt_interest = treasury_interest + broker_bonds
                self.push_to_dict('28', us_govt_interest)
                if us_govt_interest > 0:
                    summary_info[f"{self.key} 28 US government bond interest"] = us_govt_interest
            self.push_sum('24', ['19', '20', '21', '22', '23'])  # additions
            self.push_sum('32', ['25', '26', '27', '28', '29', '30', '31'])  # subtractions
            self.push_to_dict('33', self.d.get('24', 0) - self.d.get('32', 0))
            if '33' in self.d:
                summary_info[f"{self.key} 33 New York adjusted gross income"] = self.d['33']
            standard_deduction_ny = config['ny_standard_deduction']
            FormIT196().build()
            itemized_deduction_ny = forms_state[k_it196].get('49', 0)
            if itemized_deduction_ny > standard_deduction_ny:
                self.push_to_dict('34', itemized_deduction_ny)
            else:
                self.push_to_dict('34', standard_deduction_ny)
                del forms_state[k_it196]
                summary_info.pop(f"{k_it196} 18b NY charitable gifts below the AGI floor", None)
            if '34' in self.d:
                summary_info[f"{self.key} 34 Standard/Itemized deduction"] = self.d['34']
            self.push_to_dict('35', max(0, self.d.get('33', 0) - self.d.get('34', 0)))
            ny_exemptions = 1_000 * len(dependents)
            self.push_to_dict('36', ny_exemptions)
            if ny_exemptions > 0:
                summary_info[f"{self.key} 36 Dependent exemptions"] = ny_exemptions
            self.push_to_dict('37', max(0, self.d.get('35', 0) - self.d.get('36', 0)))
            if '37' in self.d:
                summary_info[f"{self.key} 37 Taxable income"] = self.d['37']
            self.push_sum('38', ['37'])
            computed_tax_ny = computation_ny(amount=self.d.get('38', 0))
            summary_info[f"{self.key} 39 Tax pre-Recapture"] = computed_tax_ny
            recapture_amount_ny = computation_ny_recapture(amount=self.d['38'], gross=self.d['33'], exact=exact)
            computed_tax_ny_full = computed_tax_ny + recapture_amount_ny
            summary_info[f"{self.key} 39 Tax post-Recapture"] = computed_tax_ny_full
            self.push_to_dict('39', computed_tax_ny_full)
            self.push_sum('43', ['40', '41', '42'])
            self.push_to_dict('44', self.d.get('39', 0) - self.d.get('43', 0))
            self.push_sum('46', ['44', '45'])
            if '46' in self.d:
                summary_info[f"{self.key} 46 Total New York State taxes"] = self.d['46']

            self.push_sum('47', ['38'])
            self.push_to_dict('47a', computation_nyc(amount=self.d.get('47', 0)))
            self.push_to_dict('49', max(0, self.d.get('47a', 0) - self.d.get('48', 0)))
            self.push_sum('52', ['49', '50', '51'])
            self.push_to_dict('54', max(0, self.d.get('52', 0) - self.d.get('53', 0)))
            self.push_sum('58', ['54', '54e', '55', '56', '57'])
            if '58' in self.d:
                summary_info[
                    f"{self.key} 58 Total New York City and Yonkers taxes / surcharges and MCTMT"
                ] = self.d['58']
            if '59' in self.d:
                summary_info[f"{self.key} 59 Sales or use tax"] = self.d['59']
            if '60' in self.d:
                summary_info[f"{self.key} 60 Voluntary contributions"] = self.d['60']
            self.push_sum('61', ['46', '58', '59', '60'])
            if '61' in self.d:
                summary_info[
                    (f"{self.key} 61 "
                     f"Total New York State, New York City, Yonkers, "
                     f"and sales or use taxes, MCTMT, and voluntary contributions"
                     )] = self.d['61']

            self.push_sum('62', ['61'])

            # fixed school tax credit (eligibility based on income = line 19)
            income_for_school_credit = self.d['19']
            fixed_school_tax = config['nyc_school_fixed_credit'] if income_for_school_credit <= 250_000 else 0
            self.push_to_dict('69', fixed_school_tax)
            # school tax rate reduction (eligibility on income, calculation on city taxable income)
            city_taxable_income = self.d.get('47', 0)
            rate_reduction_threshold = config['nyc_school_rate_reduction_threshold']
            if income_for_school_credit <= 500_000:
                school_tax_reduction = city_taxable_income * 0.00171 \
                    if city_taxable_income <= rate_reduction_threshold \
                    else config['nyc_school_rate_reduction_base'] \
                    + (city_taxable_income - rate_reduction_threshold) * 0.00228
            else:
                school_tax_reduction = 0
            self.push_to_dict('69a', school_tax_reduction)

            self.push_to_dict('72', state_tax)
            self.push_to_dict('73', local_tax)

            estimated_payments_ny = 0
            if "EstimatedIncomeTax" in d:
                if "State" in d["EstimatedIncomeTax"]:
                    for line in d["EstimatedIncomeTax"]["State"]:
                        estimated_payments_ny += line["Amount"]
            self.push_to_dict('75', estimated_payments_ny)

            self.push_sum('76', [
                '63', '64', '65', '66', '67', '68', '69', '69a',
                '70', '71', '72', '73', '74', '75',
            ])

            if '76' in self.d:
                summary_info[f"{self.key} 76 Total Payments"] = self.d['76']

            if self.d.get('76', 0) > self.d.get('62', 0):
                self.push_to_dict('77', max(0, self.d.get('76', 0) - self.d.get('62', 0)))
                if '77' in self.d:
                    summary_info[f"{self.key} 77 overpaid"] = self.d['77']
                self.push_to_dict('78', max(0, self.d.get('77', 0) - self.d.get('79', 0)))
                if '78' in self.d:
                    summary_info[f"{self.key} 78 Refund"] = self.d['78']
                self.push_to_dict('78b', max(0, self.d.get('78', 0) - self.d.get('78a', 0)))
            else:
                self.push_to_dict('80', max(0, self.d.get('62', 0) - self.d.get('76', 0)))
                if '80' in self.d:
                    summary_info[f"{self.key} 80 owe"] = self.d['80']

    class FormIT196(Form):
        def __init__(self):
            Form.__init__(self, k_it196)

        def build(self):
            self.d['name'] = return_names()

            # medical and dental
            self.push_to_dict('1', d.get('medical_expenses', 0))
            self.push_to_dict('2', forms_state[k_it201]['19'])
            self.push_to_dict('3', self.d['2'] * 0.10)
            self.push_to_dict('4', max(0, self.d.get('1', 0) - self.d['3']))

            # taxes (NY has no SALT cap)
            self.push_to_dict('5', state_local_income_tax_paid)
            # line 6: real estate taxes (same as federal Sch A line 5c)
            property_tax = 0
            if "Other" in d:
                for line in d["Other"]:
                    property_tax += line.get("PropertyTax", 0)
            self.push_to_dict('6', property_tax)
            # line 7: personal property taxes (co-op state taxes)
            property_tax_state = 0
            if "Other" in d:
                for line in d["Other"]:
                    property_tax_state += line.get("CoopStateTaxes", 0)
            self.push_to_dict('7', property_tax_state)

            self.push_sum('9', ['5', '6', '7', '8'])

            # interest: NY uses pre-TCJA $1M mortgage limit, not federal $750k
            # worksheet line 3 has the same $1M value, but config is the source of truth
            if w_mortgage_interest_deduction in worksheets:
                if worksheets[w_mortgage_interest_deduction][12] <= config['ny_mortgage_limit']:
                    self.push_to_dict('10', worksheets[w_mortgage_interest_deduction][13])
                else:
                    self.push_to_dict('10', worksheets[w_mortgage_interest_deduction][13]
                                      * config['ny_mortgage_limit']
                                      / worksheets[w_mortgage_interest_deduction][12])
            self.push_sum('15', ['10', '11', '12', '14'])

            # gifts (IT-196 lines 16-19; 2026+: 16a cash, 16c non-cash, 16d carryover, 17 sum, 18a/18b 0.5% floor, 19 net)
            charitable_entries = d.get('Charitable', [])
            charitable_cash = sum(c.get('Amount', 0) for c in charitable_entries if c.get('Type', 'cash') != 'non_cash')
            charitable_non_cash = sum(c.get('Amount', 0) for c in charitable_entries if c.get('Type', 'cash') == 'non_cash')
            charitable_carryover = d.get('charitable_carryover', (prior_year or {}).get('charitable_carryover', 0))
            self.push_to_dict('16_value', charitable_cash)
            self.push_to_dict('17', charitable_non_cash)
            self.push_to_dict('18', charitable_carryover)
            self.push_sum('19', ['16_value', '17', '18'])
            if ny_charitable_agi_floor_rate and self.d.get('19', 0) > 0:
                ny_charitable_total = self.d['19']
                self.push_to_dict('17_total', ny_charitable_total)
                self.push_to_dict('18_a', forms_state[k_it201]['19'])
                ny_charitable_floor_raw = forms_state[k_it201]['19'] * ny_charitable_agi_floor_rate
                self.push_to_dict('18_b', ny_charitable_floor_raw)
                ny_charitable_floor = min(ny_charitable_total, ny_charitable_floor_raw)
                summary_info[f"{self.key} 18b NY charitable gifts below the AGI floor"] = round(ny_charitable_floor)
                self.d['19'] = rounded(ny_charitable_total - ny_charitable_floor)

            # casualty - theft 20

            # line 40
            NYLine40TotalItemizedDeductionsWorksheet().build()

            # adjustments
            NYLine41ItemizedDeductionsSubtractionsWorksheet().build()
            self.push_to_dict('42', self.d['40'] - self.d['41'])
            # 44
            self.push_sum('45', ['42', '43', '44'])
            # 46: itemized deduction adjustment (NYAGI-dependent)
            ny_agi = forms_state[k_it201]['33']
            NYLine46ItemizedDeductionsAdjustmentWorksheet().build()
            # 47: itemized deduction after adjustment
            if ny_agi <= 100_000:
                self.push_to_dict('47', self.d['45'])
            elif ny_agi <= 1_000_000:
                self.push_to_dict('47', self.d['45'] - self.d.get('46', 0))
            elif ny_agi <= 10_000_000:
                self.push_to_dict('47', self.d.get('19', 0) * 0.50)
            else:
                self.push_to_dict('47', self.d.get('19', 0) * 0.25)
            # 48
            self.push_sum('49', ['47', '48'])

            summary_info[f"{self.key} 49 NY State Itemized Deductions"] = self.d['49']

    class NYLine40TotalItemizedDeductionsWorksheet(Worksheet):
        def __init__(self):
            Worksheet.__init__(self, w_ny_line40_itemized_deductions, 10)

        def build(self):
            line1 = sum(forms_state[k_it196].get(entry, 0) for entry in ['4', '9', '15', '19', '20', '28', '39'])
            # 2026 IT-196-I removed qualified contributions (old line 16a) from Line 40 worksheet line 2
            line2_keys = ['4', '14', '20', '29', '30', '37'] if ny_charitable_agi_floor_rate else [
                '4', '14', '16_value', '20', '29', '30', '37'
            ]
            line2 = sum(forms_state[k_it196].get(entry, 0) for entry in line2_keys)
            self.d[1] = line1
            self.d[2] = line2
            if line1 <= line2:
                summary_info[f"{self.key} 10 Total itemized deductions"] = self.d[1]
                Form(k_it196, get_existing=True).push_to_dict('40', self.d[1])
                return
            self.d[3] = self.d[1] - self.d[2]
            self.d[4] = self.d[3] * 0.80
            self.d[5] = forms_state[k_it201]['19']  # federal AGI
            self.d[6] = config['ny_itemized_deduction_threshold']  # filing-status specific
            if self.d[6] >= self.d[5]:
                summary_info[f"{self.key} 10 Total itemized deductions"] = self.d[1]
                Form(k_it196, get_existing=True).push_to_dict('40', self.d[1])
                return
            self.d[7] = self.d[5] - self.d[6]
            self.d[8] = self.d[7] * 0.03
            self.d[9] = min(self.d[4], self.d[8])
            self.d[10] = max(0., self.d[1] - self.d[9])
            summary_info[f"{self.key} 10 Total itemized deductions"] = self.d[10]
            Form(k_it196, get_existing=True).push_to_dict('40', self.d[10])

    class NYLine41ItemizedDeductionsSubtractionsWorksheet(Worksheet):
        def __init__(self):
            Worksheet.__init__(self, w_ny_line41_itemized_deductions_subtractions, 11)

        def build(self):
            federal_agi = forms_state[k_it201]['19']  # federal AGI
            # subtraction A: state/local income tax (line 5) + foreign tax (line 8)
            taxes_subtracted = forms_state[k_it196].get('5', 0) + forms_state[k_it196].get('8', 0)
            if federal_agi <= config['ny_itemized_deduction_threshold']:
                Form(k_it196, get_existing=True).push_to_dict('41', taxes_subtracted)
                return

            # no reduction was applied in Line 40 worksheet (line1 <= line2)
            if worksheets[w_ny_line40_itemized_deductions][1] <= worksheets[w_ny_line40_itemized_deductions][2]:
                Form(k_it196, get_existing=True).push_to_dict('41', taxes_subtracted)
                return

            self.d[1] = worksheets[w_ny_line40_itemized_deductions][9]
            self.d[2] = worksheets[w_ny_line40_itemized_deductions][3]
            self.d[3] = rounded(self.d[1] / self.d[2], 4)
            self.d[4] = taxes_subtracted
            self.d[5] = 0  # B,C
            self.d[6] = self.d[4] + self.d[5]
            self.d[7] = self.d[3] * self.d[6]
            self.d[8] = self.d[6] - self.d[7]
            self.d[9] = 0  # D,E
            self.d[10] = 0  # long-term care
            self.d[11] = self.d[8] + self.d[9] + self.d[10]
            summary_info[f"{self.key} NY Worksheet2 Line 41 - Itemized Deduction Subtractions"] = self.d[11]
            Form(k_it196, get_existing=True).push_to_dict('41', self.d[11])

    class NYLine46ItemizedDeductionsAdjustmentWorksheet(Worksheet):
        def __init__(self):
            Worksheet.__init__(self, w_ny_line46_itemized_deduction_adjustments, 7)

        def build(self):
            ny_agi = forms_state[k_it201]['33']
            line_45 = forms_state[k_it196].get('45', 0)
            # worksheet 3 line 2: $100,000 single, $200,000 MFJ
            adjustment_start = config['ny_itemized_adjustment_start']
            if ny_agi <= adjustment_start:
                return
            if ny_agi > 1_000_000:
                # line 47 uses a different formula; no line 46 needed
                return
            if ny_agi <= 475_000:
                # Worksheet 3: phase-in from 0% to 25%
                excess = min(ny_agi - adjustment_start, 50_000)
                fraction = rounded(excess / 50_000, 4)
                adjustment = fraction * line_45 * 0.25
            elif ny_agi <= 525_000:
                # Worksheet 4: phase-in from 25% to 50%
                excess = min(ny_agi - 475_000, 50_000)
                fraction = rounded(excess / 50_000, 4)
                adjustment = line_45 * 0.25 + fraction * line_45 * 0.25
            else:
                # NYAGI $525k-$1M: flat 50%
                adjustment = line_45 * 0.50
            # store worksheet values for auditability
            self.d[1] = ny_agi
            self.d[7] = adjustment
            summary_info[f"{self.key} NY Worksheet3 Line 46 - Itemized Deduction Adjustment"] = adjustment
            Form(k_it196, get_existing=True).push_to_dict('46', adjustment)

    state_form = FormIT201()

    if d['resident']:
        Form1040().build()  # one other version for NR
    else:
        logger.error("Non-resident not yet implemented")
        # Form1040NR().build()  # one other version for NR

    state_form.build()  # asynchronous for US Treasury Interest

    def required_annual_payment():
        """Form 2210 Part I: whether an underpayment penalty can apply. The penalty itself isn't computed: it depends on
        the payment dates and quarterly interest rates, and the IRS figures it when Form 1040 line 38 is left blank."""
        f1040 = forms_state[k_1040]
        current_tax = f1040.get('24', 0) - f1040.get('28', 0)  # line 4: total tax minus refundable credits
        withholding = f1040.get('25_d', 0) + f1040.get('31', 0)  # line 6
        if current_tax - withholding < 1_000:  # line 7
            return
        required = 0.90 * current_tax  # line 5
        if prior_year is not None and 'total_tax' in prior_year:
            high_income = prior_year['adjusted_gross_income'] > \
                (75_000 if filing_status == 'married_filing_separately' else 150_000)
            required = min(required, prior_year['total_tax'] * (1.10 if high_income else 1.00))  # lines 8, 9
        if withholding >= required:
            return
        worksheets[w_required_annual_payment] = {
            '4_current_tax': rounded(current_tax),
            '6_withholding': rounded(withholding),
            '9_required_annual_payment': rounded(required),
            'estimated_payments': f1040.get('26', 0),
        }
        shortfall = required - withholding - f1040.get('26', 0)
        summary_info[f"{w_required_annual_payment} 9 Required annual payment (Form 2210)"] = rounded(required)
        if shortfall > 0:
            summary_info[f"{w_required_annual_payment} Short of the required payment, penalty possible"] = rounded(shortfall)

    if d['resident']:
        required_annual_payment()

    # forms_state[k_1040]['married_filling_separately'] = True

    # Foreign tax credit carryforward (Form 1116 Schedule B remaining buckets)
    foreign_tax_carryforward = max(0, round(sum(b['Amount'] for b in remaining_ftc_carryovers)))

    carryover = {
        'taxable_income': forms_state[k_1040].get('15', 0),
        'schedule_d_net_short_term': forms_state.get(k_1040sd, {}).get('7', 0),
        'schedule_d_net_long_term': forms_state.get(k_1040sd, {}).get('15', 0),
        'schedule_d_loss_deduction': forms_state.get(k_1040sd, {}).get('21', 0),
        'foreign_tax_credit_carryforward': foreign_tax_carryforward,
        # next year's Form 2210 line 8 and state refund worksheet
        'adjusted_gross_income': forms_state[k_1040].get('11', 0),
        'total_tax': forms_state[k_1040].get('24', 0),
        'itemized_deductions': forms_state.get(k_1040sa, {}).get('17', 0),  # 0 with the standard deduction
        'standard_deduction': standard_deduction,
        'salt_paid': forms_state.get(k_1040sa, {}).get('5_d', 0),
        'salt_deduction': forms_state.get(k_1040sa, {}).get('5_e', 0),
    }
    if remaining_ftc_carryovers:
        carryover['foreign_tax_carryovers'] = remaining_ftc_carryovers
    if k_8606 in forms_state and forms_state[k_8606].get('14', 0) > 0:
        carryover['ira_basis'] = round(forms_state[k_8606]['14'])

    field_maps = config.get('field_maps')
    if field_maps:
        apply_field_maps(forms_state, field_maps)

    return forms_state, worksheets, summary_info, carryover
