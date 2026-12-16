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
processes** for the two bundled routers. The launcher puts `nullius-paired` on
the local PATH. The remote runner and container images lack these installations.
If upgrading, rerun `manage.py orbit` and `manage.py digitalmate --version all`
to record local paths by revision. Only the pins travel with the benchmark.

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

## Choose a router and model

In **Run builder**, select **Orbit paired bench**, **Nullius** and **Development**.
In **Setup**, select one router. Under **Model → Any of your choice**, select a
provider and enter the full model ID. Use the `model` setup with `--model` on
the command line. The relay records each call and enforces the spending cap.

**Orbit continuity strategy** uses the Decisions API. For example, choose
`typesafe/jev-1.14` on OpenRouter. Install the bridge pinned in `orbit.json`
from GitHub or a local repository.

```bash
python3 app/orbit_bench/manage.py orbit
python3 app/orbit_bench/manage.py orbit --source /path/to/orbit
python3 app/orbit_bench/manage.py standard check
python3 app/orbit_bench/manage.py standard prove orbit-paired-continuity --dataset paired-development --limit 2 --jobs app/orbit_bench/.local/jobs
python3 app/orbit_bench/manage.py standard run orbit-paired-continuity model --dataset paired-development --provider openrouter --model typesafe/jev-1.14 --limit 2 --max-usd 0.10 --jobs app/orbit_bench/.local/jobs
```

In **Settings → Model prices**, check the rates for your exact model ID.
A custom provider for Orbit must support `/decisions`.

`--bench-option strategy=NAME` chooses one of Orbit's strategies; `shipped`, the
default, is Orbit's own (`meaning_current` at the pin). In **Setup**, select
**DigitalMate Beebou** under **Agents**. If several agents are selected,
choose Beebou under **Settings** to see **DigitalMate version**. Selecting
Orbit there shows **Strategy**.

**DigitalMate's Beebou** is the other participant. DigitalMate has no routing call:
its Home agent decides by the tool it reaches for, so `dm_router.py` imports Beebou's
own instruction and tools from the pinned checkout, gives it the case as a Home whose
earlier conversations are Bees with one task each, and reads its first decisive call -
`dispatch` names a conversation, `create_bee` is new, `ask_choice` is clarify. Its
pieces run under the driver's Python. By default, `digitalmate` prepares
`baseline`. The baseline is the
untagged DigitalMate `main` commit [1b81c805](https://github.com/openJiuwen-ai/DigitalMate/commit/1b81c805fd3caf59a57f26fa8fd5ac100ba4b833),
merged on 2026-12-09 at 00:24 UTC+8 in [PR #4885](https://github.com/openJiuwen-ai/DigitalMate/pull/4885). Use
`--version all` to also prepare `v0.2.0` (5379ac1d) and `main-20261216`
(02ceaf29). Each has a separate checkout pinned in `digitalmate.json`.
Choose a version in **Setup → Settings** or pass it as a benchmark option.
If a cached checkout has the wrong revision, add `--fresh` to prepare a new
checkout and keep the old one intact.

```bash
python3 app/orbit_bench/manage.py digitalmate
python3 app/orbit_bench/manage.py digitalmate --version all
python3 app/orbit_bench/manage.py digitalmate --version v0.2.0 --source /path/to/DigitalMate
python3 app/orbit_bench/manage.py standard run orbit-paired-continuity model --bench-option agent=beebou --bench-option digitalmate_version=v0.2.0 --dataset paired-development --provider openrouter --model deepseek/deepseek-v4-flash --limit 2 --max-usd 0.10 --jobs app/orbit_bench/.local/jobs
```

Choose a model that supports chat completions with tools, such as
`deepseek/deepseek-v4-flash` on OpenRouter. Check the provider's model ID
and tool support before launching.

The 900-second case limit covers four independent requests with up to six
chat steps each. Every step uses Beebou's configured output and time limits
(4,096 tokens and 90 seconds). A truncated reply counts as incomplete.
A timeout, disconnect or partial response ends the case without repeating a
potentially billable call. A decisive tool call must have JSON object arguments.
The benchmark scores the routing decision and checks the target for dispatch.
To reproduce a serving route on OpenRouter, choose **Served by** in the
Model step or pass `--served-by siliconflow` for a model it serves.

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
