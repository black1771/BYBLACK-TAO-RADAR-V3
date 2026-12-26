# Security Policy

## Reporting a vulnerability

Please do not publish exploitable security details in a public issue. Contact the repository maintainer privately through the contact method listed on the GitHub profile and include reproduction steps, affected versions, and impact.

## Operational safety

The scanner connects to third-party miner endpoints. Use conservative timeouts and concurrency, respect network rules, and avoid disruptive traffic. Never commit wallet seed phrases, private keys, API tokens, passwords, or `.env` files.
