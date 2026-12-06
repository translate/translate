# Agents guidance for translate-toolkit

## Commit messages

- Use a Conventional Commits subject such as `fix(storage): preserve line endings`.
  The scope is optional. Leave a blank line after the subject and include a concise
  body explaining why the change was needed. Add a `Fixes #123` line in the body
  for each GitHub issue the commit resolves.

## Code and documentation

- Preserve public Python APIs, CLI defaults, and file-format behavior unless the
  task calls for a change. Follow the [deprecation guide](docs/developers/deprecation.rst)
  when phasing out existing behavior.
- Use the [shared safe XML helpers](translate/misc/xml_helpers.py) when parsing
  untrusted XML translation files.
- Update the relevant command, format, or API reference when user-facing behavior
  changes. Follow the [style guide](docs/developers/styleguide.rst) and run
  `make docs` with Python 3.14 or newer for documentation changes under `docs/`.
- Follow the style guide and [REUSE metadata](REUSE.toml) when adding files.
  Record the copyright and license of third-party material, including fixtures.

## Testing and linting

- Install dependencies with `uv sync --all-extras --dev`. See the
  [test workflow](.github/workflows/test.yml) for native dependencies. On a fresh
  environment, run `uv run phpparse --generate` before running tests in parallel
  to avoid races during PHP parser-table generation.
- Use `uv run pytest <path>` for focused tests and
  `uv run python -m pytest tests/` for full verification. Running through `uv`
  puts the installed console scripts on `PATH` for CLI tests.
- Add focused regression tests for parser and converter fixes that check the
  affected output or round trip. Review snapshot diffs for intentional CLI output
  changes. See the [testing guide](docs/developers/testing.rst) for the workflow.
- Run `uv run prek run --all-files` for linting and formatting, including Ruff,
  which is provided by the configured hooks. Also run
  `uv run pylint translate/ tests/` and `uv run ty check`. All three must pass.
