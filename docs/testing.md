# Testing your driver

This guide covers every step from first run to production-ready delivery — local testing in isolation, manifest validation, protection, and packaging.

---

## 1. Test in isolation (no Kno required)

The fastest way to validate a driver is to run it directly in Python, without installing it into Kno at all.

### Using the test harness

```bash
python tools/test_harness.py plugins/driver_my_connector \
  --param api_url=https://api.example.com/items \
  --param api_key=my-secret-key \
  --param max_items=5
```

The harness will:
1. Load and validate `manifest.json`
2. Import the entry file
3. Call `run(params, progress_callback)` with the params you passed
4. Print the progress events in real time
5. Print a summary of the chunks returned

Expected output:
```
Loading driver_my_connector from plugins/driver_my_connector ...
✓ manifest.json valid
✓ entry driver.py found

Running driver with 3 param(s) ...
{"type": "scan", "total": 5}
{"type": "loading", "file": "Article 1", "index": 1, "total": 5}
{"type": "loading", "file": "Article 2", "index": 2, "total": 5}
...

✓ 5 chunk(s) returned

Sample chunks:
  [0] title="Article 1" source="driver_my_connector" content_len=342
  [1] title="Article 2" source="driver_my_connector" content_len=218
  ...

✓ All chunks have required fields (title, content, source)
```

### Manual test script

If you prefer to write your own test, use the standard `importlib` loader — the same mechanism Kno uses internally:

```python
# test_driver.py
import importlib.util

spec   = importlib.util.spec_from_file_location(
    "driver", "plugins/driver_my_connector/driver.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

def progress(event):
    print(event)

chunks = module.run(
    params={
        "api_url":   "https://api.example.com/items",
        "api_key":   "test-key",
        "max_items": "5",
    },
    progress_callback=progress
)

print(f"\n{len(chunks)} chunk(s) returned")
for c in chunks[:3]:
    print(f"  [{c['title']}] — {c['content'][:80]}")
```

> **Note** — all `params` values are strings, exactly as Kno passes them from the admin form. Always cast explicitly in `run()`:
> ```python
> max_items = int(params.get("max_items", "100"))
> ```

---

## 2. Validate the manifest

Before deploying, always validate `manifest.json` with the provided linter:

```bash
python tools/validate_manifest.py plugins/driver_my_connector/manifest.json
```

The validator checks:
- Required fields are present (`id`, `name`, `type`, `entry`)
- `type` is one of `api`, `script`, `sql`, `blob`
- The file referenced by `entry` exists in the driver folder
- Every param has `key`, `label`, and `type`
- `select` params have a non-empty `options` array
- `id` matches the folder name

Fix every error before deploying — Kno silently skips any driver with an invalid manifest.

---

## 3. Validate chunk output

Every chunk returned by `run()` must have three mandatory fields. The test harness checks this automatically, but you can also verify manually:

```python
required = {"title", "content", "source"}

for i, chunk in enumerate(chunks):
    missing = required - set(chunk.keys())
    if missing:
        print(f"[ERROR] chunk {i} missing fields: {missing}")
    if not chunk.get("content"):
        print(f"[WARN]  chunk {i} has empty content — will be ignored by Kno")
```

Common issues:

| Problem | Effect in Kno | Fix |
|---|---|---|
| `content` is `None` or `""` | Chunk silently skipped | Always provide a non-empty string |
| `title` is missing | Driver fails to load | Set a fallback: `item.get("title", f"Item {i}")` |
| `source` is missing | Driver fails to load | Hardcode your driver id as the source |
| `content` is a non-string type | Indexing error | Cast with `str(value)` |

---

## 4. Compile and protect

Once your driver is tested and working, compile it before distributing.

### `.pyc` — standard bytecode (recommended for most cases)

```bash
# Compile
python3 -m py_compile driver.py

# The .pyc lands in __pycache__/ — copy and rename it
cp __pycache__/driver.cpython-312.pyc driver_my_connector/driver.pyc

# Remove the source file from the delivery folder
rm driver_my_connector/driver.py
```

