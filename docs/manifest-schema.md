# manifest.json — Schema Reference

The `manifest.json` file is the entry point of every Kno driver. It describes the driver to Kno and defines the configuration form rendered automatically in the **Admin → Sources** interface.

---

## Full example

```json
{
  "id":              "driver_my_connector",
  "name":            "My Connector",
  "type":            "api",
  "version":         "1.2.0",
  "author":          "Fdevelopment LTD",
  "description":     "Fetches articles from our internal knowledge base API.",
  "entry":           "driver.pyc",
  "kno_sdk_version": "1.9",
  "params": [
    {
      "key":         "api_url",
      "label":       "API URL",
      "type":        "text",
      "placeholder": "https://api.example.com/articles",
      "hint":        "Base endpoint returning a JSON array of items."
    },
    {
      "key":      "api_key",
      "label":    "API Key",
      "type":     "password",
      "hint":     "Sent as Authorization: Bearer <key>"
    },
    {
      "key":     "max_items",
      "label":   "Max items",
      "type":    "text",
      "default": "100"
    },
    {
      "key":     "query",
      "label":   "SQL Query",
      "type":    "textarea",
      "default": "SELECT id, title, body FROM articles WHERE active = 1"
    },
    {
      "key":  "environment",
      "label": "Environment",
      "type": "select",
      "default": "production",
      "options": [
        { "value": "production",  "label": "Production" },
        { "value": "staging",     "label": "Staging" },
        { "value": "development", "label": "Development" }
      ]
    }
  ]
}
```

---

## Top-level fields

| Field | Required | Type | Description |
|---|---|---|---|
| `id` | **Yes** | `string` | Unique driver identifier. Must match the folder name exactly. Use lowercase with underscores: `driver_my_connector`. |
| `name` | **Yes** | `string` | Human-readable name displayed in the Kno admin interface. |
| `type` | **Yes** | `string` | Driver category. One of: `api`, `script`, `sql`, `blob`. Controls which license tier is required. |
| `version` | No | `string` | Semantic version of the driver (e.g. `1.0.0`). Recommended — helps with update management. |
| `author` | No | `string` | Name of the driver author or company. |
| `description` | No | `string` | Short description shown in the connector list. Keep it under 120 characters. |
| `entry` | **Yes** | `string` | Filename of the Python entry point. Must be a file that exists in the driver folder. Supported extensions: `.py`, `.pyc`, `.so` (Linux/macOS), `.pyd` (Windows). |
| `kno_sdk_version` | No | `string` | SDK version this driver targets (e.g. `"1.9"`). Recommended — allows Kno to warn about compatibility mismatches. |
| `params` | No | `array` | Parameter definitions. Each entry generates one field in the admin form. |

---

## `type` values

| Value | Use case | Minimum license tier |
|---|---|---|
| `api` | REST API, JSON feeds, webhooks, HTTP sources | Pro |
| `script` | Local file parsing, custom logic, scraping, transformations | Pro |
| `sql` | MySQL, PostgreSQL, Oracle, SQL Server, SQLite | Business |
| `blob` | S3-compatible storage, Azure Blob, network file systems | Business |

---

## `params` — parameter definition

Each object in the `params` array defines one field in the auto-generated admin form.

| Field | Required | Type | Description |
|---|---|---|---|
| `key` | **Yes** | `string` | Parameter key. Used as the dict key in `run(params)`. Must be unique within the driver. |
| `label` | **Yes** | `string` | Human-readable label shown above the input field. |
| `type` | **Yes** | `string` | Input type. See table below. |
| `default` | No | `string` | Pre-filled default value. |
| `placeholder` | No | `string` | Placeholder text shown in the empty input field. |
| `hint` | No | `string` | Helper text shown below the input field. |
| `options` | Conditional | `array` | Required when `type` is `select`. Array of `{ "value": string, "label": string }` objects. |

---

## `params[].type` values

| Type | UI element | Notes |
|---|---|---|
| `text` | Single-line text input | Default for most parameters. |
| `password` | Masked text input | Value is **never displayed** once saved. Stored encrypted in `config.json`. |
| `number` | Numeric input | Validated as a number. Value is passed as a string — cast in `run()` with `int()` or `float()`. |
| `textarea` | Multi-line text area | Ideal for SQL queries, JSON templates, or multiline configuration. |
| `select` | Dropdown list | Requires the `options` field. |

---

## Entry file — supported formats

| Extension | Description | Protection level |
|---|---|---|
| `.py` | Plain Python source | None — source visible |
| `.pyc` | Python bytecode | Partial — decompilable with effort |
| `.so` | Cython native binary (Linux/macOS) | High — not decompilable |
| `.pyd` | Cython native binary (Windows) | High — not decompilable |

See [testing.md](testing.md) for compilation instructions.

---

## Validation rules

Kno silently ignores a driver if any of the following conditions are met:

- `manifest.json` does not exist or is not valid JSON
- `id`, `name`, `type`, or `entry` field is missing
- The file referenced by `entry` does not exist in the driver folder
- `type` is not one of `api`, `script`, `sql`, `blob`

Use `tools/validate_manifest.py` to check your manifest before deploying:

```bash
python tools/validate_manifest.py plugins/driver_my_connector/manifest.json
```

Expected output:
```
✓ id              : driver_my_connector
✓ name            : My Connector
✓ type            : api  (valid)
✓ entry           : driver.pyc  (found)
✓ kno_sdk_version : 1.9
✓ params          : 3 parameter(s) defined
  — api_url       text      (no default)
  — api_key       password  (no default)
  — max_items     text      default="100"
✓ manifest.json is valid
```

---

## JSON Schema (for IDE autocompletion)

A formal `manifest.schema.json` is available in the `docs/` folder of this repository. Add it to your VS Code workspace settings for inline validation and autocompletion:

```json
{
  "json.schemas": [
    {
      "fileMatch": ["manifest.json"],
      "url": "https://raw.githubusercontent.com/kno-by-Fdevelopment-LTD/kno-sdk/main/docs/manifest.schema.json"
    }
  ]
}
```

---

## Common mistakes

**`id` does not match the folder name**
```
plugins/
└── driver_my_connector/     ← folder name
    └── manifest.json
          "id": "my_connector"   ← ✗ must be "driver_my_connector"
```

**`entry` points to a non-existent file**
```json
"entry": "import_script.pyc"
```
But only `driver.py` exists in the folder → driver will not load.

**`select` without `options`**
```json
{ "key": "env", "type": "select" }   ← ✗ options array is required
```

**`password` field with a `default` value**
Avoid setting a `default` on `password` fields — default values are visible in the form before the user saves.

---

*Kno SDK v1.9 — [github.com/kno-by-Fdevelopment-LTD/kno-sdk](https://github.com/kno-by-Fdevelopment-LTD/kno-sdk) — contact@fdevelopment.eu*