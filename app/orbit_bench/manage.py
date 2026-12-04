"""Run Nullius with the isolated Orbit catalogue and profile."""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
APP = ROOT.parent
LOCAL = ROOT / '.local'
CATALOGUE = ROOT / 'catalogue'


def main():
    temp = LOCAL / 'tmp'
    temp.mkdir(parents=True, exist_ok=True)
    os.environ.update(PATH=str(ROOT / 'bin') + os.pathsep + os.environ.get('PATH', os.defpath),
                      PYTHONPATH=str(APP), NULLIUS_HOME=str(LOCAL / 'profile'),
                      NULLIUS_CATALOGUE=str(CATALOGUE), STANDARD_DIR=str(LOCAL / 'standard'),
                      TMPDIR=str(temp), UV_CACHE_DIR=str(LOCAL / 'uv-cache'))
    os.execv(sys.executable, [sys.executable, '-m', 'nullius', *sys.argv[1:]])


if __name__ == '__main__':
    main()
