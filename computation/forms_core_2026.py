"""2026 tax year config.

Federal amounts: Rev. Proc. 2025-32 (2026 inflation adjustments, incl. OBBBA amendments),
HSA limits: Rev. Proc. 2025-19, SALT cap/threshold: IRC 164(b)(7) as amended by OBBBA.
New 2026 law (OBBBA): AMT exemption phaseout at 50% from $500k/$1M, non-itemizer charitable
deduction (IRC 170(p), Form 1040 line 12f), 0.5% AGI floor on itemized charitable gifts
(IRC 170(b)(1)(I), Schedule A line 15 & NY IT-196 lines 18a-19), itemized deduction limitation
for the 37% bracket (IRC 68, 5.4% per Schedule A Line 18 worksheet).

Final 2026 PDFs in forms/2026/: Form 1040, Schedules 1/1-A/2/3/B/D, Forms 1116/6251/6781/8889/
8959/8960, and NY IT-196. NYS/NYC rate schedules, recapture worksheets, standard deductions, and
NYC school credits come from IT-2105-I (2026); NY IT-196 thresholds and 0.5% charitable floor
come from IT-196 / IT-196-I (2026). Still waiting on final IRS Schedule A, Form 8949, Form 6251
instructions, and NY IT-201 PDFs before generating 2026 .keys. See forms/2026/notes.md.
"""
from computation.forms_functions import (
    computation_2026,
    computation_2026_ny,
    computation_2026_ny_recapture,
    computation_2026_nyc,
    computation_2026_mfj,
    computation_2026_ny_mfj,
    computation_2026_ny_recapture_mfj,
    computation_2026_nyc_mfj,
    computation_2026_hoh,
    computation_2026_ny_hoh,
    computation_2026_ny_recapture_hoh,
    computation_2026_nyc_hoh,
    computation_2026_mfs,
)
from computation.forms_core_impl import fill_taxes
from computation.form_worksheet_names import k_1040, k_1040s1, k_1040s1a, k_1040sa, k_1116, k_6251, k_it196

