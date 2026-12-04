# Orbit paired bench — private local integration

`orbit-paired-continuity` tests conversation routing: for each request, the
answer is the conversation it continues, `new`, or `clarify`. Its cases are
imported from paired-bench (`nlossing/paired-bench`, a SHA-256 repository at the
pinned commit in its `standard.json`). A case is a group's four requests, asked
of one history: it is solved when all four are right. Cases run under hidden
names, in a hidden order, so a name or a place never tells the answer. Each
family is a dataset of its own, for example `paired-development-reference`; the
splits are `paired-development`, `paired-validation` and `paired-lockbox`.

The catalogue uses its own profile and cache under `.local/`. Start the
web app from this checkout with the same profile the CLI uses. Choose **local
processes** for the bundled routers. The launcher puts `nullius-paired` on
the local PATH. The remote runner and container images lack these installations.

```bash
uv run --no-project --with-requirements app/requirements.txt python app/orbit_bench/manage.py serve --no-debug
```

The cases live in the private `nlossing/paired-bench` repository. Nullius can
fetch them with your Git credentials. To use a local clone, run `prepare --local`
and enter its folder when prompted. For scripts, pass the folder or URL with
`--source`. The repository must contain the pinned commit. Only committed
files at that revision enter the cache.

```bash
python3 app/orbit_bench/manage.py prepare --local
python3 app/orbit_bench/manage.py prepare --source /path/to/paired-bench
python3 app/orbit_bench/manage.py prepare --source https://github.com/nlossing/paired-bench
```

The Original setup runs Orbit's own router, asked each request on its own; its
Jev calls go through the relay, which records them and stops a run at its
spending cap. Install the bridge pinned in `orbit.json` from GitHub or a local Orbit repository.

```bash
python3 app/orbit_bench/manage.py orbit
python3 app/orbit_bench/manage.py orbit --source /path/to/orbit
python3 app/orbit_bench/manage.py standard check
python3 app/orbit_bench/manage.py standard prove orbit-paired-continuity --dataset paired-development --limit 2 --jobs app/orbit_bench/.local/jobs
python3 app/orbit_bench/manage.py standard run orbit-paired-continuity original --dataset paired-development --provider openrouter --model typesafe/jev-1.14 --limit 2 --max-usd 0.10 --jobs app/orbit_bench/.local/jobs
```

A spending cap needs a price for Jev: set one with `manage.py prices set typesafe/jev-1.14 0.05 0.05`
(USD per million tokens; Jev charged about 0.042 for input and nothing for output in December 2026).
Custom providers must expose `/decisions` and accept the selected model ID as sent.

`--bench-option strategy=NAME` chooses one of Orbit's strategies; `shipped`, the
default, is Orbit's own (`meaning_current` at the pin).

Other agents run as ordinary Nullius participants, provided they have proven
`agent.task/v1`. Each case starts fresh.

Nullius counts correct requests in Solved and the solve rates. Each case
earns a passing verdict only when all four requests are correct. The paired
report gives the share of cases that pass (group consistency) and balanced
accuracy across requests. Run it on a complete split with one attempt per
case using the driver's Python.

```bash
/path/to/driver/.venv/bin/python app/orbit_bench/aggregate_paired.py /path/to/job --split development
/path/to/driver/.venv/bin/python app/orbit_bench/test_paired.py
```

Freeze choices before validation and lockbox. The expected answers have not had
their independent review yet, so results are provisional. Lockbox questions are
hidden when choosing cases, but running it exposes its prompts in local evidence.
