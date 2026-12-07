"""2026 tax year config.

Federal amounts: Rev. Proc. 2025-32 (2026 inflation adjustments, incl. OBBBA amendments),
HSA limits: Rev. Proc. 2025-19, SALT cap/threshold: IRC 164(b)(7) as amended by OBBBA.
New 2026 law (OBBBA): AMT exemption phaseout at 50% from $500k/$1M, non-itemizer charitable
deduction (IRC 170(p)), 0.5% AGI floor on itemized charitable gifts (IRC 170(b)(1)(I)),
itemized deduction limitation for the 37% bracket (IRC 68, 2/37 reduction).

PROVISIONAL: the 2026 federal/NY return forms and IT-196-I are not final, so field names,
field_maps, and ny_itemized_deduction_threshold are the 2025 ones. NYS/NYC rate schedules,
recapture worksheets, standard deductions, and NYC school credits come from IT-2105-I (2026).
See forms/2026/notes.md.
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
from computation.forms_core_2025 import CONFIG_2025

CONFIG_2026 = dict(
    year='2026',
    computation=computation_2026,
    computation_ny=computation_2026_ny,
    computation_ny_recapture=computation_2026_ny_recapture,
    computation_nyc=computation_2026_nyc,
    standard_deduction=16_100,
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
    # non-itemizer cash charitable deduction (not to donor-advised funds), $2,000 MFJ
    charitable_nonitemizer_limit=1_000,
    # itemized cash charitable gifts are reduced by 0.5% of AGI
    charitable_agi_floor_rate=0.005,
    # itemized deductions reduced by 2/37 of the lesser of itemized deductions
    # or (taxable income + itemized deductions) above the 37% bracket start (fed_brackets[-1])
    itemized_limitation_rate=2 / 37,
    mortgage_limit=750_000,
    ny_mortgage_limit=1_000_000,
    hsa_max_contribution=4_400,  # self-only
    hsa_max_contribution_family=8_750,
    capital_loss_limit=3_000,
    social_security_max_withholding=11_439.00,  # 6.2% of the $184,500 wage base (Pub 15 2026), per person
    additional_medicare_threshold=200_000,
    niit_threshold=200_000,
    # NY / NYC: rates, standard deduction, and NYC school credits from IT-2105-I (2026);
    # ny_itemized_deduction_threshold is provisional (2025) until 2026 IT-196-I is published
    ny_standard_deduction=8_000,
    ny_itemized_deduction_threshold=340_700,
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
            # NY / NYC: IT-2105-I (2026); ny_itemized_deduction_threshold provisional (2025)
            ny_standard_deduction=16_050,
            ny_itemized_deduction_threshold=408_850,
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
            ny_itemized_deduction_threshold=374_800,  # provisional (2025)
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
            ny_itemized_deduction_threshold=204_400,  # provisional (2025)
            fed_brackets=[12_400, 50_400, 105_700, 201_775, 256_225, 384_350],
        ),
    ),
    trades_per_page_limit=11,  # 2025 value, recheck on the final 2026 f8949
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
    # PROVISIONAL: 2025 layout until the final 2026 PDFs are mapped
    field_maps=CONFIG_2025['field_maps'],
)


def fill_taxes_2026(d):
    return fill_taxes(d, config=CONFIG_2026)
