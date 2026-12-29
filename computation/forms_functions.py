import logging
logger = logging.getLogger('computation')
from utils.forms_constants import override_keyword


def _phase_in_fraction(value, exact=False):
    """IT-201-I recapture worksheets round the phase-in fraction to 4 decimals (exact=True skips it)."""
    return value if exact else round(value, 4)


def get_main_info(d):
    # gets name ssn address etc from w2

    # check that info matches between several W2
    # spouse W2s (MFJ, "Owner": "spouse") are excluded - spouse identity comes from d['spouse']
    keys_to_compare = {
        'FullName', 'FirstName', 'LastName',
        'Address', 'Address_apt',
        'Address_city', 'Address_state', 'Address_zip', 'SSN',
    }
    one_map = {}
    for w in d['W2']:
        if w.get('Owner', 'self') == 'spouse':
            continue
        for k in keys_to_compare:
            if k in w:
                val = w[k]
                if k in one_map:
                    vm = one_map[k]
                    if val != vm:
                        logger.error("Mismatch info between W2 - for key %s found %s and %s", k, val, vm)
                else:
                    one_map[k] = val
    for k in keys_to_compare:
        if k not in one_map:
            logger.error("Missing info from W2 %s", k)

    def split_name(full, first, last):
        s = full.split(" ")
        if len(s) == 2:
            i = ""
        else:
            i = s[1][0]
        return {'first_name': first, 'initial': i, 'last_name': last}

    info = {
        **split_name(one_map['FullName'], one_map['FirstName'], one_map['LastName']),
        'ssn': one_map['SSN'],
        'address_street_and_number': one_map['Address'],
        'address_apt': one_map['Address_apt'],
        'address_city_state_zip': " ".join([one_map['Address_city'], one_map['Address_state'], one_map['Address_zip']]),
    }

    if override_keyword in d:
        info.update(d[override_keyword])
    return info


def computation_2018(amount):
    if amount == 0:
        return 0
    if amount <= 157500:
        return amount * 0.24 - 5710.50
    if amount <= 200000:
        return amount * 0.32 - 18310.50
    if amount <= 500000:
        return amount * 0.35 - 24310.50
    return amount * 0.37 - 34310.50


def computation_2019(amount):
    if amount == 0:
        return 0
    if amount <= 160725:
        return amount * 0.24 - 5825.50
    if amount <= 204100:
        return amount * 0.32 - 18683.50
    if amount <= 510300:
        return amount * 0.35 - 24806.50
    return amount * 0.37 - 35012.50


def computation_2020(amount):
    if amount == 0:
        return 0
    if amount <= 163300:
        return amount * 0.24 - 5920.50
    if amount <= 207350:
        return amount * 0.32 - 18984.50
    if amount <= 518400:
        return amount * 0.35 - 25205
    return amount * 0.37 - 35573


def computation_2021(amount):
    if amount == 0:
        return 0
    if amount <= 164925:
        return amount * 0.24 - 5979.00
    if amount <= 209425:
        return amount * 0.32 - 19173.00
    if amount <= 523600:
        return amount * 0.35 - 25455.75
    return amount * 0.37 - 35927.75


def computation_2022(amount):
    if amount == 0:
        return 0
    if amount <= 170050:
        return amount * 0.24 - 6164.50
    if amount <= 215950:
        return amount * 0.32 - 19768.50
    if amount <= 539900:
        return amount * 0.35 - 26247.00
    return amount * 0.37 - 37045.00


def computation_2023(amount):
    if amount == 0:
        return 0  # not actually zero, but use the tables
    if amount <= 182_100:
        return amount * 0.24 - 6600.00
    if amount <= 231_250:
        return amount * 0.32 - 21168.00
    if amount <= 578_125:
        return amount * 0.35 - 28105.50
    return amount * 0.37 - 39668.00


