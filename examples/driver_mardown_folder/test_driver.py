"""
test_driver.py — local test script for driver_markdown_folder

Creates a temporary folder with sample .md files, runs the driver,
and validates the output.

Run with:
    python test_driver.py

Or point it at a real folder:
    python test_driver.py --folder /path/to/your/docs
"""

import os
import sys
import json
import tempfile
import argparse
import importlib.util

# ── Load the driver from the same folder as this test script ─────────────────

DRIVER_DIR = os.path.dirname(os.path.abspath(__file__))

spec   = importlib.util.spec_from_file_location("driver", os.path.join(DRIVER_DIR, "driver.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


# ── Sample markdown files for the self-contained test ────────────────────────

SAMPLE_FILES = {
    "getting-started.md": """\
---
title: Getting Started with Kno
author: Fdevelopment LTD
date: 2025-01-15
---

# Getting Started with Kno

Kno is a 100% local AI document assistant. This guide walks you through
the initial setup and first steps.

## Installation

Download the Kno binary for your platform from kno.fdevelopment.eu.
Copy it to a folder of your choice and run it — no installation required.

## First launch

On first launch, the setup wizard will guide you through:
- Choosing or downloading an AI model
- Configuring your first document collection
""",

    "drivers/api-driver.md": """\
# API Driver Guide

The REST API driver allows Kno to index data from any HTTP endpoint
returning JSON.

## Configuration

Set the API URL and optional authentication token in the Sources panel.
The driver supports Bearer token authentication out of the box.

## Supported formats

- JSON arrays: `[{...}, {...}]`
- Wrapped responses: `{"items": [{...}]}`
""",

    "drivers/empty-file.md": """\
---
title: Empty
---
""",  # Too short — should be skipped

    "release-notes.md": """\
## Release Notes

### v1.9.5
- Fixed wizard launch on fresh install
- Improved download progress bar
- Added active_profile to config.json

### v1.9.4
- Pluggable driver system (SDK v1.9)
- SQL and BLOB connectors (Business tier)
- REST API connector (Pro tier)
""",

    "subfolder/architecture.md": """\
# Architecture Overview

Kno uses a local RAG (Retrieval Augmented Generation) architecture:

1. Documents are split into chunks and embedded using fastembed (ONNX)
2. Embeddings are stored in a FAISS index on disk
3. At query time, the top-k most relevant chunks are retrieved
4. The LLM (llama.cpp) generates a response grounded in those chunks

All processing happens locally — no cloud API calls are made.
""",
}


# ── Progress collector ────────────────────────────────────────────────────────

events = []

def progress(event: dict):
    events.append(event)
    t = event.get("type")
    if t == "scan":
        print(f"  → scan: {event['total']} file(s) to process")
    elif t == "loading":
        print(f"  → [{event['index']}/{event['total']}] {event['file']}")


# ── Test helpers ──────────────────────────────────────────────────────────────

def create_sample_folder(base_dir: str):
    """Write sample .md files into base_dir."""
    for rel_path, content in SAMPLE_FILES.items():
        full_path = os.path.join(base_dir, rel_path)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as f:
            f.write(content)


def run_test(folder_path: str, params_override: dict = None) -> list[dict]:
    params = {
        "folder_path":       folder_path,
        "recursive":         "yes",
        "strip_frontmatter": "yes",
        "min_length":        "50",
    }
    if params_override:
        params.update(params_override)

    print(f"\n  Params: {params}\n")
    return module.run(params=params, progress_callback=progress)


def assert_chunk(chunk: dict, label: str):
    for field in ("title", "content", "source"):
        assert field in chunk and chunk[field], \
            f"[{label}] chunk missing or empty field: '{field}'"
    assert chunk["source"] == "driver_markdown_folder", \
        f"[{label}] wrong source: {chunk['source']!r}"


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Test driver_markdown_folder")
    parser.add_argument("--folder", default=None,
                        help="Use a real folder instead of the built-in samples")
    args = parser.parse_args()

    sep = "─" * 60
    print(f"\n{sep}")
    print(" driver_markdown_folder — test suite")
    print(sep)

    # ── Test 1 : built-in sample folder ──────────────────────────────────────
    if args.folder is None:
        print("\n[TEST 1] Built-in sample folder (recursive, strip frontmatter)")
        with tempfile.TemporaryDirectory() as tmp:
            create_sample_folder(tmp)

            chunks = run_test(tmp)

            # empty-file.md must be skipped (too short)
            titles = [c["title"] for c in chunks]
            assert not any("Empty" in t for t in titles), \
                "empty-file.md should have been skipped (min_length)"

            # subfolder file must be present (recursive=yes)
            assert any("Architecture" in t for t in titles), \
                "subfolder/architecture.md should be included when recursive=yes"

            for i, chunk in enumerate(chunks):
                assert_chunk(chunk, f"chunk[{i}]")

            print(f"\n  ✓ {len(chunks)} chunks returned (empty-file.md skipped correctly)")

        # ── Test 2 : non-recursive ────────────────────────────────────────────
        print("\n[TEST 2] Non-recursive (top-level only)")
        events.clear()
        with tempfile.TemporaryDirectory() as tmp:
            create_sample_folder(tmp)
            chunks = run_test(tmp, {"recursive": "no"})
            titles = [c["title"] for c in chunks]

            assert not any("Architecture" in t for t in titles), \
                "subfolder/architecture.md should NOT be included when recursive=no"
            assert not any("API Driver" in t for t in titles), \
                "drivers/api-driver.md should NOT be included when recursive=no"

            print(f"  ✓ {len(chunks)} chunks (subfolders correctly excluded)")

        # ── Test 3 : frontmatter not stripped ─────────────────────────────────
        print("\n[TEST 3] Frontmatter NOT stripped")
        events.clear()
        with tempfile.TemporaryDirectory() as tmp:
            create_sample_folder(tmp)
            chunks = run_test(tmp, {"strip_frontmatter": "no"})
            # getting-started.md should contain '---' in content
            gs = next((c for c in chunks if "Getting Started" in c["title"]), None)
            assert gs is not None, "Getting Started chunk not found"
            assert "---" in gs["content"], \
                "Frontmatter should be present in content when strip_frontmatter=no"
            print(f"  ✓ Frontmatter present in content as expected")

        # ── Test 4 : invalid folder ───────────────────────────────────────────
        print("\n[TEST 4] Invalid folder path")
        try:
            module.run(params={"folder_path": "/nonexistent/path/xyz"})
            assert False, "Should have raised FileNotFoundError"
        except FileNotFoundError as e:
            print(f"  ✓ FileNotFoundError raised correctly: {e}")

        # ── Test 5 : missing param ────────────────────────────────────────────
        print("\n[TEST 5] Missing folder_path param")
        try:
            module.run(params={})
            assert False, "Should have raised ValueError"
        except ValueError as e:
            print(f"  ✓ ValueError raised correctly: {e}")

    # ── Real folder mode ──────────────────────────────────────────────────────
    else:
        print(f"\n[REAL FOLDER] {args.folder}")
        chunks = run_test(args.folder)
        for i, chunk in enumerate(chunks):
            assert_chunk(chunk, f"chunk[{i}]")

    # ── Summary ───────────────────────────────────────────────────────────────
    print(f"\n{sep}")

    # Final sample output
    if args.folder:
        final_chunks = run_test(args.folder)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            create_sample_folder(tmp)
            final_chunks = run_test(tmp)

    print(f"\n  Sample output ({min(3, len(final_chunks))} of {len(final_chunks)} chunks):\n")
    for chunk in final_chunks[:3]:
        print(f"  title    : {chunk['title']}")
        print(f"  source   : {chunk['source']}")
        print(f"  content  : {chunk['content'][:120].strip()!r}...")
        print(f"  metadata : {json.dumps(chunk['metadata'], ensure_ascii=False)}")
        print()

    print(f"{sep}")
    print(" ✓ All tests passed.")
    print(f"{sep}\n")


if __name__ == "__main__":
    main()