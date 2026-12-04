"""Orbit's paired metrics for one complete split of an orbit-paired-continuity job, from its trials' scores.

Run with the driver's Python, which has paired-bench. Each case's four answers are put back under paired-bench's
own ids, and paired-bench's report_row computes every figure a reported run owes: balanced accuracy, join-or-new,
group consistency, the older-gold gap, the error rates, family recall and the template interval. Use a single-attempt
job with exactly one score per case.
"""
import argparse
import importlib.util
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent / 'catalogue/benchmarks/orbit-paired-continuity'


def load_driver(split):
    spec = importlib.util.spec_from_file_location('paired_driver', HERE / 'driver.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.DATASET = module.PREFIX + split
    return module


def aggregate(job, split):
    job = Path(job)
    config = job / 'config.json'
    standard = json.loads(config.read_text(encoding='utf-8')).get('standard', {}) if config.is_file() else {}
    scores = sorted(job.glob('*/verifier/score.json'))
    # The runner names repeated trials <unit>__u0001r1, even if only one attempt left a score.
    if standard.get('repeat', 1) != 1 or any(re.search(r'__u\d+r\d+$', p.parents[1].name) for p in scores):
        raise ValueError('repeated attempts cannot be pooled: use a job run with --attempts 1')
    driver = load_driver(split)
    from paired_bench.cases import paired_cases
    from paired_bench.metrics import report_row
    rows, answers, ruled, seen = driver.cases(), {}, set(), set()
    for path in scores:
        detail = json.loads(path.read_text()).get('detail') or {}
        unit = detail.get('unit')
        row = rows.get(unit)
        if detail.get('split') != split or row is None:
            raise ValueError(f'{path}: not a case of {split}')
        if unit in seen:
            raise ValueError(f'{unit} is scored twice: expected one score per case')
        seen.add(unit)
        requests = detail.get('requests')
        if not isinstance(requests, list) or len(requests) != len(row['ids']):
            raise ValueError(f'{path}: expected four scored requests')
        settled = detail.get('rule_settled', [])
        for n, case_id in enumerate(row['ids']):
            picked = requests[n]['picked']
            answers[case_id] = row['names'].get(picked, picked)
            if n in settled:
                ruled.add(case_id)
    cases = paired_cases(split)
    if set(answers) != {case.id for case in cases}:
        raise ValueError(f'need one complete {split} split: {len(rows) - len(seen)} of its {len(rows)} cases are missing')
    return report_row(cases, answers, rule_settled=frozenset(ruled))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('job', type=Path)
    parser.add_argument('--split', choices=['development', 'validation', 'lockbox'], required=True)
    args = parser.parse_args()
    print(json.dumps(aggregate(args.job, args.split), indent=2))