def computation_2023_ny(amount):
    if amount <= 17_150:
        return amount * 0.04
    if amount <= 23_600:
        return 686 + (amount - 17_150) * 0.045
    if amount <= 27_900:
        return 976 + (amount - 23_600) * 0.0525
    if amount <= 161_550:
        return 1_202 + (amount - 27_900) * 0.0550
    if amount <= 323_200:
        return 8_553 + (amount - 161_550) * 0.06
    if amount <= 2_155_350:
        return 18_252 + (amount - 323_200) * 0.0685
    if amount <= 5_000_000:
        return 143_754 + (amount - 2_155_350) * 0.0965
    if amount <= 25_000_000:
        return 418_263 + (amount - 5_000_000) * 0.1030
    return 2_478_263 + (amount - 25_000_000) * 0.1090


def computation_2023_nyc(amount):
    # I mistakenly put head-of-household table instead of single
    if amount <= 21_600:
        return amount * 0.03078
    if amount <= 45_000:
        return 665 + (amount - 21_600) * 0.03762
    if amount <= 90_000:
        return 1_545 + (amount - 45_000) * 0.03819
    return 3_264 + (amount - 90_000) * 0.03876


def computation_2024(amount):
    if amount <= 11_600:
        return amount * 0.10
    if amount <= 47_150:
        return 1_160 + (amount - 11_600) * 0.12
    if amount <= 100_525:
        return 5_426 + (amount - 47_150) * 0.22
    if amount <= 191_950:
        return 17_168.50 + (amount - 100_525) * 0.24
    if amount <= 243_725:
        return 39_110.50 + (amount - 191_950) * 0.32
    if amount <= 609_350:
        return 55_678.50 + (amount - 243_725) * 0.35
    return 183_647.25 + (amount - 609_350) * 0.37


def computation_2024_ny(amount):
    # same comment as for NYC
    if amount <= 8_500:
        return amount * 0.04
    if amount <= 11_700:
        return 340 + (amount - 8_500) * 0.045
    if amount <= 13_900:
        return 484 + (amount - 11_700) * 0.05_25
    if amount <= 80_650:
        return 600 + (amount - 13_900) * 0.05_50
    if amount <= 215_400:
        return 4_271 + (amount - 80_650) * 0.06
    if amount <= 1_077_550:
        return 12_356 + (amount - 215_400) * 0.06_85
    if amount <= 5_000_000:
        return 71_413 + (amount - 1_077_550) * 0.09_65
    if amount <= 25_000_000:
        return 449_929 + (amount - 5_000_000) * 0.10_30
    return 2_509_929 + (amount - 25_000_000) * 0.10_90


def computation_2024_ny_recapture(amount, gross, exact=False):
    # single and married filing separately
    # recapture triggers on AGI (gross), not taxable income (amount)
    if gross <= 107_650:
        return 0
    if amount <= 215_400:
        tax = computation_2024_ny(amount=amount)
        if gross >= 157_650:
            return 0.06 * amount - tax
        return (0.06 * amount - tax) * _phase_in_fraction((gross - 107_650) / 50_000, exact)
    if amount <= 1_077_550:
        return 568 + 1_831 * _phase_in_fraction(min(50_000, gross - 215_400) / 50_000, exact)
    if amount <= 5_000_000:
        return 2_399 + 30_172 * _phase_in_fraction(min(50_000, gross - 1_077_550) / 50_000, exact)
    if amount <= 25_000_000:
        return 32_571 + 32_500 * _phase_in_fraction(min(50_000, gross - 5_000_000) / 50_000, exact)
    return 65_071 + 150_000 * _phase_in_fraction(min(50_000, gross - 25_000_000) / 50_000, exact)


def computation_2024_nyc(amount):
    # looks like it didn't change from previous year
    # but was the wrong table
    if amount <= 12_000:
        return amount * 0.03_078
    if amount <= 25_000:
        return 369 + (amount - 12_000) * 0.03_762
    if amount <= 50_000:
        return 858 + (amount - 25_000) * 0.03_819
    return 1_813 + (amount - 50_000) * 0.03_876


