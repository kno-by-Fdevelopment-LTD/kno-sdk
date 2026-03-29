# Kno SDK — Driver Development Guide

**v1.9 · Fdevelopment LTD**  
📦 [github.com/kno-by-Fdevelopment-LTD/kno-sdk](https://github.com/kno-by-Fdevelopment-LTD/kno-sdk)  
📧 contact@fdevelopment.eu  

> 🔒 **Kno is 100% local** — no data ever leaves your infrastructure. Drivers operate within the same isolated environment.

---

## Table of contents

1. [Introduction](#1-introduction)
2. [Driver structure](#2-driver-structure)
3. [Python interface contract](#3-python-interface-contract)
4. [Example](#4-example)
5. [Protection and distribution](#5-protection-and-distribution)
6. [Installation and testing](#6-installation-and-testing)
7. [Quick reference](#7-quick-reference)

---

## 1. Introduction

Since version 1.9.0, Kno includes a pluggable data source system. This mechanism allows you to feed the FAISS index of a Kno collection from custom sources: internal APIs, SQL databases, BLOB storage, or bespoke Python scripts.

Drivers are developed and distributed separately from the main Kno binary. They are installed by copying a folder into the `plugins/` directory and are automatically detected at startup.

### 1.1 How it works

The driver lifecycle is as follows:

1. **Detection** — at startup, Kno scans `plugins/` and reads each `manifest.json`
2. **Auto UI** — the configuration form is automatically generated from the manifest `params`
3. **Configuration** — the administrator fills in the values (URL, credentials, query…) in the interface
4. **Indexing** — Kno calls `run(params)` — the driver returns a list of chunks
5. **FAISS** — chunks are transformed into embeddings and indexed into the target collection

### 1.2 License tier rights

| Driver type | Student | Solo | Pro | Business |
|---|:---:|:---:|:---:|:---:|
| API REST | — | — | ✓ | ✓ |
| Python Script | — | — | ✓ | ✓ |
| SQL (MySQL, PG, Oracle…) | — | — | — | ✓ |
| BLOB (S3, Azure, File system…) | — | — | — | ✓ |

---

## 2. Driver structure

A driver is a self-contained folder placed inside `plugins/`. It contains two mandatory files:

```
plugins/
└── driver_my_connector/
    ├── manifest.json      ← metadata & UI parameter definitions
    └── driver.py          ← import logic (or .pyc / .so compiled)
```

> ✅ The folder name is free but must be unique. Using a `driver_` prefix is a recommended convention.

### 2.1 manifest.json

The manifest describes the driver and defines the parameters displayed in the administration interface.

```json
{
  "id":              "driver_my_connector",
  "name":            "My Connector",
  "type":            "script",
  "version":         "1.0.0",
  "author":          "Your Name",
  "description":     "Short description of what this driver fetches.",
  "entry":           "driver.py",
  "kno_sdk_version": "1.9",
  "params": [
    {
      "key":         "source_path",
      "label":       "Source path",
      "type":        "text",
      "placeholder": "/data/documents",
      "hint":        "Where the driver should fetch data from."
    },
    {
      "key":   "secret_token",
      "label": "Secret token",
      "type":  "password",
      "hint":  "Stored encrypted — never displayed after saving."
    },
    {
      "key":     "max_items",
      "label":   "Max items",
      "type":    "number",
      "default": "100"
    },
    {
      "key":  "mode",
      "label": "Fetch mode",
      "type": "select",
      "default": "full",
      "options": [
        { "value": "full",        "label": "Full — fetch all items" },
        { "value": "incremental", "label": "Incremental — only new items" }
      ]
    }
  ]
}
```

#### Manifest fields

| Field | Required | Description |
|---|:---:|---|
| `id` | **Yes** | Unique identifier — must match the folder name exactly |
| `name` | **Yes** | Name displayed in the administration interface |
| `type` | **Yes** | `api` \| `sql` \| `blob` \| `script` |
| `version` | No | Semantic version (e.g. `1.0.0`) |
| `author` | No | Driver author or company name |
| `description` | No | Short description shown in the driver list (max 120 chars) |
| `entry` | **Yes** | Entry file name (`.py`, `.pyc`, `.so`, `.pyd`) |
| `kno_sdk_version` | No | Target SDK version (e.g. `"1.9"`) — recommended for compatibility |
| `params` | No | Parameter definitions array — generates the UI form automatically |

#### Parameter types (`params[].type`)

| Type | UI element | Notes |
|---|---|---|
| `text` | Single-line input | Default for most parameters |
| `password` | Masked input | Stored encrypted in `config.json` — never displayed after saving |
| `number` | Numeric input | Value passed as string — cast with `int()` or `float()` in `run()` |
| `textarea` | Multi-line area | Ideal for queries or multiline configuration |
| `select` | Dropdown | Requires an `options: [{"value": ..., "label": ...}]` field |

---

## 3. Python interface contract

The entry file must expose a **single `run()` function**. This is the only point of contact between Kno and the driver.

### 3.1 Signature

```python
def run(params: dict, progress_callback=None) -> list[dict]:
    ...
```

| Parameter | Type | Description |
|---|---|---|
| `params` | `dict` | Values entered by the admin — keys match `manifest.params[].key` |
| `progress_callback` | `callable \| None` | Optional function to report real-time progress events to the Kno UI |
| **return** | `list[dict]` | List of Kno-formatted chunks (see section 3.2) |

> ⚠️ All `params` values are **strings**, exactly as entered in the admin form. Always cast explicitly:
> ```python
> max_items = int(params.get("max_items", "100"))
> ```

### 3.2 Chunk format

Each element returned by `run()` must follow this structure:

```python
{
    "title":    str,   # Document or entry title      [required]
    "content":  str,   # Plain indexable text          [required]
    "source":   str,   # Driver identifier             [required]
    "metadata": dict,  # Arbitrary data (id, url…)    [optional]
}
```

> ⚠️ The fields `title`, `content` and `source` are **mandatory**. A chunk with empty `content` will be silently ignored by the indexing engine.

### 3.3 Progress callback

The `progress_callback` sends real-time events to the Kno progress bar. Its use is optional but strongly recommended for large imports.

```python
# Announce the total number of items — call this once, at the start
progress_callback({"type": "scan", "total": 250})

# Report each item as it is processed
progress_callback({
    "type":  "loading",
    "file":  "Article #42",   # label shown in the progress bar
    "index": 42,              # current position (1-based)
    "total": 250,
})
```

| Event type | When to call |
|---|---|
| `scan` | Once, after fetching the item list — announces the total count |
| `loading` | Once per item, just before processing it |

---

## 4. Example

The template below shows the **minimal structure** every driver must implement. Fill in `_fetch()` and `_to_chunk()` with your own logic.

For production-ready connectors to common systems (REST APIs, SQL databases, BLOB storage), see the **[Kno Driver Store](https://kno.fdevelopment.eu/store)**.

```python
# driver.py — Kno SDK v1.9 template
# Replace _fetch() and _to_chunk() with your own logic.

DRIVER_ID = "driver_my_connector"   # must match manifest.json "id"


def run(params: dict, progress_callback=None) -> list[dict]:
    """Entry point called by Kno when the user triggers indexing."""

    # 1. Read and validate parameters
    source = params.get("source_path", "").strip()
    if not source:
        raise ValueError("'source_path' parameter is required.")

    # 2. Fetch raw data from your source
    items = _fetch(params)

    # 3. Announce total to the progress bar
    if progress_callback:
        progress_callback({"type": "scan", "total": len(items)})

    # 4. Convert to Kno chunks
    chunks = []
    for i, item in enumerate(items):
        if progress_callback:
            progress_callback({
                "type":  "loading",
                "file":  _label(item, i),
                "index": i + 1,
                "total": len(items),
            })
        chunk = _to_chunk(item, i)
        if chunk.get("content"):          # skip empty content
            chunks.append(chunk)

    return chunks


def _fetch(params: dict) -> list:
    """
    Fetch raw data from your source.
    Replace this with your actual implementation:
      - read files from a directory
      - call an internal service
      - query a proprietary system
      - parse a custom format
    """
    raise NotImplementedError("Implement _fetch() with your data fetching logic.")


def _to_chunk(item, index: int) -> dict:
    """Convert one raw item into a Kno-compatible chunk."""
    return {
        "title":    str(item.get("title",   f"Item {index + 1}")),
        "content":  str(item.get("content", "")),
        "source":   DRIVER_ID,
        "metadata": {
            # "id":  item.get("id"),
            # "url": item.get("url"),
        },
    }


def _label(item, index: int) -> str:
    """Returns a human-readable label for the progress bar."""
    if isinstance(item, dict):
        return str(item.get("title") or item.get("name") or item.get("id") or f"Item {index + 1}")
    return f"Item {index + 1}"
```

> 💡 **Need a connector for REST APIs, MySQL, PostgreSQL, SQL Server, Oracle, or Azure Blob?**  
> Production-ready certified drivers are available on the **[Kno Driver Store](https://kno.fdevelopment.eu/store)**.  
> Custom driver development is also available on quote — contact@fdevelopment.eu

---

## 5. Protection and distribution

Drivers are distributed separately from the Kno binary. Source code can be protected before delivery according to the desired level of confidentiality.

### 5.1 .pyc compilation (standard)

Python bytecode compilation is the simplest method. Sufficient for the vast majority of use cases.

```bash
# Compile the script
python3 -m py_compile driver.py

# The .pyc is generated in __pycache__/ — copy and rename it
cp __pycache__/driver.cpython-312.pyc driver_my_connector/driver.pyc

# Remove the source file from the delivery folder
rm driver_my_connector/driver.py
```

Update `entry` in `manifest.json`:
```json
"entry": "driver.pyc"
```

> ℹ️ `importlib.util.spec_from_file_location`, used by Kno to load drivers, natively supports `.pyc` files.

> ⚠️ `.pyc` files are bytecode, not native binaries. They can be decompiled with tools like `uncompyle6`. For sensitive logic, use Cython instead.

### 5.2 Cython compilation (maximum protection)

Cython compiles the script to native code (`.so` on Linux/macOS, `.pyd` on Windows). The result is an opaque binary — neither decompilable nor readable.

```bash
# Install Cython
pip install cython

# Compile to .so (Linux / macOS)
cython --embed driver.py -o driver.c
gcc -shared -fPIC -o driver.so driver.c \
    $(python3-config --includes --ldflags)

# On Windows (via MSVC or MinGW) → generates driver.pyd
```

Update `entry` in `manifest.json`:
```json
"entry": "driver.so"
```

> ⚠️ Cython binaries are **platform-specific** (OS + CPU architecture). You must compile separately for each target:

| Target | Extension | Compile on |
|---|---|---|
| Linux x64 | `.so` | Linux x64 machine or Docker |
| macOS Intel | `.so` | macOS Intel (x86_64) |
| macOS Apple Silicon | `.so` | macOS ARM (M1/M2/M3) |
| Windows x64 | `.pyd` | Windows x64 with MSVC or MinGW |

### 5.3 Recommended delivery contents

| File | Visible to client | Content |
|---|:---:|---|
| `manifest.json` | ✅ Yes (intended) | Metadata and UI form definition |
| `driver.pyc` / `driver.so` | ❌ No (bytecode) | Compiled driver logic — source not visible |
| `README.txt` (optional) | ✅ Yes | Installation instructions and expected parameters |

---

## 6. Installation and testing

### 6.1 Client-side installation

1. Copy the driver folder into `plugins/`
2. Open the Kno admin interface
3. Navigate to **Admin → Sources** — the driver appears in the connector list immediately
4. Create a new source, fill in the parameters, choose a target collection
5. Click **Index** — real-time progress is displayed

> ✅ Kno rescans `plugins/` every time the Sources panel is opened — **no restart needed** for a new driver.

### 6.2 Testing your driver in isolation

Use the SDK test harness to validate your driver without installing it into Kno:

```bash
python tools/test_harness.py plugins/driver_my_connector \
  --param source_path=/data/documents \
  --param max_items=5
```

Or write your own test script using the same loader Kno uses internally:

```python
# test_driver.py
import importlib.util

spec   = importlib.util.spec_from_file_location(
    "driver", "plugins/driver_my_connector/driver.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

def progress(e): print(e)

chunks = module.run(
    params={"source_path": "/data/test", "max_items": "5"},
    progress_callback=progress
)
print(f"{len(chunks)} chunks returned")
for c in chunks[:2]:
    print(c["title"], "---", c["content"][:80])
```

### 6.3 Common errors

| Symptom | Cause / Solution |
|---|---|
| Driver not in the list | `manifest.json` missing or invalid JSON — run `python tools/validate_manifest.py` |
| 403 error on indexing | Insufficient license tier — check `data_sources_api` / `data_sources_sql` rights |
| 0 chunks returned | `content` is empty or `None` on all items — add a log inside `_fetch()` |
| `ModuleNotFoundError` | Missing Python dependency — bundle it with the driver or document as a prerequisite |
| Empty parameter in `run()` | Key missing from `manifest.json` params — verify that `key` matches exactly |
| Driver loads but crashes | Test in isolation first with `test_harness.py` to see the full traceback |

---

## 7. Quick reference

### Driver checklist

- [ ] `plugins/driver_xxx/` folder created — name matches `manifest.json` `"id"`
- [ ] `manifest.json` valid (`id`, `name`, `type`, `entry`, `params`)
- [ ] `run(params, progress_callback)` returns `list[dict]`
- [ ] Each dict contains `title`, `content`, `source`
- [ ] `progress_callback` called with `scan` then `loading` events
- [ ] Script compiled to `.pyc` or `.so` before delivery
- [ ] `manifest.json` `"entry"` updated to point to compiled file
- [ ] Tested with compiled file (not just source)
- [ ] Validated with `python tools/validate_manifest.py`

### SDK tools

| Tool | Usage |
|---|---|
| `tools/validate_manifest.py <driver_dir>` | Lint and validate `manifest.json` |
| `tools/test_harness.py <driver_dir> --param k=v` | Run and validate driver output locally |
| `tools/build_driver.py <driver_dir> --output dist/` | Compile + package into a deployable zip |

### Driver types

| `type` | Typical use case | Minimum tier |
|---|---|:---:|
| `api` | Internal REST API, JSON feeds, webhooks | Pro |
| `script` | File parsing, custom logic, proprietary systems | Pro |
| `sql` | MySQL, PostgreSQL, Oracle, SQL Server | Business |
| `blob` | S3-compatible, Azure Blob, network file systems | Business |

### Available certified drivers

Ready-to-deploy drivers for common systems are available on the **[Kno Driver Store](https://kno.fdevelopment.eu/store)**:

| Driver | Type | Tier |
|---|---|:---:|
| REST API Connector | `api` | Pro |
| MySQL / MariaDB | `sql` | Business |
| PostgreSQL | `sql` | Business |
| SQL Server | `sql` | Business |
| Oracle Database | `sql` | Business |
| JSON Folder | `script` | *(free)* |

> For custom driver development, contact **contact@fdevelopment.eu**

---

## Resources

- 📦 SDK repository: [github.com/kno-by-Fdevelopment-LTD/kno-sdk](https://github.com/kno-by-Fdevelopment-LTD/kno-sdk)
- 🛒 Driver store: [kno.fdevelopment.eu/store](https://kno.fdevelopment.eu/store)
- 📖 Manifest schema reference: [docs/manifest-schema.md](manifest-schema.md)
- 🧪 Testing guide: [docs/testing.md](testing.md)
- 📧 Contact: contact@fdevelopment.eu

---

*Kno SDK v1.9 — © 2025 Fdevelopment LTD — MIT License (SDK only)*  
*The Kno application is proprietary software — see [kno.fdevelopment.eu](https://kno.fdevelopment.eu) for licensing.*