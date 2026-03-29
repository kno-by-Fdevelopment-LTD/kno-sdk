# Kno SDK — Driver Development Kit

<p align="center">
  <img src="https://img.shields.io/badge/Kno-SDK_v1.9-E8621A?style=for-the-badge&logoColor=white" alt="Kno SDK v1.9" />
  <img src="https://img.shields.io/badge/License-MIT-2ECC71?style=for-the-badge" alt="MIT License" />
  <img src="https://img.shields.io/badge/Python-3.9%2B-4F9EFF?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.9+" />
  <img src="https://img.shields.io/badge/Platform-Windows_%7C_macOS_%7C_Linux-1A1E2A?style=for-the-badge" alt="Cross-platform" />
</p>

<p align="center">
  <b>Build custom data connectors for <a href="https://kno.fdevelopment.eu">Kno</a> — the 100% local AI document assistant.</b><br/>
  Connect any data source to Kno's FAISS index without a single line of data leaving your infrastructure.
</p>

---

## What is the Kno SDK?

Kno is a local-first RAG assistant — documents are indexed and queried entirely on your own machine or server. The **Kno SDK** lets you extend it with **pluggable drivers**: small Python modules that pull data from any source (REST APIs, SQL databases, BLOB storage, scripts) and feed it into Kno's knowledge base.

Drivers are:
- **Self-contained** — a single folder dropped into `plugins/`
- **Auto-discovered** — no restart, no config file to edit
- **UI-generated** — parameters are defined in `manifest.json` and rendered automatically in the admin interface
- **Protectable** — distribute compiled `.pyc` or Cython `.so` binaries to keep your logic private

```
plugins/
└── driver_my_connector/
    ├── manifest.json      ← metadata & UI parameter definitions
    └── import_script.py   ← your data fetching logic
```

---

## Quickstart — 5 minutes

### 1. Copy the template

```bash
git clone https://github.com/kno-by-Fdevelopment-LTD/kno-sdk.git
cp -r kno-sdk/template plugins/driver_my_connector
```

### 2. Edit `manifest.json`

```json
{
  "id":              "driver_my_connector",
  "name":            "My Connector",
  "type":            "api",
  "version":         "1.0.0",
  "author":          "Your Name",
  "description":     "Fetches data from my internal API.",
  "entry":           "driver.py",
  "kno_sdk_version": "1.9",
  "params": [
    { "key": "api_url", "label": "API URL",  "type": "text",     "placeholder": "https://api.example.com/items" },
    { "key": "api_key", "label": "API Key",  "type": "password", "hint": "Sent as Authorization: Bearer" }
  ]
}
```

### 3. Implement `driver.py`

```python
import requests

def run(params: dict, progress_callback=None) -> list[dict]:
    resp = requests.get(params["api_url"],
                        headers={"Authorization": f"Bearer {params.get('api_key', '')}"},
                        timeout=30)
    resp.raise_for_status()
    items = resp.json()

    if progress_callback:
        progress_callback({"type": "scan", "total": len(items)})

    chunks = []
    for i, item in enumerate(items):
        if progress_callback:
            progress_callback({"type": "loading", "file": item.get("title", f"Item {i+1}"),
                               "index": i + 1, "total": len(items)})
        chunks.append({
            "title":    item.get("title", f"Document {i+1}"),
            "content":  item.get("body", ""),
            "source":   "driver_my_connector",
            "metadata": {"id": item.get("id"), "url": item.get("url")},
        })
    return chunks
```

### 4. Test in isolation

```bash
python tools/test_harness.py plugins/driver_my_connector \
  --param api_url=https://api.example.com/items \
  --param api_key=my-secret-key
```

### 5. Drop into Kno

Copy your driver folder into the `plugins/` directory next to the Kno binary, then open **Admin → Sources** — your driver appears instantly.

---

## Repository structure

```
kno-sdk/
├── README.md
├── LICENSE
├── CHANGELOG.md
│
├── template/                   ← start here
│   ├── manifest.json
│   ├── driver.py
│   └── test_driver.py
│
├── examples/
│   ├── driver_api_rest/        ← REST API with pagination
│   ├── driver_sql/             ← MySQL / PostgreSQL
│   ├── driver_blob_s3/         ← S3-compatible object storage
│   └── driver_script/          ← local file parsing / custom logic
│
├── tools/
│   ├── test_harness.py         ← run & validate a driver locally
│   ├── validate_manifest.py    ← lint manifest.json
│   └── build_driver.py         ← compile .py → .pyc + package zip
│
└── docs/
    ├── driver-guide-EN.md
    ├── driver-guide-FR.md
    └── manifest-schema.json    ← JSON Schema for IDE autocompletion
```