def computation_2025(amount):
    if amount <= 11_925:
        return amount * 0.10
    if amount <= 48_475:
        return 1_192.50 + (amount - 11_925) * 0.12
    if amount <= 103_350:
        return 5_578.50 + (amount - 48_475) * 0.22
    if amount <= 197_300:
        return 17_651 + (amount - 103_350) * 0.24
    if amount <= 250_525:
        return 40_199 + (amount - 197_300) * 0.32
    if amount <= 626_350:
        return 57_231 + (amount - 250_525) * 0.35
    return 188_769.75 + (amount - 626_350) * 0.37


def computation_2025_ny(amount):
    if amount <= 8_500:
        return amount * 0.04
    if amount <= 11_700:
        return 340 + (amount - 8_500) * 0.045
    if amount <= 13_900:
        return 484 + (amount - 11_700) * 0.05_25
    if amount <= 80_650:
        return 600 + (amount - 13_900) * 0.05_50
    if amount <= 215_400:
        return 4_271 + (amount - 80_650) * 0.06
    if amount <= 1_077_550:
        return 12_356 + (amount - 215_400) * 0.06_85
    if amount <= 5_000_000:
        return 71_413 + (amount - 1_077_550) * 0.09_65
    if amount <= 25_000_000:
        return 449_929 + (amount - 5_000_000) * 0.10_30
    return 2_509_929 + (amount - 25_000_000) * 0.10_90


def computation_2025_ny_recapture(amount, gross, exact=False):
    # single and married filing separately
    # recapture triggers on AGI (gross), not taxable income (amount)
    if gross <= 107_650:
        return 0
    if amount <= 215_400:
        tax = computation_2025_ny(amount=amount)
        if gross >= 157_650:
            return 0.06 * amount - tax
        return (0.06 * amount - tax) * _phase_in_fraction((gross - 107_650) / 50_000, exact)
    if amount <= 1_077_550:
        return 568 + 1_831 * _phase_in_fraction(min(50_000, gross - 215_400) / 50_000, exact)
    if amount <= 5_000_000:
        return 2_399 + 30_172 * _phase_in_fraction(min(50_000, gross - 1_077_550) / 50_000, exact)
    if amount <= 25_000_000:
        return 32_571 + 32_500 * _phase_in_fraction(min(50_000, gross - 5_000_000) / 50_000, exact)
    return 65_071 + 150_000 * _phase_in_fraction(min(50_000, gross - 25_000_000) / 50_000, exact)


def computation_2025_nyc(amount):
    if amount <= 12_000:
        return amount * 0.03_078
    if amount <= 25_000:
        return 369 + (amount - 12_000) * 0.03_762
    if amount <= 50_000:
        return 858 + (amount - 25_000) * 0.03_819
    return 1_813 + (amount - 50_000) * 0.03_876


# Married filing jointly / qualifying surviving spouse

def computation_2024_mfj(amount):
    # 1040 instructions 2024, Tax Computation Worksheet Section B
    if amount <= 23_200:
        return amount * 0.10
    if amount <= 94_300:
        return 2_320 + (amount - 23_200) * 0.12
    if amount <= 201_050:
        return 10_852 + (amount - 94_300) * 0.22
    if amount <= 383_900:
        return 34_337 + (amount - 201_050) * 0.24
    if amount <= 487_450:
        return 78_221 + (amount - 383_900) * 0.32
    if amount <= 731_200:
        return 111_357 + (amount - 487_450) * 0.35
    return 196_669.50 + (amount - 731_200) * 0.37


def computation_2025_mfj(amount):
    # 1040 instructions 2025, Tax Computation Worksheet Section B
    if amount <= 23_850:
        return amount * 0.10
    if amount <= 96_950:
        return 2_385 + (amount - 23_850) * 0.12
    if amount <= 206_700:
        return 11_157 + (amount - 96_950) * 0.22
    if amount <= 394_600:
        return 35_302 + (amount - 206_700) * 0.24
    if amount <= 501_050:
        return 80_398 + (amount - 394_600) * 0.32
    if amount <= 751_600:
        return 114_462 + (amount - 501_050) * 0.35
    return 202_154.50 + (amount - 751_600) * 0.37


