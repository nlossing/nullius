# Orbit Bench — private local integration

The catalogue uses its own profile and cache under `.local/`. Start the
web app from this checkout with the same profile the CLI uses.

```bash
uv run --no-project --with-requirements app/requirements.txt python app/orbit_bench/manage.py serve --no-debug
```
