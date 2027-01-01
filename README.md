# SchemaShift

**Catch breaking JSON payload changes before they reach API consumers.**

SchemaShift infers lightweight schemas from observed JSON values and compares them
offline. The library and CLI have zero runtime dependencies.

[![CI](https://github.com/faizanali2k05/schemashift/actions/workflows/ci.yml/badge.svg)](https://github.com/faizanali2k05/schemashift/actions/workflows/ci.yml)

## Installation

Before the first PyPI release:

```bash
pip install git+https://github.com/faizanali2k05/schemashift.git
```

After publication:

```bash
pip install schemashift
```

## CLI quick start

Create two JSON payloads:

```bash
printf '%s\n' '{"id":1,"name":"Ada"}' > before.json
printf '%s\n' '{"id":"1","name":"Ada","active":true}' > after.json
schemashift compare before.json after.json
```

The result is deterministic:

```text
CHANGE $.active: added
BREAKING $.id: type_changed
1 breaking change(s), 2 total.
```

```bash
# Generate the inferred schema
schemashift infer before.json

# Machine-readable report for CI
schemashift compare before.json after.json --format json

# Compare nonempty arrays of sample payloads instead of single payloads
schemashift compare old-samples.json new-samples.json --samples

# Treat newly required input fields and additions as breaking
schemashift compare before.json after.json --strict-input

# Fail even for changes not classified as breaking
schemashift compare before.json after.json --fail-on-change
```

Exit codes: **0** for no blocking changes, **1** for blocking changes and
**2** for invalid input or usage.

## Python API

```python
from schemashift import diff, infer_schema, merge_schemas

old = merge_schemas([
    infer_schema({"id": 1, "name": "Ada"}),
    infer_schema({"id": 2, "name": "Lin"}),
])
new = merge_schemas([
    infer_schema({"id": 1}),
    infer_schema({"id": 2, "name": "Lin"}),
])

for change in diff(old, new):
    print(change.path, change.kind, change.breaking)
# $.name required_removed True
```

The public schema format is a compact internal representation, not the JSON
Schema standard. Object properties and inferred required keys are sorted. Arrays
combine all observed elements; mixed types are represented by flattened unions.

## Compatibility policy

| Change | Output (default) | Strict input |
| --- | --- | --- |
| Field added | Compatible | Breaking |
| Field removed | Breaking | Breaking |
| Concrete type changed | Breaking | Breaking |
| Existing field becomes optional | Breaking | Compatible |
| Existing field becomes required | Compatible | Breaking |
| Union variant added or removed | Breaking | Breaking |
| Unknown observation (e.g. empty array) | Reported, not proven breaking | Reported, not proven breaking |

Strict input is a deliberately conservative project policy, not a formal
compatibility proof. Set `added_fields_breaking=True` in the Python API.

**Limitations:** Inference reflects only the supplied observations; it cannot
discover unseen shapes or guarantee API compatibility. Empty arrays do not
establish item types. Constraints such as numeric bounds, enums, formats,
and semantic behavior are not inferred. Use representative samples and
`--fail-on-change` if unknown observations must also block CI.

## Review payload changes in CI

Commit representative before and after fixtures (synthetic or non-sensitive),
then add the following step to your existing test job:

```yaml
- run: pip install git+https://github.com/faizanali2k05/schemashift.git
- run: schemashift compare contracts/before.json contracts/after.json --samples
```

For real CI, pin the package version or reviewed commit once available.

## Publishing

The manually triggered `.github/workflows/publish.yml` workflow tests, builds,
checks, and smoke-tests the distributions before a separate Trusted Publishing
job. Configure a pending PyPI publisher with project `schemashift`, owner
`faizanali2k05`, repository `schemashift`, workflow `publish.yml`, and
environment `pypi`. Review CI and protect the release environment before
triggering publication from `main`.

[MIT License](LICENSE)