def computation_2024_ny_mfj(amount):
    # IT-201-I, NYS tax rate schedule, filing status 2 and 5 (unchanged 2024 -> 2025)
    if amount <= 17_150:
        return amount * 0.04
    if amount <= 23_600:
        return 686 + (amount - 17_150) * 0.045
    if amount <= 27_900:
        return 976 + (amount - 23_600) * 0.05_25
    if amount <= 161_550:
        return 1_202 + (amount - 27_900) * 0.05_50
    if amount <= 323_200:
        return 8_553 + (amount - 161_550) * 0.06
    if amount <= 2_155_350:
        return 18_252 + (amount - 323_200) * 0.06_85
    if amount <= 5_000_000:
        return 143_754 + (amount - 2_155_350) * 0.09_65
    if amount <= 25_000_000:
        return 418_263 + (amount - 5_000_000) * 0.10_30
    return 2_478_263 + (amount - 25_000_000) * 0.10_90


def computation_2024_ny_recapture_mfj(amount, gross, exact=False):
    # IT-201-I tax computation worksheets 1-6 (married filing jointly / qualifying surviving spouse)
    # recapture triggers on AGI (gross), not taxable income (amount)
    if gross <= 107_650:
        return 0
    if amount <= 161_550:
        tax = computation_2024_ny_mfj(amount=amount)
        if gross >= 157_650:
            return 0.055 * amount - tax
        return (0.055 * amount - tax) * _phase_in_fraction((gross - 107_650) / 50_000, exact)
    if amount <= 323_200:
        return 333 + 807 * _phase_in_fraction(min(50_000, gross - 161_550) / 50_000, exact)
    if amount <= 2_155_350:
        return 1_140 + 2_747 * _phase_in_fraction(min(50_000, gross - 323_200) / 50_000, exact)
    if amount <= 5_000_000:
        return 3_887 + 60_350 * _phase_in_fraction(min(50_000, gross - 2_155_350) / 50_000, exact)
    if amount <= 25_000_000:
        return 64_237 + 32_500 * _phase_in_fraction(min(50_000, gross - 5_000_000) / 50_000, exact)
    # worksheet 6: flat 10.9% of taxable income
    return 0.10_90 * amount - computation_2024_ny_mfj(amount=amount)


def computation_2024_nyc_mfj(amount):
    # IT-201-I, NYC tax rate schedule, filing status 2 and 5 (unchanged 2024 -> 2025)
    if amount <= 21_600:
        return amount * 0.03_078
    if amount <= 45_000:
        return 665 + (amount - 21_600) * 0.03_762
    if amount <= 90_000:
        return 1_545 + (amount - 45_000) * 0.03_819
    return 3_264 + (amount - 90_000) * 0.03_876


# NY / NYC married filing jointly schedules are identical in 2024 and 2025 (IT-201-I)
computation_2025_ny_mfj = computation_2024_ny_mfj
computation_2025_ny_recapture_mfj = computation_2024_ny_recapture_mfj
computation_2025_nyc_mfj = computation_2024_nyc_mfj


# 2026 federal: Rev. Proc. 2025-32 section 4.01, Table 3 (single) and Table 1 (MFJ / surviving spouse)

def computation_2026(amount):
    if amount <= 12_400:
        return amount * 0.10
    if amount <= 50_400:
        return 1_240 + (amount - 12_400) * 0.12
    if amount <= 105_700:
        return 5_800 + (amount - 50_400) * 0.22
    if amount <= 201_775:
        return 17_966 + (amount - 105_700) * 0.24
    if amount <= 256_225:
        return 41_024 + (amount - 201_775) * 0.32
    if amount <= 640_600:
        return 58_448 + (amount - 256_225) * 0.35
    return 192_979.25 + (amount - 640_600) * 0.37


