# Backlog

Dated open items.

- 2026-09-04: `mypy --ignore-missing-imports --follow-imports=skip
  custom_components/bond_pro` reports 29 errors in five files, including a real
  type mismatch in `button.py` (`mutually_exclusive` given a string where an
  `Action` is expected). Review each, then add mypy to the Test workflow.
- 2026-09-04: install the release GitHub App on this repository and set
  `RELEASE_AUTOMATION_CLIENT_ID` and `RELEASE_AUTOMATION_PRIVATE_KEY`; until then
  version bumps are manual (see `operations.md`).
- 2026-12-06: add a 256 by 256 pixel `custom_components/bond_pro/brand/icon.png`, and
  optionally a 512 by 512 `icon@2x.png`, then drop the `brands` ignore from
  `validate.yml`. Since core 2026.3 a local icon replaces a `home-assistant/brands`
  listing, and the Marketplace catalog accepts no ignored checks.
- 2026-09-04: three Dependabot PRs (CodeQL init and analyze pins, aioresponses floor)
  are open and pass their checks; merge or close them deliberately.