Update `manifest.json`:
```json
"entry": "driver.pyc"
```

Verify the compiled version still works:
```bash
python tools/test_harness.py plugins/driver_my_connector \
  --param api_url=https://api.example.com/items
```

> `.pyc` files are bytecode, not native binaries. They can be decompiled with tools like `uncompyle6`. If your logic is sensitive, use Cython instead.

---

### Cython `.so` / `.pyd` — native binary (maximum protection)

Cython compiles Python to C, then to a native shared library. The result is opaque and not decompilable.

**Prerequisites:**
```bash
pip install cython
# Linux/macOS: gcc or clang must be available
# Windows: MSVC (Visual Studio Build Tools) or MinGW
```

**Linux / macOS:**
```bash
cython --embed driver.py -o driver.c

gcc -shared -fPIC -o driver.so driver.c \
    $(python3-config --includes --ldflags)

# Update manifest.json
# "entry": "driver.so"
```

**Windows:**
```bat
cython --embed driver.py -o driver.c

cl /LD driver.c /Fe:driver.pyd ^
   /I "%PYTHON_DIR%\include" ^
   /link "%PYTHON_DIR%\libs\python312.lib"

REM Update manifest.json
REM "entry": "driver.pyd"
```

> ⚠️ **Platform-specific binaries** — a `.so` compiled on Linux x64 will not run on macOS or Windows. If you distribute to multiple platforms, you must compile once per target OS + architecture.

| Target | Extension | Compile on |
|---|---|---|
| Linux x64 | `.so` | Linux x64 machine or Docker |
| macOS Intel | `.so` | macOS Intel (x86_64) |
| macOS Apple Silicon | `.so` | macOS ARM (M1/M2/M3) |
| Windows x64 | `.pyd` | Windows x64 with MSVC or MinGW |

---

## 5. Package for delivery

Use the build tool to produce a clean, versioned zip ready for deployment:

```bash
python tools/build_driver.py plugins/driver_my_connector --output ./dist
```

This will:
1. Validate `manifest.json`
2. Compile `driver.py` → `driver.pyc` (if not already compiled)
3. Copy `manifest.json` + compiled entry file into a clean temp folder
4. Create `dist/driver_my_connector_v1.0.0.zip`

The zip contains only what the client needs:

```
driver_my_connector/
├── manifest.json        ← always included
├── driver.pyc           ← compiled entry (source excluded)
└── README.txt           ← optional, if present in source folder
```

**Manual packaging** (without the build tool):
```bash
mkdir -p dist/driver_my_connector
cp manifest.json dist/driver_my_connector/
cp driver.pyc    dist/driver_my_connector/
cd dist && zip -r driver_my_connector_v1.0.0.zip driver_my_connector/
```

---

## 6. Install and verify in Kno

1. Copy the driver folder into the `plugins/` directory next to the Kno binary
2. Open the Kno admin interface
3. Navigate to **Admin → Sources**
4. The driver should appear in the connector list immediately (no restart required)
5. Create a new source, fill in the parameters, choose a target collection
6. Click **Index** and observe the real-time progress bar

If the driver does not appear, check the following:

```
plugins/
└── driver_my_connector/      ← folder name must match manifest "id"
    ├── manifest.json          ← must be valid JSON with required fields
    └── driver.pyc             ← must match "entry" field in manifest
```

---

## 7. Checklist before delivery

```
□ manifest.json passes validate_manifest.py with zero errors
□ run() returns at least one chunk with a valid test dataset
□ All chunks have non-empty title, content, source
□ progress_callback is called (scan then loading events)
□ Driver compiled to .pyc or .so — source .py removed from delivery
□ manifest.json "entry" updated to point to the compiled file
□ Tested with compiled file (not just source)
□ Packaged as a clean zip with only manifest.json + compiled entry
□ Installed and verified in a real Kno instance
```

---

*Kno SDK v1.9 — [github.com/kno-by-Fdevelopment-LTD/kno-sdk](https://github.com/kno-by-Fdevelopment-LTD/kno-sdk) — contact@fdevelopment.eu*