def computation_2026_mfj(amount):
    if amount <= 24_800:
        return amount * 0.10
    if amount <= 100_800:
        return 2_480 + (amount - 24_800) * 0.12
    if amount <= 211_400:
        return 11_600 + (amount - 100_800) * 0.22
    if amount <= 403_550:
        return 35_932 + (amount - 211_400) * 0.24
    if amount <= 512_450:
        return 82_048 + (amount - 403_550) * 0.32
    if amount <= 768_700:
        return 116_896 + (amount - 512_450) * 0.35
    return 206_583.50 + (amount - 768_700) * 0.37


# 2026 NY / NYC: IT-2105-I (2026) rate schedules (page 10) and tax computation worksheets 1-11 (pages 3-5).
# The five lowest NYS brackets dropped 0.1 percentage point (3.90%-5.90%); NYC rates are unchanged.

def computation_2026_ny(amount):
    if amount <= 8_500:
        return amount * 0.039
    if amount <= 11_700:
        return 332 + (amount - 8_500) * 0.044
    if amount <= 13_900:
        return 473 + (amount - 11_700) * 0.05_15
    if amount <= 80_650:
        return 586 + (amount - 13_900) * 0.05_40
    if amount <= 215_400:
        return 4_191 + (amount - 80_650) * 0.059
    if amount <= 1_077_550:
        return 12_141 + (amount - 215_400) * 0.06_85
    if amount <= 5_000_000:
        return 71_198 + (amount - 1_077_550) * 0.09_65
    if amount <= 25_000_000:
        return 449_714 + (amount - 5_000_000) * 0.10_30
    return 2_509_714 + (amount - 25_000_000) * 0.10_90


def computation_2026_ny_recapture(amount, gross, exact=False):
    # IT-2105-I (2026) tax computation worksheets 7-11 (single and married filing separately)
    # recapture triggers on AGI (gross), not taxable income (amount)
    if gross <= 107_650:
        return 0
    if gross > 25_000_000:
        # worksheet 11: flat 10.9% of taxable income
        return 0.10_90 * amount - computation_2026_ny(amount=amount)
    if amount <= 215_400:
        tax = computation_2026_ny(amount=amount)
        if gross >= 157_650:
            return 0.059 * amount - tax
        return (0.059 * amount - tax) * _phase_in_fraction((gross - 107_650) / 50_000, exact)
    if amount <= 1_077_550:
        return 567 + 2_047 * _phase_in_fraction(min(50_000, gross - 215_400) / 50_000, exact)
    if amount <= 5_000_000:
        return 2_614 + 30_172 * _phase_in_fraction(min(50_000, gross - 1_077_550) / 50_000, exact)
    return 32_786 + 32_500 * _phase_in_fraction(min(50_000, gross - 5_000_000) / 50_000, exact)


def computation_2026_ny_mfj(amount):
    if amount <= 17_150:
        return amount * 0.039
    if amount <= 23_600:
        return 669 + (amount - 17_150) * 0.044
    if amount <= 27_900:
        return 953 + (amount - 23_600) * 0.05_15
    if amount <= 161_550:
        return 1_174 + (amount - 27_900) * 0.05_40
    if amount <= 323_200:
        return 8_391 + (amount - 161_550) * 0.059
    if amount <= 2_155_350:
        return 17_928 + (amount - 323_200) * 0.06_85
    if amount <= 5_000_000:
        return 143_430 + (amount - 2_155_350) * 0.09_65
    if amount <= 25_000_000:
        return 417_939 + (amount - 5_000_000) * 0.10_30
    return 2_477_939 + (amount - 25_000_000) * 0.10_90


