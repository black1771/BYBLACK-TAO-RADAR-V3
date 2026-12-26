# Contributing

Thanks for considering a contribution to BYBLACK TAO RADAR V3.

## Before opening a pull request

1. Explain the problem and the intended behavior change.
2. Keep TCP connectivity measurements distinct from inference/model-quality claims.
3. Add or update unit tests for behavior changes.
4. Run `python -m unittest discover -s tests -v`.
5. Run `python -m compileall -q .`.
6. Do not commit credentials, wallet files, private keys, local environment files, or personal data.
7. Do not increase scan concurrency or scope without documenting the network impact and safety controls.

## Pull requests

Use a focused branch and describe the test results, data/schema changes, and any operational risks. Do not include unrelated backup archives or generated virtual environments.
