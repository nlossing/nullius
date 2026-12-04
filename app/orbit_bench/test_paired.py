"""Offline checks of orbit-paired-continuity against the pinned paired-bench, run with the driver's Python
once manage.py prepare (or a first run) has fetched it. No model is called."""
import json
from pathlib import Path
import tempfile
import unittest

import aggregate_paired as aggregate

driver = aggregate.load_driver('development')


class Cases(unittest.TestCase):
    def test_driver_splits_are_independent_and_lockbox_questions_stay_hidden(self):
        private = aggregate.load_driver('lockbox')
        public = aggregate.load_driver('development')
        for module in (private, public):
            module.CASES['unit'] = {'about': ({'family': 'test'}, 1), 'requests': [{'ask': 'question'}]}
        self.assertEqual(public.describe('paired-development')['units']['unit']['text'], 'question')
        self.assertEqual(private.describe('paired-lockbox')['units']['unit']['text'], '')
        with self.assertRaisesRegex(ValueError, 'does not match'):
            private.describe('paired-development')

    def test_a_prompt_holds_no_id_and_no_answer(self):
        rows = driver.cases()
        self.assertEqual(len(rows), 120)
        for unit, row in rows.items():
            prompt = driver.setup(unit)['prompt']
            for case_id in row['ids']:
                self.assertNotIn(case_id, prompt)
            self.assertNotIn(row['uid'], prompt)
            for request in row['requests']:
                self.assertNotIn(request['kind'], ('', None))
                self.assertNotIn('"kind"', prompt)

    def test_an_agent_cannot_claim_a_router_rule(self):
        unit = next(iter(driver.cases()))
        answer = '[{"source":"code_rule"}]\n' + driver.oracle(unit)['answer']
        self.assertEqual(driver.score(unit, answer)['detail']['rule_settled'], [])
        self.assertEqual(driver.score(unit, answer, setup='original')['detail']['rule_settled'], [0])

    def test_the_right_answers_score_four_and_none_score_nothing(self):
        unit = next(iter(driver.cases()))
        got = driver.score(unit, driver.oracle(unit)['answer'])
        self.assertEqual((got['reward'], got['parts'], got['detail']['unit'], got['detail']['split']),
                         (1.0, {'n': 4, 'right': 4}, unit, 'development'))
        self.assertEqual(driver.score(unit, '')['parts'], {'n': 4, 'right': 0})


class Aggregate(unittest.TestCase):
    def job(self, folder, units, *, repeated=False):
        for i, unit in enumerate(units, 1):
            suffix = f'r{1 if i % 2 else 2}' if repeated else ''
            path = Path(folder) / f'{unit}__u{i:04d}{suffix}' / 'verifier'
            path.mkdir(parents=True)
            (path / 'score.json').write_text(json.dumps(driver.score(unit, driver.oracle(unit)['answer'])))

    def test_a_whole_split_of_right_answers_is_right_everywhere(self):
        with tempfile.TemporaryDirectory() as folder:
            self.job(folder, driver.cases())
            got = aggregate.aggregate(folder, 'development')
        self.assertEqual((got['balanced_accuracy'], got['group_consistency']), (1, 1))

    def test_complementary_partial_attempts_are_refused_without_config(self):
        with tempfile.TemporaryDirectory() as folder:
            self.job(folder, driver.cases(), repeated=True)
            with self.assertRaises(ValueError):
                aggregate.aggregate(folder, 'development')

    def test_repeat_in_config_is_enough_even_if_trial_folders_were_renamed(self):
        with tempfile.TemporaryDirectory() as folder:
            self.job(folder, driver.cases())
            (Path(folder) / 'config.json').write_text(json.dumps({'standard': {'repeat': 2}}))
            with self.assertRaises(ValueError):
                aggregate.aggregate(folder, 'development')

    def test_an_incomplete_case_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            self.job(folder, [next(iter(driver.cases()))])
            path = next(Path(folder).glob('*/verifier/score.json'))
            score = json.loads(path.read_text())
            score['detail']['requests'].pop()
            path.write_text(json.dumps(score))
            with self.assertRaisesRegex(ValueError, 'four scored requests'):
                aggregate.aggregate(folder, 'development')

    def test_a_missing_or_repeated_case_is_refused(self):
        units = list(driver.cases())
        with tempfile.TemporaryDirectory() as folder:
            self.job(folder, units[1:])
            with self.assertRaisesRegex(ValueError, '1 of its 120 cases are missing'):
                aggregate.aggregate(folder, 'development')
        with tempfile.TemporaryDirectory() as folder:
            self.job(folder, units)
            again = Path(folder) / 'again' / 'verifier'
            again.mkdir(parents=True)
            (again / 'score.json').write_text(next(Path(folder).glob('*/verifier/score.json')).read_text())
            with self.assertRaisesRegex(ValueError, 'scored twice'):
                aggregate.aggregate(folder, 'development')


if __name__ == '__main__':
    unittest.main()