def computation_2026_ny_recapture_mfj(amount, gross, exact=False):
    # IT-2105-I (2026) tax computation worksheets 1-6 (married filing jointly / qualifying surviving spouse)
    # recapture triggers on AGI (gross), not taxable income (amount)
    if gross <= 107_650:
        return 0
    if gross > 25_000_000:
        # worksheet 6: flat 10.9% of taxable income
        return 0.10_90 * amount - computation_2026_ny_mfj(amount=amount)
    if amount <= 161_550:
        tax = computation_2026_ny_mfj(amount=amount)
        if gross >= 157_650:
            return 0.054 * amount - tax
        return (0.054 * amount - tax) * _phase_in_fraction((gross - 107_650) / 50_000, exact)
    if amount <= 323_200:
        return 333 + 807 * _phase_in_fraction(min(50_000, gross - 161_550) / 50_000, exact)
    if amount <= 2_155_350:
        return 1_140 + 3_071 * _phase_in_fraction(min(50_000, gross - 323_200) / 50_000, exact)
    if amount <= 5_000_000:
        return 4_211 + 60_350 * _phase_in_fraction(min(50_000, gross - 2_155_350) / 50_000, exact)
    return 64_561 + 32_500 * _phase_in_fraction(min(50_000, gross - 5_000_000) / 50_000, exact)


computation_2026_nyc = computation_2025_nyc
computation_2026_nyc_mfj = computation_2025_nyc_mfj


# Head of Household (federal, NY, NYC) and Married Filing Separately (federal)

def computation_2024_hoh(amount):
    if amount <= 16_550:
        return amount * 0.10
    if amount <= 63_100:
        return 1_655 + (amount - 16_550) * 0.12
    if amount <= 100_500:
        return 7_241 + (amount - 63_100) * 0.22
    if amount <= 191_950:
        return 15_469 + (amount - 100_500) * 0.24
    if amount <= 243_700:
        return 37_417 + (amount - 191_950) * 0.32
    if amount <= 609_350:
        return 53_977 + (amount - 243_700) * 0.35
    return 181_954.50 + (amount - 609_350) * 0.37


def computation_2025_hoh(amount):
    if amount <= 17_000:
        return amount * 0.10
    if amount <= 64_850:
        return 1_700 + (amount - 17_000) * 0.12
    if amount <= 103_350:
        return 7_442 + (amount - 64_850) * 0.22
    if amount <= 197_300:
        return 15_912 + (amount - 103_350) * 0.24
    if amount <= 250_500:
        return 38_460 + (amount - 197_300) * 0.32
    if amount <= 626_350:
        return 55_484 + (amount - 250_500) * 0.35
    return 187_031.50 + (amount - 626_350) * 0.37


def computation_2026_hoh(amount):
    # Rev. Proc. 2025-32 section 4.01, Table 2
    if amount <= 17_700:
        return amount * 0.10
    if amount <= 67_450:
        return 1_770 + (amount - 17_700) * 0.12
    if amount <= 105_700:
        return 7_740 + (amount - 67_450) * 0.22
    if amount <= 201_750:
        return 16_155 + (amount - 105_700) * 0.24
    if amount <= 256_200:
        return 39_207 + (amount - 201_750) * 0.32
    if amount <= 640_600:
        return 56_631 + (amount - 256_200) * 0.35
    return 191_171 + (amount - 640_600) * 0.37


def computation_2024_mfs(amount):
    if amount <= 365_600:
        return computation_2024(amount)
    return 98_334.75 + (amount - 365_600) * 0.37


def computation_2025_mfs(amount):
    if amount <= 375_800:
        return computation_2025(amount)
    return 101_077.25 + (amount - 375_800) * 0.37


def computation_2026_mfs(amount):
    # Rev. Proc. 2025-32 section 4.01, Table 4
    if amount <= 384_350:
        return computation_2026(amount)
    return 103_291.75 + (amount - 384_350) * 0.37


def computation_2024_ny_hoh(amount):
    # IT-201-I, NYS tax rate schedule, Head of household (unchanged 2024 -> 2025)
    if amount <= 12_800:
        return amount * 0.04
    if amount <= 17_650:
        return 512 + (amount - 12_800) * 0.045
    if amount <= 20_900:
        return 730 + (amount - 17_650) * 0.05_25
    if amount <= 107_650:
        return 901 + (amount - 20_900) * 0.05_50
    if amount <= 269_300:
        return 5_672 + (amount - 107_650) * 0.06
    if amount <= 1_616_450:
        return 15_371 + (amount - 269_300) * 0.06_85
    if amount <= 5_000_000:
        return 107_651 + (amount - 1_616_450) * 0.09_65
    if amount <= 25_000_000:
        return 434_164 + (amount - 5_000_000) * 0.10_30
    return 2_494_164 + (amount - 25_000_000) * 0.10_90


