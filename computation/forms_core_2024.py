from computation.forms_functions import (
    computation_2024,
    computation_2024_ny,
    computation_2024_ny_recapture,
    computation_2024_nyc,
    computation_2024_mfj,
    computation_2024_ny_mfj,
    computation_2024_ny_recapture_mfj,
    computation_2024_nyc_mfj,
    computation_2024_hoh,
    computation_2024_ny_hoh,
    computation_2024_ny_recapture_hoh,
    computation_2024_nyc_hoh,
    computation_2024_mfs,
)
from computation.forms_core_impl import fill_taxes
from computation.form_worksheet_names import k_1040

CONFIG_2024 = dict(
    year='2024',
    computation=computation_2024,
    computation_ny=computation_2024_ny,
    computation_ny_recapture=computation_2024_ny_recapture,
    computation_nyc=computation_2024_nyc,
    standard_deduction=14_600,
    additional_standard_deduction=1_950,  # per box: age 65+, blind ($1,550 if married)
    senior_birth_cutoff='1960-01-02',  # born before this date (age 65 by year end)
    amt_exemption=85_700,
    amt_28pct_threshold=232_600,
    amt_28pct_excess=4_652,
    qualified_div_0pct=47_025,
    qualified_div_20pct=518_900,
    should_fill_6251_exemption=85_700,
    should_fill_6251_phaseout=609_350,
    # 1040 instructions 'Worksheet To See if You Should Fill in Form 6251' (dropped from 2025)
    should_fill_6251_worksheet=True,
    should_fill_6251_28pct=232_600,
    trades_per_page_limit=14,
    salt_limit=10_000,
    salt_phaseout_start=500_000,
    salt_phaseout_rate=0.30,
    salt_floor=10_000,
    ny_standard_deduction=8_000,
    ny_itemized_deduction_threshold=330_200,
    mortgage_limit=750_000,
    ny_mortgage_limit=1_000_000,
    hsa_max_contribution=4_150,  # self-only
    hsa_max_contribution_family=8_300,
    capital_loss_limit=3_000,
    social_security_max_withholding=10_453.20,  # 6.2% of the $168,600 wage base, per person
    additional_medicare_threshold=200_000,
    niit_threshold=200_000,
    ny_itemized_adjustment_start=100_000,  # IT-196 line 46 worksheet 3 line 2
    nyc_school_fixed_credit=63,  # IT-201 line 69
    nyc_school_rate_reduction_threshold=12_000,  # IT-201 line 69a
    nyc_school_rate_reduction_base=21,
    ctc_amount=2_000,
    ctc_refundable_max=1_700,
    odc_amount=500,
    ctc_phaseout_start=200_000,
    # bracket boundaries, used by marginal_rates.py knots
    fed_brackets=[11_600, 47_150, 100_525, 191_950, 243_725, 609_350],
    ny_brackets=[8_500, 11_700, 13_900, 80_650, 215_400, 1_077_550, 5_000_000, 25_000_000],
    nyc_brackets=[12_000, 25_000, 50_000],
    ny_recapture_brackets=[215_400, 1_077_550, 5_000_000, 25_000_000],
    # filing-status-specific values; anything not listed falls back to the single value above
    # (SALT cap/phaseout/floor, AMT 28% threshold, mortgage limits are the same for single and MFJ)
    filing_status_overrides=dict(
        married_filing_jointly=dict(
            computation=computation_2024_mfj,
            computation_ny=computation_2024_ny_mfj,
            computation_ny_recapture=computation_2024_ny_recapture_mfj,
            computation_nyc=computation_2024_nyc_mfj,
            standard_deduction=29_200,
            additional_standard_deduction=1_550,
            amt_exemption=133_300,
            should_fill_6251_exemption=133_300,
            should_fill_6251_phaseout=1_218_700,
            qualified_div_0pct=94_050,
            qualified_div_20pct=583_750,
            additional_medicare_threshold=250_000,
            niit_threshold=250_000,
            ny_standard_deduction=16_050,
            ny_itemized_deduction_threshold=396_250,
            ny_itemized_adjustment_start=200_000,
            nyc_school_fixed_credit=125,
            nyc_school_rate_reduction_threshold=21_600,
            nyc_school_rate_reduction_base=37,
            fed_brackets=[23_200, 94_300, 201_050, 383_900, 487_450, 731_200],
            ny_brackets=[17_150, 23_600, 27_900, 161_550, 323_200, 2_155_350, 5_000_000, 25_000_000],
            nyc_brackets=[21_600, 45_000, 90_000],
            ny_recapture_brackets=[161_550, 323_200, 2_155_350, 5_000_000, 25_000_000],
            ctc_phaseout_start=400_000,
        ),
        head_of_household=dict(
            computation=computation_2024_hoh,
            computation_ny=computation_2024_ny_hoh,
            computation_ny_recapture=computation_2024_ny_recapture_hoh,
            computation_nyc=computation_2024_nyc_hoh,
            standard_deduction=21_900,
            qualified_div_0pct=63_000,
            qualified_div_20pct=551_350,
            ny_standard_deduction=11_200,
            ny_itemized_deduction_threshold=363_200,
            ny_itemized_adjustment_start=150_000,
            nyc_school_rate_reduction_threshold=14_400,
            nyc_school_rate_reduction_base=25,
            fed_brackets=[16_550, 63_100, 100_500, 191_950, 243_700, 609_350],
            ny_brackets=[12_800, 17_650, 20_900, 107_650, 269_300, 1_616_450, 5_000_000, 25_000_000],
            nyc_brackets=[14_400, 30_000, 60_000],
            ny_recapture_brackets=[269_300, 1_616_450, 5_000_000, 25_000_000],
        ),
        married_filing_separately=dict(
            computation=computation_2024_mfs,
            additional_standard_deduction=1_550,
            amt_exemption=66_650,
            amt_28pct_threshold=116_300,
            amt_28pct_excess=2_326,
            should_fill_6251_exemption=66_650,
            should_fill_6251_phaseout=609_350,
            should_fill_6251_28pct=116_300,
            qualified_div_20pct=291_850,
            salt_limit=5_000,
            salt_floor=5_000,
            capital_loss_limit=1_500,
            additional_medicare_threshold=125_000,
            niit_threshold=125_000,
            ny_itemized_deduction_threshold=198_100,
            fed_brackets=[11_600, 47_150, 100_525, 191_950, 243_725, 365_600],
        ),
    ),
    field_maps={
        k_1040: {
            # the line 4c/5c rollover boxes are new in 2025 (2024: "Rollover" written next to line 4b/5b)
            '4_c1': None,
            '5_c1': None,
            '1_h_type': None,
            'self_born_before': 'self_born_before_19560102',
            'spouse_born_before': 'spouse_born_before_19560102',
        },
    },
)


def fill_taxes_2024(d):
    return fill_taxes(d, config=CONFIG_2024)