---

## Interface contract

Every driver must expose a single `run()` function:

```python
def run(params: dict, progress_callback=None) -> list[dict]:
    ...
```

| Parameter | Type | Description |
|---|---|---|
| `params` | `dict` | Admin-entered values — keys match `manifest.params[].key` |
| `progress_callback` | `callable \| None` | Optional — send real-time events to the Kno progress bar |
| **return** | `list[dict]` | List of indexable chunks |

Each chunk must follow this structure:

```python
{
    "title":    str,   # required
    "content":  str,   # required — plain text to index
    "source":   str,   # required — driver identifier
    "metadata": dict,  # optional — any extra fields (id, url, date…)
}
```

---

## Driver types & license tiers

| Type | Typical use case | Minimum tier |
|---|---|---|
| `api` | REST API, JSON feeds, webhooks | Pro |
| `script` | File parsing, custom logic, scraping | Pro |
| `sql` | MySQL, PostgreSQL, Oracle, SQL Server | Business |
| `blob` | S3-compatible, Azure Blob, network FS | Business |

> Kno license tiers: **Student / Solo / Pro / Business**  
> See [kno.fdevelopment.eu](https://kno.fdevelopment.eu) for pricing.

---

## Protecting your driver

You can distribute compiled drivers to keep your source code private.

**`.pyc` — standard protection:**
```bash
python3 -m py_compile driver.py
cp __pycache__/driver.cpython-312.pyc driver_my_connector/driver.pyc
# Update manifest.json: "entry": "driver.pyc"
```

**Cython `.so` / `.pyd` — maximum protection:**
```bash
pip install cython
cython --embed driver.py
gcc -shared -fPIC -o driver.so driver.c $(python3-config --includes --ldflags)
# Update manifest.json: "entry": "driver.so"
```

> ⚠️ Cython binaries are platform-specific. Compile separately for Linux x64, Windows x64, and macOS ARM.

---

## Tools

### `test_harness.py` — test a driver locally
```bash
python tools/test_harness.py plugins/driver_my_connector \
  --param api_url=https://api.example.com \
  --param max_items=5
```

### `validate_manifest.py` — lint manifest.json
```bash
python tools/validate_manifest.py plugins/driver_my_connector/manifest.json
```

### `build_driver.py` — compile and package
```bash
python tools/build_driver.py plugins/driver_my_connector --output ./dist
# → dist/driver_my_connector_v1.0.0.zip
```

---

## Documentation

| Language | Link |
|---|---|
| 🇬🇧 English | [docs/driver-guide-EN.md](docs/driver-guide-EN.md) |
| 🇫🇷 Français | [docs/driver-guide-FR.md](docs/driver-guide-FR.md) |

Full PDF guides are included in each [Kno release](https://kno.fdevelopment.eu).

---

## Contributing

This SDK is open source under the MIT license. Contributions are welcome:

- **Bug reports** → [open an issue](https://github.com/kno-by-Fdevelopment-LTD/kno-sdk/issues)
- **New example drivers** → submit a pull request
- **Feature requests** → [start a discussion](https://github.com/kno-by-Fdevelopment-LTD/kno-sdk/discussions)

Please keep examples generic (no hardcoded credentials, no proprietary APIs).

---

## Custom driver development

Need a driver built for your specific system? Fdevelopment LTD offers custom driver development on quote.

📧 **contact@fdevelopment.eu**  
🌐 **[kno.fdevelopment.eu](https://kno.fdevelopment.eu)**

---

## License

The Kno SDK (this repository) is released under the **MIT License** — see [LICENSE](LICENSE).  
The Kno application itself is proprietary software — see [kno.fdevelopment.eu](https://kno.fdevelopment.eu) for licensing.

---

<p align="center">
  Made with ❤️ by <a href="https://kno.fdevelopment.eu">Fdevelopment LTD</a> · 100% local AI, always.
</p>