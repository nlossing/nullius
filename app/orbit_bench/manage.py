"""Run Nullius with the isolated Orbit catalogue and profile."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
APP = ROOT.parent
LOCAL = ROOT / '.local'
CATALOGUE = ROOT / 'catalogue'
BENCHMARKS = CATALOGUE / 'benchmarks'
DEFAULT = 'orbit-paired-continuity'


def upstream_for(parser, source, pin, *, local=False):
    """Resolve a URL or check that a local Git folder contains the pinned commit."""
    commit = pin['tested']
    if local or not source.startswith(('https://', 'ssh://', 'git@')):
        folder = Path(source).expanduser().resolve()
        if not source or not folder.is_dir():
            parser.error('Choose an existing Git repository folder.')
        source = str(folder)
        check = subprocess.run(['git', '-C', source, 'cat-file', '-e', commit + '^{commit}'], stderr=subprocess.DEVNULL)
        if check.returncode:
            parser.error(f'{source} must be a Git repository containing commit {commit}.')
    return {'repository': source, 'tested': commit}


def prepare_digitalmate(parser, upstream, pointers, fresh_home):
    from nullius.standard.requirements import install

    spec = {'key': 'digitalmate', 'upstream': upstream}
    pointer = pointers / upstream['tested']
    if not fresh_home and pointer.is_file():
        checkout = pointer.read_text(encoding='utf-8').strip()
    else:
        home = fresh_home or install.HOME
        checkout = install.upstream_dir(spec, home)
        # The installer replaces incomplete directories. Leave any local work intact.
        if not Path(checkout).exists():
            install.upstream(spec, home)
    head = subprocess.run(['git', '-C', checkout, 'rev-parse', '--verify', 'HEAD'], capture_output=True, text=True)
    if head.returncode or head.stdout.strip() != upstream['tested']:
        parser.error(f"{checkout} needs commit {upstream['tested']}. Run again with --fresh to preserve this folder.")
    pointer.write_text(f'{checkout}\n', encoding='utf-8')
    return checkout


def prepare(command, args):
    from nullius.standard.requirements import install

    parser = argparse.ArgumentParser(prog=f'manage.py {command}')
    here = BENCHMARKS / DEFAULT
    if command == 'prepare':
        parser.add_argument('--bench', default=DEFAULT, choices=sorted(p.name for p in BENCHMARKS.iterdir() if p.is_dir()))
        source = parser.add_mutually_exclusive_group(required=True)
        source.add_argument('--source', help='Git repository folder or URL')
        source.add_argument('--local', action='store_true', help='prompt for a local Git repository folder')
        opts = parser.parse_args(args)
        pin = json.loads((BENCHMARKS / opts.bench / 'standard.json').read_text())['upstream']
        path = opts.source
        if opts.local:
            try:
                path = input(f'Local Git folder for {opts.bench}: ').strip().strip('"')
            except EOFError:
                parser.error('Provide a folder with --source PATH when running without a terminal.')
        upstream = upstream_for(parser, path, pin, local=opts.local)
        return install.upstream({'key': opts.bench, 'upstream': upstream})

    pin = json.loads((here / f'{command}.json').read_text())
    parser.add_argument('--source', default=pin['repository'], help='Git folder or URL (default: %(default)s)')
    pointers = here / '.local'
    pointers.mkdir(exist_ok=True)
    if command == 'digitalmate':
        parser.add_argument('--fresh', action='store_true', help='use a new checkout and preserve the existing cache')
        versions = pin['versions']
        parser.add_argument('--version', choices=[*versions, 'all'], default=pin['default'],
                            help='DigitalMate revision to prepare (default: %(default)s)')
        opts = parser.parse_args(args)
        selected = versions.values() if opts.version == 'all' else [versions[opts.version]]
        fresh = tempfile.mkdtemp(dir=LOCAL, prefix='digitalmate-') if opts.fresh else None
        sources = (upstream_for(parser, opts.source, entry) for entry in selected)
        return '\n'.join(prepare_digitalmate(parser, source, pointers, fresh) for source in sources)

    upstream = upstream_for(parser, parser.parse_args(args).source, pin)
    where = install.packages({'key': 'orbit-router', 'upstream': upstream,
                              'install': {'python': pin['python'], 'project': pin['project']}})
    python = Path(where) / '.venv/bin/python'
    subprocess.run([str(python), '-c', 'import orbit_bridge.continuity_strategy.strategy'],
                   check=True, env=install.install_env())
    (pointers / pin['tested']).write_text(f'{python}\n')
    return python


def main():
    temp = LOCAL / 'tmp'
    temp.mkdir(parents=True, exist_ok=True)
    os.environ.update(PATH=str(ROOT / 'bin') + os.pathsep + os.environ.get('PATH', os.defpath),
                      PYTHONPATH=str(APP), NULLIUS_HOME=str(LOCAL / 'profile'),
                      NULLIUS_CATALOGUE=str(CATALOGUE), STANDARD_DIR=str(LOCAL / 'standard'),
                      TMPDIR=str(temp), UV_CACHE_DIR=str(LOCAL / 'uv-cache'))
    args = sys.argv[1:]
    if args and args[0] in ('prepare', 'orbit', 'digitalmate'):
        sys.path.insert(0, str(APP))
        print(prepare(args[0], args[1:]))
        return
    os.execv(sys.executable, [sys.executable, '-m', 'nullius', *args])


if __name__ == '__main__':
    main()
