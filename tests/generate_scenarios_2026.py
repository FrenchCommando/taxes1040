"""Generate 2026 test scenario input files and their expected outputs.

Federal and NY/NYC amounts are final; a few rules are provisional. See forms/2026/notes.md.

Reuses scenario inputs from generate_scenarios_2025.py (dates inside inputs are cosmetic, except those of
state estimated payments, which decide the year of the deduction) and adds
scenarios for the 2026 law changes.

Scenarios:
    w2_only                     - single filer, W2 wages only
    itemized_wins               - single filer, itemized deductions beat standard deduction
    amt_exemption_phaseout      - AMT exemption phased out at 50% above $500k (was 25% above $626k)
    high_income_ny              - AGI > $640,600: IRC 68 limitation, 0.5% charitable floor, AMT add-back
    hsa_contribution            - HSA self-only ($4,400 limit in 2026)
    mfj_two_w2                  - married filing jointly, one W2 each, standard deduction
    mfj_high_income             - MFJ: Additional Medicare Tax, NIIT, itemized, 0.5% charitable floor
    mfj_hsa_family              - MFJ HSA family coverage limit ($8,750 in 2026)
    mfj_capital_loss            - MFJ capital loss limited to $3,000
    excess_social_security / mfj_excess_social_security - Schedule 3 line 11 at this year's max
    hsa_nonmedical_distribution - HSA income + 20% additional tax (Schedule 2 line 17c)
    amt_owed / amt_foreign_tax_credit - AMT owed, with and without foreign tax credit
    schedule_1a_* / mfj_schedule_1a_seniors - Schedule 1-A deductions (2026 senior cutoff 1962-01-02)
    charitable_nonitemizer      - single, standard deduction + cash gifts ($1,000 cap, DAF excluded)
    mfj_charitable_nonitemizer  - MFJ, standard deduction + cash gifts ($2,000 cap)
    roth_in_plan_conversion     - 401(k) in-plan Roth conversion (1099-R code G) + rollover to Roth IRA (code H)
    mfj_unemployment_roth_conversion - MFJ, NY unemployment (1099-G) + in-plan Roth conversion
    itemized_state_estimated_payments - NY estimated payments deducted in the year they are paid
    long_term_gain_no_dividends - capital gain rates apply without qualified dividends
    espp_sale                   - ESPP discount on line 1h and in the basis (code B), Form 8960 line 9b
    state_refund_and_prior_year_tax - taxable state refund (Schedule 1 line 1), last year's NY tax paid this year
    mfj_senior_blind            - additional standard deduction for age 65+ and blindness

Run: python tests/generate_scenarios_2026.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from tests.test_computation import load_scenario_input
from tests.generate_scenarios_2025 import SCENARIOS as SCENARIOS_2025, BASE_W2, MFJ, SPOUSE_W2
from computation.forms_core_2026 import fill_taxes_2026

SCENARIOS_DIR = os.path.join(os.path.dirname(__file__), 'scenarios', '2026')

SCENARIO_NAMES = [
    'w2_only',
    'itemized_wins',
    'amt_exemption_phaseout',
    'high_income_ny',
    'mfj_two_w2',
    'mfj_high_income',
    'excess_social_security',
    'mfj_excess_social_security',
    'hsa_nonmedical_distribution',
    'amt_owed',
    'amt_foreign_tax_credit',
    'schedule_1a_tips_overtime',
    'schedule_1a_phaseout',
    'mfj_schedule_1a_seniors',
    'mfj_capital_loss',
    'noncash_charitable_carryover',
    'amt_iso_spread',
    'foreign_tax_qdcg_carryover',
    'form_8606_backdoor_roth',
    'hoh_dependents',
    'mfs_restrictions',
]

SCENARIOS = {name: SCENARIOS_2025[name] for name in SCENARIO_NAMES}
SCENARIOS['hsa_contribution'] = {
    **SCENARIOS_2025['hsa_contribution'],
    'health_savings_account_contributions': 4400,  # 2026 self-only limit (2025 scenario uses its $4,300)
}
SCENARIOS['mfj_hsa_family'] = {
    **SCENARIOS_2025['mfj_hsa_family'],
    'health_savings_account_contributions': 7750,  # $8,750 family limit - $1,000 employer
}
SCENARIOS['charitable_nonitemizer'] = {
    # $1,500 of cash gifts, $600 of it to a donor-advised fund: deduction is min($900, $1,000)
    "W2": [BASE_W2],
    "Charitable": [
        {"Entity": "Red Cross", "Amount": 900},
        {"Entity": "Brokerage Charitable Fund", "Amount": 600, "DonorAdvisedFund": True},
    ],
}
SCENARIOS['roth_in_plan_conversion'] = {
    # pre-tax 401(k) converted in-plan (code G, fully taxable), then the Roth 401(k) moved to a Roth IRA
    # (code H, not taxable): both on lines 5a/5b with the rollover box checked
    "W2": [BASE_W2],
    "1099R": [
        {"Payer": "401k Plan", "GrossDistribution": 50000, "TaxableAmount": 50000, "DistributionCode": "G",
         "Federal_tax": 5000},
        {"Payer": "401k Plan", "GrossDistribution": 50000, "TaxableAmount": 0, "DistributionCode": "H"},
    ],
}
SCENARIOS['mfj_unemployment_roth_conversion'] = {
    # NY unemployment (1099-G) on Schedule 1 line 7 / IT-201 line 14, plus a 401(k) in-plan Roth conversion
    **MFJ,
    "W2": [BASE_W2, SPOUSE_W2],
    "1099G": [
        {"Payer": "NYS Department of Labor", "Owner": "spouse", "Unemployment": 12000,
         "Federal_tax": 1200, "State_tax": 300},
    ],
    "1099R": [
        {"Payer": "401k Plan", "GrossDistribution": 30000, "TaxableAmount": 30000, "DistributionCode": "G"},
    ],
}
SCENARIOS['itemized_state_estimated_payments'] = {
    # itemized_wins + NY estimated payments: the December one is deducted this year, the January one is not
    **SCENARIOS_2025['itemized_wins'],
    "EstimatedIncomeTax": {
        "State": [
            {"Date": "2026/12/30", "Amount": 5000},
            {"Date": "2027/01/15", "Amount": 3000},
        ],
    },
}
SCENARIOS['long_term_gain_no_dividends'] = {
    # net long-term gain without qualified dividends still gets the capital gain rates
    "W2": [BASE_W2],
    "1099": [
        {
            "Institution": "Broker",
            "Trades": [
                {
                    "SalesDescription": "STOCK", "Shares": "100",
                    "DateAcquired": "2024/01/10", "DateSold": "2026/12/30",
                    "WashSaleCode": "", "WashSaleValue": 0,
                    "Proceeds": 50000, "Cost": 30000, "LongShort": "LONG", "FormCode": "D",
                },
            ],
        },
    ],
}
SCENARIOS['espp_sale'] = {
    # covered ESPP shares: $1,500 of the gain is pay (line 1h), added to the basis on Form 8949 with code B
    # (Schedule D line 8b); itemizing with NIIT, so state tax is allocated to investment income (Form 8960 line 9b)
    **SCENARIOS_2025['itemized_wins'],
    "W2": [{**BASE_W2, "Wages": 250000, "State_tax": 15000, "Local_tax": 8000}],
    "1099": [
        {
            "Institution": "Broker",
            "Trades": [
                {
                    "SalesDescription": "ESPP STOCK", "Shares": "200",
                    "DateAcquired": "2018/06/30", "DateSold": "2026/12/30",
                    "Proceeds": 18000, "Cost": 8500, "LongShort": "LONG", "FormCode": "D",
                    "OrdinaryIncome": 1500,
                },
            ],
        },
    ],
}
SCENARIOS['state_refund_and_prior_year_tax'] = {
    # 1099-G box 2 refund of $2,000, $500 of it above last year's SALT cap: $1,500 taxable, not taxed by NY or the AMT;
    # last year's NY estimated tax paid in January is deducted this year
    **SCENARIOS_2025['itemized_wins'],
    "1099G": [{"Payer": "NYS Department of Taxation and Finance", "StateRefund": 2000}],
    "PriorYearStateTaxPaid": [{"Date": "2026/01/15", "Amount": 1000}],
    "prior_year": {
        "taxable_income": 150000, "schedule_d_net_short_term": 0, "schedule_d_net_long_term": 0,
        "schedule_d_loss_deduction": 0, "adjusted_gross_income": 210000, "total_tax": 28000,
        "itemized_deductions": 64000, "standard_deduction": 15750, "salt_paid": 40500, "salt_deduction": 40000,
    },
}
SCENARIOS['mfj_senior_blind'] = {
    # both 65+ and the spouse blind: 3 boxes of additional standard deduction
    **MFJ,
    "birth_date": "1958-03-01",
    "spouse": {**MFJ["spouse"], "birth_date": "1959-07-01", "blind": True},
    "W2": [BASE_W2],
}
SCENARIOS['mfj_charitable_nonitemizer'] = {
    # $3,000 of cash gifts, capped at $2,000 for MFJ
    **MFJ,
    "W2": [BASE_W2, SPOUSE_W2],
    "Charitable": [{"Entity": "Red Cross", "Amount": 3000}],
}


def generate_all():
    for name, input_data in SCENARIOS.items():
        scenario_dir = os.path.join(SCENARIOS_DIR, name)
        os.makedirs(scenario_dir, exist_ok=True)

        with open(os.path.join(scenario_dir, 'input.json'), 'w') as f:
            json.dump(input_data, f, indent=4)

        data = load_scenario_input(scenario_dir)
        states, worksheets, summary, carryover = fill_taxes_2026(d=data)
        for out_name, out_data in [('data', states), ('worksheets', worksheets),
                                   ('summary', summary), ('carryover', carryover)]:
            with open(os.path.join(scenario_dir, f'{out_name}.json'), 'w') as f:
                json.dump(out_data, f, indent=4)

        print(f'Generated: {name}')


if __name__ == '__main__':
    generate_all()