def computation_2024_ny_recapture_hoh(amount, gross, exact=False):
    # IT-201-I tax computation worksheets 12-16 (Head of household, unchanged 2024 -> 2025)
    if gross <= 107_650:
        return 0
    if gross > 25_000_000:
        return 0.10_90 * amount - computation_2024_ny_hoh(amount=amount)
    if amount <= 269_300:
        tax = computation_2024_ny_hoh(amount=amount)
        if gross >= 157_650:
            return 0.06 * amount - tax
        return (0.06 * amount - tax) * _phase_in_fraction((gross - 107_650) / 50_000, exact)
    if amount <= 1_616_450:
        return 787 + 2_289 * _phase_in_fraction(min(50_000, gross - 269_300) / 50_000, exact)
    if amount <= 5_000_000:
        return 3_076 + 45_260 * _phase_in_fraction(min(50_000, gross - 1_616_450) / 50_000, exact)
    return 48_336 + 32_500 * _phase_in_fraction(min(50_000, gross - 5_000_000) / 50_000, exact)


def computation_2026_ny_hoh(amount):
    # IT-2105-I (2026) page 10, Head of household
    if amount <= 12_800:
        return amount * 0.039
    if amount <= 17_650:
        return 499 + (amount - 12_800) * 0.044
    if amount <= 20_900:
        return 712 + (amount - 17_650) * 0.05_15
    if amount <= 107_650:
        return 879 + (amount - 20_900) * 0.05_40
    if amount <= 269_300:
        return 5_564 + (amount - 107_650) * 0.059
    if amount <= 1_616_450:
        return 15_101 + (amount - 269_300) * 0.06_85
    if amount <= 5_000_000:
        return 107_381 + (amount - 1_616_450) * 0.09_65
    if amount <= 25_000_000:
        return 433_894 + (amount - 5_000_000) * 0.10_30
    return 2_493_894 + (amount - 25_000_000) * 0.10_90


def computation_2026_ny_recapture_hoh(amount, gross, exact=False):
    # IT-2105-I (2026) pages 6-7, tax computation worksheets 12-16 (Head of household)
    if gross <= 107_650:
        return 0
    if gross > 25_000_000:
        return 0.10_90 * amount - computation_2026_ny_hoh(amount=amount)
    if amount <= 269_300:
        tax = computation_2026_ny_hoh(amount=amount)
        if gross >= 157_650:
            return 0.059 * amount - tax
        return (0.059 * amount - tax) * _phase_in_fraction((gross - 107_650) / 50_000, exact)
    if amount <= 1_616_450:
        return 787 + 2_559 * _phase_in_fraction(min(50_000, gross - 269_300) / 50_000, exact)
    if amount <= 5_000_000:
        return 3_346 + 45_260 * _phase_in_fraction(min(50_000, gross - 1_616_450) / 50_000, exact)
    return 48_606 + 32_500 * _phase_in_fraction(min(50_000, gross - 5_000_000) / 50_000, exact)


def computation_2024_nyc_hoh(amount):
    # IT-201-I / IT-2105-I, NYC tax rate schedule, Head of household (unchanged 2024-2026)
    if amount <= 14_400:
        return amount * 0.03_078
    if amount <= 30_000:
        return 443 + (amount - 14_400) * 0.03_762
    if amount <= 60_000:
        return 1_030 + (amount - 30_000) * 0.03_819
    return 2_176 + (amount - 60_000) * 0.03_876


computation_2025_ny_hoh = computation_2024_ny_hoh
computation_2025_ny_recapture_hoh = computation_2024_ny_recapture_hoh
computation_2025_nyc_hoh = computation_2024_nyc_hoh
computation_2026_nyc_hoh = computation_2024_nyc_hoh
