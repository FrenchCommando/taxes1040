"""Compute the taxes and save the JSON outputs.

Reads {data_dir}/input_data/{year}/input.json and writes {data_dir}/output/{year}/.
The default data_dir is the repo, which holds example data only: use --data-dir for real numbers.

Usage:
    python -m pipeline.fill_taxes                                   # all years, example data
    python -m pipeline.fill_taxes 2026 --data-dir ../taxes_private  # one year, real data
"""
import argparse
import os
import json

from utils.forms_constants import override_keyword, json_extension
from computation.forms_core_impl import extract_carryover
from computation.legacy.forms_core_2023 import fill_taxes_2023
from computation.forms_core_2024 import fill_taxes_2024
from computation.forms_core_2025 import fill_taxes_2025
from computation.forms_core_2026 import fill_taxes_2026


def gather_inputs(input_year_folder, data_dir="."):
    input_folder = os.path.join(data_dir, "input_data", input_year_folder)
    with open(os.path.join(input_folder, 'input.json'), 'rb') as file_reader:
        j = json.load(file_reader)

    additional_info = {
        'filing_status': 'single',  # or 'married_filing_jointly' (set in input.json, with a 'spouse' block)
        'dependents': False,  # same if you have dependents
        'occupation': "Analyst",
        'full_year_health_coverage_or_exempt': True,  # ignored starting 2019
        'presidential_election_self': False,
        'resident': True,  # if you're not it's not done yet
        'scheduleD': True,  # read by the legacy 2018-2023 modules only; 2024+ files Schedule D for any 1099
        'checking': True,
        'routing_number': "11111111",
        'account_number': "444444444",
        # 'foreign_account': 'FRANCE',
        'phone': '6465555555',
        'email': 'martialren@gmail.com',
        'health_savings_account': False,
        'health_savings_account_contributions': 0,
        'health_savings_account_employer_contributions': 0,
        'health_savings_account_distributions': 0,
        'medical_expenses': 0,
        'virtual_currency': False,
    }

    override_stuff = {
        'address_street_and_number': next(iter(j['W2']))['Address'],
        'address_apt': next(iter(j['W2']))['Address_apt'],
        'address_city': next(iter(j['W2']))['Address_city'],
        'address_state': next(iter(j['W2']))['Address_state'],
        'address_zip': next(iter(j['W2']))['Address_zip'],
        'ssn': '200112222'
    }

    data = {}
    data.update(additional_info)
    data.update(j)  # input.json overrides defaults (e.g. filing_status)
    data['single'] = data['filing_status'] == 'single'  # legacy (2018-2023) computations read d['single']
    data[override_keyword] = override_stuff

    if '1099' not in data:
        data['1099'] = []
    data['1099'].extend(
        [
            # for banks that give you a 1099-INT (but you didn't bother include the file)
            # {"Institution": "JPMORGAN CHASE BANK NA", "Interest": 3.11},
            # {"Institution": "JPMORGAN CHASE BANK NA", "Interest": 10.29},
        ]
    )

    return data


def save_json(data, out):
    with open(out, 'w+') as f:
        json.dump(data, f, indent=4)


def process_year(year, states, worksheets, summary, carryover, data_dir="."):
    output_dir = os.path.join(data_dir, "output", year)
    os.makedirs(output_dir, exist_ok=True)
    save_json(data=states, out=os.path.join(output_dir, "data" + json_extension))
    save_json(data=worksheets, out=os.path.join(output_dir, "worksheet" + json_extension))
    save_json(data=summary, out=os.path.join(output_dir, "summary" + json_extension))
    save_json(data=carryover, out=os.path.join(output_dir, "carryover" + json_extension))


FILL_FUNCTIONS = {
    "2023": fill_taxes_2023,
    "2024": fill_taxes_2024,
    "2025": fill_taxes_2025,
    "2026": fill_taxes_2026,  # a few rules provisional, see forms/2026/notes.md
}


def main(years, data_dir="."):
    carryover = None
    for year in years:
        data = gather_inputs(year, data_dir=data_dir)
        # a 'prior_year' block in input.json wins over the chained carryover (the prior year's input may be example data)
        if carryover is not None and 'prior_year' not in data:
            data['prior_year'] = carryover

        fill_func = FILL_FUNCTIONS[year]
        if year == "2023":
            # frozen legacy interface - returns 3-tuple, no carryover
            states, worksheets, summary = fill_func(d=data, output_2022=None)
            carryover = extract_carryover(states)
        else:
            states, worksheets, summary, carryover = fill_func(d=data)

        process_year(year, states, worksheets, summary, carryover, data_dir=data_dir)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Compute taxes and save the JSON outputs')
    # 2026 is JSON only (no PDFs yet), so it is here but not in main.py all_years
    parser.add_argument('years', nargs='*', default=list(FILL_FUNCTIONS), help='tax years, in order (default: all)')
    parser.add_argument('--data-dir', default='.', help='folder holding input_data/ and output/ (default: the repo)')
    args = parser.parse_args()
    main(args.years, data_dir=args.data_dir)