CONFIG_2026 = dict(
    year='2026',
    computation=computation_2026,
    computation_ny=computation_2026_ny,
    computation_ny_recapture=computation_2026_ny_recapture,
    computation_nyc=computation_2026_nyc,
    standard_deduction=16_100,
    additional_standard_deduction=2_050,  # per box: age 65+, blind ($1,650 if married)
    amt_exemption=90_100,
    # Form 6251 line 7: 26% up to $244,500, 28% above (Rev. Proc. 2025-32 4.10)
    amt_28pct_threshold=244_500,
    amt_28pct_excess=4_890,  # 2% of 244,500
    # OBBBA: exemption reduced by 50% (was 25%) of AMTI over the phaseout start
    amt_phaseout_rate=0.50,
    qualified_div_0pct=49_450,
    qualified_div_20pct=545_500,
    should_fill_6251_exemption=90_100,
    should_fill_6251_phaseout=500_000,  # not inflation-adjusted before 2027 for MFJ ($1M)
    salt_limit=40_400,  # 101% of 2025
    salt_phaseout_start=505_000,  # 101% of 2025
    salt_phaseout_rate=0.30,
    salt_floor=10_000,
    # non-itemizer cash charitable deduction (not to donor-advised funds), $2,000 MFJ (Form 1040 line 12f)
    charitable_nonitemizer_limit=1_000,
    # itemized charitable gifts are reduced by 0.5% of AGI (Schedule A line 15 & NY IT-196 lines 18a-19)
    charitable_agi_floor_rate=0.005,
    ny_charitable_agi_floor_rate=0.005,
    # IRC 68 (2/37): 2026 Schedule A Line 18 worksheet line 8 multiplies by 5.4% (0.054)
    itemized_limitation_rate=0.054,
    mortgage_limit=750_000,
    ny_mortgage_limit=1_000_000,
    hsa_max_contribution=4_400,  # self-only
    hsa_max_contribution_family=8_750,
    capital_loss_limit=3_000,
    social_security_max_withholding=11_439.00,  # 6.2% of the $184,500 wage base (Pub 15 2026), per person
    additional_medicare_threshold=200_000,
    niit_threshold=200_000,
    # NY / NYC: rates, standard deduction, and NYC school credits from IT-2105-I (2026);
    # Line 40 itemized deduction thresholds from IT-196-I (2026)
    ny_standard_deduction=8_000,
    ny_itemized_deduction_threshold=349_750,
    ny_itemized_adjustment_start=100_000,
    nyc_school_fixed_credit=63,
    nyc_school_rate_reduction_threshold=12_000,
    nyc_school_rate_reduction_base=21,
    ctc_amount=2_200,
    ctc_refundable_max=1_700,
    odc_amount=500,
    ctc_phaseout_start=200_000,
    # bracket boundaries, used by marginal_rates.py knots and the IRC 68 limitation
    fed_brackets=[12_400, 50_400, 105_700, 201_775, 256_225, 640_600],
    ny_brackets=[8_500, 11_700, 13_900, 80_650, 215_400, 1_077_550, 5_000_000, 25_000_000],
    nyc_brackets=[12_000, 25_000, 50_000],
    ny_recapture_brackets=[215_400, 1_077_550, 5_000_000, 25_000_000],
    filing_status_overrides=dict(
        married_filing_jointly=dict(
            computation=computation_2026_mfj,
            computation_ny=computation_2026_ny_mfj,
            computation_ny_recapture=computation_2026_ny_recapture_mfj,
            computation_nyc=computation_2026_nyc_mfj,
            standard_deduction=32_200,
            additional_standard_deduction=1_650,
            amt_exemption=140_200,
            should_fill_6251_exemption=140_200,
            should_fill_6251_phaseout=1_000_000,
            qualified_div_0pct=98_900,
            qualified_div_20pct=613_700,
            charitable_nonitemizer_limit=2_000,
            additional_medicare_threshold=250_000,
            niit_threshold=250_000,
            overtime_deduction_max=25_000,
            tips_overtime_phaseout_start=300_000,
            car_loan_phaseout_start=200_000,
            senior_phaseout_start=150_000,
            # NY / NYC: IT-2105-I (2026) and IT-196-I (2026)
            ny_standard_deduction=16_050,
            ny_itemized_deduction_threshold=419_700,
            ny_itemized_adjustment_start=200_000,
            nyc_school_fixed_credit=125,
            nyc_school_rate_reduction_threshold=21_600,
            nyc_school_rate_reduction_base=37,
            fed_brackets=[24_800, 100_800, 211_400, 403_550, 512_450, 768_700],
            ny_brackets=[17_150, 23_600, 27_900, 161_550, 323_200, 2_155_350, 5_000_000, 25_000_000],
            nyc_brackets=[21_600, 45_000, 90_000],
            ny_recapture_brackets=[161_550, 323_200, 2_155_350, 5_000_000, 25_000_000],
            ctc_phaseout_start=400_000,
        ),
        head_of_household=dict(
            computation=computation_2026_hoh,
            computation_ny=computation_2026_ny_hoh,
            computation_ny_recapture=computation_2026_ny_recapture_hoh,
            computation_nyc=computation_2026_nyc_hoh,
            standard_deduction=24_150,
            qualified_div_0pct=66_200,
            qualified_div_20pct=579_600,
            ny_standard_deduction=11_200,
            ny_itemized_deduction_threshold=384_750,
            ny_itemized_adjustment_start=150_000,
            nyc_school_rate_reduction_threshold=14_400,
            nyc_school_rate_reduction_base=25,
            fed_brackets=[17_700, 67_450, 105_700, 201_750, 256_200, 640_600],
            ny_brackets=[12_800, 17_650, 20_900, 107_650, 269_300, 1_616_450, 5_000_000, 25_000_000],
            nyc_brackets=[14_400, 30_000, 60_000],
            ny_recapture_brackets=[269_300, 1_616_450, 5_000_000, 25_000_000],
        ),
        married_filing_separately=dict(
            computation=computation_2026_mfs,
            additional_standard_deduction=1_650,
            amt_exemption=70_100,
            amt_28pct_threshold=122_250,
            amt_28pct_excess=2_445,
            should_fill_6251_exemption=70_100,
            should_fill_6251_phaseout=500_000,
            qualified_div_20pct=306_850,
            salt_limit=20_200,
            salt_phaseout_start=252_500,
            salt_floor=5_000,
            capital_loss_limit=1_500,
            additional_medicare_threshold=125_000,
            niit_threshold=125_000,
            ny_itemized_deduction_threshold=209_850,
            fed_brackets=[12_400, 50_400, 105_700, 201_775, 256_225, 384_350],
        ),
    ),
    trades_per_page_limit=11,  # recheck on final 2026 f8949
    form_6251_line_1_split=True,
    form_1040_split_dependent_name=True,
    # Schedule 1-A (2025-2028, OBBBA): amounts are fixed in the law, not inflation-adjusted
    schedule_1a=True,
    tips_deduction_max=25_000,
    overtime_deduction_max=12_500,  # $25,000 MFJ
    tips_overtime_phaseout_start=150_000,  # $300,000 MFJ, $100 per $1,000 over
    car_loan_interest_max=10_000,
    car_loan_phaseout_start=100_000,  # $200,000 MFJ, $200 per $1,000 (rounded up) over
    senior_deduction=6_000,  # per person
    senior_phaseout_start=75_000,  # $150,000 MFJ
    senior_phaseout_rate=0.06,
    senior_birth_cutoff='1962-01-02',  # born before this date (age 65 by year end)
    field_maps={
        k_1040: {
            '11': ('11_a', '11_b'),
            '12': '12_e',
            '1_h': '1_h_amount',
            'self_born_before': '12_d_you_born',
            'self_blind': '12_d_you_blind',
            'spouse_born_before': '12_d_spouse_born',
            'spouse_blind': '12_d_spouse_blind',
            'charitable_nonitemizer': '12_f',
            '13': '13_b',        # QBI moved to 13b in 2026
            '13_b': '13_a',      # Schedule 1-A (line 44) moved to 13a in 2026
            '7_n': None,
            '7_value': '7_a',
            '24': ('24_a', '24_c'),  # 2026 split line 24 into 24a (total tax), 24b (Form 1062), 24c
            '26': '26_value',
            '28': '28_value',
            '32': ('32_a', '32_c'),  # 2026 split line 32 into 32a, 32b (Sch 3-A), 32c
        },
        k_1040s1: {
            '7': '7_value',
        },
        k_1040s1a: {
            # Final 2026 Schedule 1-A expanded to 3 pages
            '4_c': '5', '5': '7', '6': '8', '7': '9', '8': '10', '9': '11',
            '10': '12', '11': '13', '12': '14', '13': '15',
            '14_a': '17', '14_b': '19', '14_c': '20', '15': '21', '16': '22',
            '17': '23', '18': '24', '19': '25', '20': '26', '21': '27',
            '22a_vin': '28a_vin', '22a_deducted': '28a_deducted', '22a_value': '28a_value',
            '22b_vin': '28b_vin', '22b_deducted': '28b_deducted', '22b_value': '28b_value',
            '23': '29', '24': '30', '25': '31', '26': '32', '27': '33', '28': '34', '29': '35', '30': '36',
            '31': '37', '32': '38', '33': '39', '34': '40', '35': '41', '36_a': '42_a', '36_b': '42_b', '37': '43',
            '38': '44',
        },
        k_1040sa: {
            # 2026 Schedule A (draft): carryover -> 14, charitable after 0.5% floor -> 15, total -> 18
            '13': '14',
            '14': '15',
            '15': '16',
            '16': '17_z',
            '17': '18',
        },
        k_6251: {
            '1a_value': '1_a',
            '1_value': '1_b',
            **{f'2{c}_value': f'2_{c}' for c in 'abcdefghijklmnopqrst'},
            **{f'{n}_value': str(n) for n in range(3, 12)},
        },
        k_1116: {
            'i_1a_source1': 'i_1a_source',
        },
        k_it196: {
            # Final 2026 NY IT-196: 16a cash, 16c non-cash, 16d carryover, 17 sum, 18a/18b 0.5% floor, 19 net
            '16_value': '16_a',
            '17': '16_c',
            '18': '16_d',
            '17_total': '17',
        },
    },
)


def fill_taxes_2026(d):
    return fill_taxes(d, config=CONFIG_2026)
