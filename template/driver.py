# ──────────────────────────────────────────────────────────────────────────────
#  Kno SDK — Driver Template
#  Version : 1.9
#  Repo    : https://github.com/kno-by-Fdevelopment-LTD/kno-sdk
#
#  QUICKSTART
#  ──────────
#  1. Edit manifest.json  — set your id, name, type and params
#  2. Implement _fetch()  — replace with your actual data fetching logic
#  3. Implement _to_chunk() — map each raw item to a Kno chunk dict
#  4. Run: python test_driver.py
#  5. When ready: python ../../tools/build_driver.py . --output ../../dist
#
#  INTERFACE CONTRACT (do not change the run() signature)
#  ──────────────────
#  Input  : params dict          — keys match manifest.json params[].key
#           progress_callback    — optional callable for real-time progress
#  Output : list[dict]           — each dict must have title, content, source
#
#  IMPORTANT
#  ─────────
#  • All params values are strings — cast explicitly (int(), float(), etc.)
#  • A chunk with empty content is silently ignored by Kno
#  • progress_callback is optional — always guard with: if progress_callback:
# ──────────────────────────────────────────────────────────────────────────────


# ── 1. Imports ────────────────────────────────────────────────────────────────
# Add only what your driver actually needs.
# If you use third-party libraries, document them in a requirements.txt
# or in a comment at the bottom of this file.

# import os
# import json
# import ...


# ── 2. Driver identifier ──────────────────────────────────────────────────────
# Must match the "id" field in manifest.json and the folder name.
DRIVER_ID = "driver_my_connector"


# ── 3. Main entry point ───────────────────────────────────────────────────────

def run(params: dict, progress_callback=None) -> list[dict]:
    """
    Entry point called by Kno when the user triggers indexing.

    Args:
        params (dict):
            Values entered by the admin in the Sources form.
            Keys correspond to params[].key in manifest.json.
            All values are strings — cast as needed.

        progress_callback (callable | None):
            Optional function to report progress to the Kno UI.
            Call with {"type": "scan",    "total": N}        once, at the start.
            Call with {"type": "loading", "file": str,
                                          "index": int,
                                          "total": int}      for each item.

    Returns:
        list[dict]: Indexable chunks. Each dict must contain:
            "title"    (str) — required
            "content"  (str) — required, must be non-empty
            "source"   (str) — required, use DRIVER_ID
            "metadata" (dict) — optional, any extra fields you want to keep
    """

    # ── a. Read and validate parameters ──────────────────────────────────────
    source_path  = params.get("source_path", "").strip()
    secret_token = params.get("secret_token", "").strip()
    max_items    = int(params.get("max_items", "100") or "100")
    custom_query = params.get("custom_query", "").strip()
    mode         = params.get("mode", "full")

    if not source_path:
        raise ValueError("'source_path' parameter is required.")

    # ── b. Fetch raw data ─────────────────────────────────────────────────────
    raw_items = _fetch(source_path, secret_token, max_items, custom_query, mode)

    # ── c. Announce total to the progress bar ─────────────────────────────────
    if progress_callback:
        progress_callback({"type": "scan", "total": len(raw_items)})

    # ── d. Convert to Kno chunks ──────────────────────────────────────────────
    chunks = []

    for index, item in enumerate(raw_items):

        # Report progress for each item
        if progress_callback:
            progress_callback({
                "type":  "loading",
                "file":  _item_label(item, index),
                "index": index + 1,
                "total": len(raw_items),
            })

        chunk = _to_chunk(item, index)

        # Only append chunks that have actual content
        if chunk.get("content"):
            chunks.append(chunk)

    return chunks


# ── 4. Data fetching — implement this ─────────────────────────────────────────

def _fetch(source_path: str, token: str, max_items: int,
           query: str, mode: str) -> list:
    """
    Fetch raw data from your source.

    Replace this function entirely with your own logic:
      - read files from a directory
      - call an internal service
      - query a proprietary system
      - parse a custom format
      - etc.

    Args:
        source_path : path, URL, or identifier of the data source
        token       : authentication secret (may be empty)
        max_items   : maximum number of items to return (0 = unlimited)
        query       : optional filter or query string
        mode        : "full" or "incremental"

    Returns:
        list: raw items in whatever format your source provides.
              They will be passed one by one to _to_chunk().
    """
    # ── TODO: replace with your actual implementation ──────────────────────
    raise NotImplementedError(
        "_fetch() is not implemented. "
        "Replace this function with your data fetching logic."
    )
    # ──────────────────────────────────────────────────────────────────────────


# ── 5. Chunk mapping — implement this ─────────────────────────────────────────

def _to_chunk(item, index: int) -> dict:
    """
    Convert one raw item into a Kno-compatible chunk.

    Args:
        item  : one element returned by _fetch() — any type
        index : zero-based position in the list (use for fallback labels)

    Returns:
        dict with keys:
            title    (str)  — required
            content  (str)  — required, must be non-empty plain text
            source   (str)  — required, set to DRIVER_ID
            metadata (dict) — optional
    """
    # ── TODO: adapt field names to your actual data structure ──────────────

    # Example assuming item is a dict — adjust to your actual structure:
    title   = str(item.get("title")   or item.get("name")  or f"Item {index + 1}")
    content = str(item.get("content") or item.get("body")  or item.get("text") or "")

    return {
        "title":   title,
        "content": content,
        "source":  DRIVER_ID,
        "metadata": {
            # Add any fields useful for traceability or filtering
            # "id":  item.get("id"),
            # "url": item.get("url"),
            # "date": item.get("created_at"),
        },
    }


# ── 6. Helper — label for progress display ────────────────────────────────────

def _item_label(item, index: int) -> str:
    """Returns a human-readable label for the progress bar."""
    if isinstance(item, dict):
        return str(item.get("title") or item.get("name") or item.get("id") or f"Item {index + 1}")
    return f"Item {index + 1}"


# ──────────────────────────────────────────────────────────────────────────────
#  Third-party dependencies (if any)
#  List here so the client knows what to install:
#
#  pip install <package>   # reason
# ──────────────────────────────────────────────────────────────────────────────