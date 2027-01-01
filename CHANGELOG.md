# Changelog

## Unreleased — first PyPI release preparation

- Add CLI schema inference and comparison with JSON reports, sample mode, and CI exit codes.
- Flatten heterogeneous unions and merge same-type variants deterministically.
- Detect union changes, including nested object changes.
- Detect required/optional field drift under explicit compatibility policies.
- Report unknown observations without treating them as concrete type changes.
- Reject invalid JSON, duplicate keys, cycles and non-finite values.
- Add regression tests, type checks, and guarded PyPI Trusted Publishing.

## 0.1.0 — 2026-10-14

- Added JSON-like schema inference, schema merging, and structured compatibility diffs.
