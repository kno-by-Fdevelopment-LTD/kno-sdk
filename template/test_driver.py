"""
test_driver.py — local test script for driver_my_connector

Run this file directly to validate your driver without installing it into Kno:

    python test_driver.py

Edit the PARAMS dict below to match your actual test values.
"""

import importlib.util
import sys
import os
import json
import time

# ── Configuration — edit these before running ─────────────────────────────────

DRIVER_DIR = os.path.dirname(os.path.abspath(__file__))

PARAMS = {
    # Fill in values that match the params defined in manifest.json
    "source_path":  "",        # required — set a real value
    "secret_token": "",        # optional
    "max_items":    "5",       # keep small for testing
    "custom_query": "",
    "mode":         "full",
}

# ── Test runner ───────────────────────────────────────────────────────────────

def load_manifest() -> dict:
    path = os.path.join(DRIVER_DIR, "manifest.json")
    if not os.path.exists(path):
        print("✗ manifest.json not found")
        sys.exit(1)
    with open(path, encoding="utf-8") as f:
        manifest = json.load(f)
    print(f"✓ manifest.json loaded")
    print(f"  id      : {manifest.get('id')}")
    print(f"  name    : {manifest.get('name')}")
    print(f"  type    : {manifest.get('type')}")
    print(f"  entry   : {manifest.get('entry')}")
    print(f"  params  : {len(manifest.get('params', []))} defined")
    return manifest


def load_driver(manifest: dict):
    entry = manifest.get("entry", "driver.py")
    entry_path = os.path.join(DRIVER_DIR, entry)

    if not os.path.exists(entry_path):
        print(f"✗ Entry file not found: {entry_path}")
        sys.exit(1)

    spec   = importlib.util.spec_from_file_location("driver", entry_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    print(f"✓ {entry} loaded successfully")
    return module


def check_params(manifest: dict) -> dict:
    """Warn about params defined in manifest but missing from PARAMS."""
    issues = []
    for p in manifest.get("params", []):
        key     = p.get("key")
        default = p.get("default")
        if key not in PARAMS or PARAMS[key] == "":
            if default is not None:
                PARAMS.setdefault(key, default)
                print(f"  ↳ '{key}' not set — using default: {repr(default)}")
            elif p.get("type") != "password":
                issues.append(key)
    if issues:
        print(f"⚠  The following params have no value and no default: {issues}")
        print("   Edit the PARAMS dict in this file before running.")
    return PARAMS


progress_events = []

def progress_callback(event: dict):
    progress_events.append(event)
    if event.get("type") == "scan":
        print(f"  → scan: {event.get('total')} item(s) to process")
    elif event.get("type") == "loading":
        idx   = event.get("index", "?")
        total = event.get("total", "?")
        label = event.get("file", "")
        print(f"  → [{idx}/{total}] {label}")


def validate_chunks(chunks: list) -> bool:
    if not isinstance(chunks, list):
        print(f"✗ run() must return a list, got {type(chunks).__name__}")
        return False

    if len(chunks) == 0:
        print("⚠  run() returned 0 chunks — check your _fetch() implementation")
        return True

    errors  = 0
    skipped = 0

    for i, chunk in enumerate(chunks):
        if not isinstance(chunk, dict):
            print(f"  ✗ chunk[{i}] is not a dict: {chunk}")
            errors += 1
            continue

        for field in ("title", "content", "source"):
            if field not in chunk:
                print(f"  ✗ chunk[{i}] missing required field: '{field}'")
                errors += 1

        if chunk.get("content") == "" or chunk.get("content") is None:
            print(f"  ⚠  chunk[{i}] has empty content — will be skipped by Kno")
            skipped += 1

    if errors == 0:
        print(f"✓ All {len(chunks)} chunk(s) have required fields")
    if skipped > 0:
        print(f"⚠  {skipped} chunk(s) have empty content and will be ignored")

    return errors == 0


def print_sample(chunks: list, n: int = 3):
    print(f"\nSample chunks (first {min(n, len(chunks))}):")
    for i, chunk in enumerate(chunks[:n]):
        title       = chunk.get("title", "")[:60]
        content_len = len(chunk.get("content", ""))
        source      = chunk.get("source", "")
        metadata    = chunk.get("metadata", {})
        print(f"  [{i}] title={repr(title)}")
        print(f"       source={repr(source)}  content_len={content_len}")
        if metadata:
            print(f"       metadata={metadata}")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    sep = "─" * 60
    print(sep)
    print(" Kno Driver Test")
    print(sep)

    # 1 — load manifest
    print("\n[1/4] Loading manifest.json ...")
    manifest = load_manifest()

    # 2 — load driver module
    print("\n[2/4] Loading driver module ...")
    module = load_driver(manifest)

    # 3 — check params
    print("\n[3/4] Checking params ...")
    params = check_params(manifest)
    print(f"  Using params: { {k: ('***' if 'token' in k or 'password' in k or 'secret' in k else v) for k, v in params.items()} }")

    # 4 — run driver
    print("\n[4/4] Running driver ...")
    start = time.time()
    try:
        chunks = module.run(params=params, progress_callback=progress_callback)
    except NotImplementedError as e:
        print(f"\n✗ NotImplementedError: {e}")
        print("  → Implement _fetch() and _to_chunk() in driver.py before testing.")
        sys.exit(1)
    except Exception as e:
        print(f"\n✗ run() raised an exception: {type(e).__name__}: {e}")
        sys.exit(1)
    elapsed = round(time.time() - start, 2)

    # 5 — validate output
    print(f"\n{sep}")
    print(f" Results — {len(chunks)} chunk(s) returned in {elapsed}s")
    print(sep)
    ok = validate_chunks(chunks)
    if chunks:
        print_sample(chunks)

    print(f"\n{sep}")
    if ok:
        print(" ✓ Driver is valid and ready to use in Kno.")
    else:
        print(" ✗ Fix the errors above before deploying.")
    print(sep)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()