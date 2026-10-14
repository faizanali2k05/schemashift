# schemashift

Infer small JSON-like contracts and compare versions in CI before payload drift reaches consumers.

```bash
python -m pip install schemashift
```

```python
from schemashift import diff, infer_schema

old = infer_schema({"id": 1, "name": "Ada"})
new = infer_schema({"id": "1", "name": "Ada", "active": True})

for change in diff(old, new):
    print(change.path, change.kind, change.breaking)
```

The core is intentionally offline and dependency-free. `infer_schema()` handles JSON-like values, `merge_schemas()` combines observed samples, and `diff()` returns structured changes that can be rendered into CI annotations or release checks.

An added field is classified as non-breaking by default; removed fields and type changes are breaking. This makes the default useful for additive event evolution. For strict input contracts, call `diff(old, new, added_fields_breaking=True)`. Arrays inspect all observed elements and preserve heterogeneous shapes as structured unions.
