"""Offline preparation tests. Run with the app Python and PYTHONPATH=app."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import manage
from nullius.standard.contract import definitions
from nullius.standard.requirements import hostreq, install
from nullius.standard.runner import payload


class Preparation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.here = self.root / manage.DEFAULT
        shutil.copytree(manage.BENCHMARKS / manage.DEFAULT, self.here, ignore=shutil.ignore_patterns('.local', '*.txt'))
        self.enterContext(patch.multiple(manage, BENCHMARKS=self.root, LOCAL=self.root))

    def test_orbit_import_filters_secrets_and_only_the_pin_affects_the_snapshot(self):
        with patch.dict(os.environ, MODEL_API_KEY='dummy'), patch.object(subprocess, 'run') as check, \
                patch.object(install, 'packages', return_value=self.root):
            manage.prepare('orbit', [])
        self.assertNotIn('MODEL_API_KEY', check.call_args.kwargs['env'])
        manifest = self.here / 'orbit.json'
        pin = json.loads(manifest.read_text())
        definition = {'_here': str(self.here)}
        digest = payload.digest(definition)
        self.assertTrue(digest)
        (self.here / '.local' / pin['tested']).write_text('/another/python')
        (self.here / 'orbit-python.txt').write_text('/legacy/python')
        self.assertEqual(payload.digest(definition), digest)
        manifest.write_text(json.dumps(dict(pin, tested='0' * 40)))
        self.assertNotEqual(payload.digest(definition), digest)

    def test_routers_require_an_explicit_provider_model(self):
        bench = definitions.get('benchmark', manage.DEFAULT, str(manage.CATALOGUE))
        for agent, api in [('continuity_strategy', 'decisions'), ('beebou', 'chat')]:
            with self.subTest(agent=agent):
                self.assertIsNone(definitions.setup(bench, 'original', provider='openrouter', agent=agent)[0])
                self.assertIsNone(definitions.setup(bench, 'model', provider='openrouter', agent=agent)[0])
                setup, error = definitions.setup(bench, 'model', 'vendor/custom', 'openrouter', agent)
                self.assertEqual(error, '')
                self.assertEqual(setup['sent'], 'vendor/custom')
                self.assertEqual(setup['model']['apis'], [api])

    def test_only_the_bundled_routers_need_the_local_launcher(self):
        bench = definitions.get('benchmark', manage.DEFAULT, str(manage.CATALOGUE))
        for setup in ('original', 'model', 'yours'):
            for agent in ('continuity_strategy', 'beebou'):
                options, errors = definitions.bench_options_of(bench, 'paired-development', {'agent': agent}, setup)
                self.assertFalse(errors)
                hosts = definitions.option_needs(bench, options)['host']
                self.assertEqual(hosts, [] if setup == 'yours' else ['paired_routers'])
                self.assertEqual(hostreq.in_image(bench, hosts), [])
                self.assertEqual(list(hostreq.problems(bench, hosts, lambda name: None)), hosts)
                self.assertFalse(hostreq.problems(bench, hosts, lambda name: shutil.which(name, path=str(manage.ROOT / 'bin'))))


if __name__ == '__main__':
    unittest.main()
