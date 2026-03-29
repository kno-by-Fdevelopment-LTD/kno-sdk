#!/usr/bin/env python3
"""
test_harness.py — Kno SDK driver test runner

Loads a driver from its folder, runs it with the params you provide,
and validates the output — without requiring a Kno installation.

Usage:
    python tools/test_harness.py <driver_folder> [--param key=value ...] [options]

Options:
    --param key=value     Pass a parameter (repeatable)
    --max-chunks N        Only display the first N sample chunks (default: 3)
    --no-color            Disable coloured output
    --json                Output results as JSON (useful for CI pipelines)

Examples:
    python tools/test_harness.py plugins/driver_my_connector \\
        --param source_path=/data/docs \\
        --param max_items=5

    python tools/test_harness.py plugins/driver_my_connector \\
        --param source_path=https://intranet.example.com \\
        --param secret_token=abc123 \\
        --json
"""

import sys
import os
import json
import time
import argparse
import importlib.util
import traceback

# ── Colours ───────────────────────────────────────────────────────────────────

USE_COLOR = True

def _c(code, text):
    return f"\033[{code}m{text}\033[0m" if USE_COLOR else text

def green(t):  return _c("32", t)
def yellow(t): return _c("33", t)
def red(t):    return _c("31", t)
def cyan(t):   return _c("36", t)
def bold(t):   return _c("1",  t)
def dim(t):    return _c("2",  t)


# ── Progress collector ────────────────────────────────────────────────────────

class ProgressCollector:
    def __init__(self, verbose: bool = True):
        self.events   = []
        self.verbose  = verbose
        self.total    = None

    def __call__(self, event: dict):
        self.events.append(event)
        if not self.verbose:
            return
        t = event.get("type")
        if t == "scan":
            self.total = event.get("total", "?")
            print(f"    {cyan('→')} scan: {self.total} item(s) announced")
        elif t == "loading":
            idx   = event.get("index", "?")
            total = event.get("total", self.total or "?")
            label = event.get("file", "")
            bar   = _progress_bar(idx, total)
            print(f"    {cyan('→')} {bar} [{idx}/{total}] {dim(label)}")
        else:
            print(f"    {cyan('→')} {event}")

    @property
    def scan_announced(self) -> bool:
        return any(e.get("type") == "scan" for e in self.events)

    @property
    def loading_count(self) -> int:
        return sum(1 for e in self.events if e.get("type") == "loading")


def _progress_bar(current, total, width: int = 20) -> str:
    try:
        pct   = int(current) / int(total)
        filled = int(pct * width)
        bar   = "█" * filled + "░" * (width - filled)
        return f"[{bar}] {int(pct * 100):>3}%"
    except (TypeError, ZeroDivisionError):
        return f"[{'?' * width}]  ??%"


# ── Chunk validator ───────────────────────────────────────────────────────────

def validate_chunks(chunks) -> tuple[bool, list[str], list[str]]:
    errors   = []
    warnings = []

    if not isinstance(chunks, list):
        errors.append(f"run() must return a list — got {type(chunks).__name__}")
        return False, errors, warnings

    if len(chunks) == 0:
        warnings.append("run() returned 0 chunks — check your _fetch() implementation")
        return True, errors, warnings

    for i, chunk in enumerate(chunks):
        if not isinstance(chunk, dict):
            errors.append(f"chunk[{i}] is not a dict: {type(chunk).__name__}")
            continue
        for field in ("title", "content", "source"):
            if field not in chunk:
                errors.append(f"chunk[{i}] missing required field: '{field}'")
            elif not isinstance(chunk[field], str):
                errors.append(
                    f"chunk[{i}].{field} must be a string — "
                    f"got {type(chunk[field]).__name__}"
                )
        if isinstance(chunk.get("content"), str) and chunk["content"].strip() == "":
            warnings.append(f"chunk[{i}] has empty content — will be skipped by Kno")

    return len(errors) == 0, errors, warnings


# ── Driver loader ─────────────────────────────────────────────────────────────

def load_manifest(driver_dir: str) -> dict:
    path = os.path.join(driver_dir, "manifest.json")
    if not os.path.exists(path):
        raise FileNotFoundError(f"manifest.json not found in {driver_dir}")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_module(driver_dir: str, entry: str):
    path = os.path.join(driver_dir, entry)
    if not os.path.exists(path):
        raise FileNotFoundError(f"Entry file not found: {path}")
    spec   = importlib.util.spec_from_file_location("driver", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ── Params helper ─────────────────────────────────────────────────────────────

def _mask(key: str, value: str) -> str:
    sensitive = {"token", "secret", "password", "key", "pwd", "pass"}
    if any(s in key.lower() for s in sensitive):
        return "***"
    return value


# ── JSON output ───────────────────────────────────────────────────────────────

def output_json(result: dict):
    print(json.dumps(result, indent=2, ensure_ascii=False))


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    global USE_COLOR

    parser = argparse.ArgumentParser(
        description="Kno SDK — driver test harness",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("driver_dir",
                        help="Path to the driver folder (must contain manifest.json)")
    parser.add_argument("--param", action="append", default=[], metavar="key=value",
                        help="Driver parameter (repeatable)")
    parser.add_argument("--max-chunks", type=int, default=3, metavar="N",
                        help="Number of sample chunks to display (default: 3)")
    parser.add_argument("--no-color",   action="store_true", help="Disable coloured output")
    parser.add_argument("--json",       action="store_true", help="Output results as JSON")
    args = parser.parse_args()

    if args.no_color or args.json:
        USE_COLOR = False

    driver_dir = os.path.abspath(args.driver_dir)
    if not os.path.isdir(driver_dir):
        print(red(f"✗ Not a directory: {driver_dir}"))
        sys.exit(1)

    # ── Parse --param flags ───────────────────────────────────────────────────
    params = {}
    for raw in args.param:
        if "=" not in raw:
            print(red(f"✗ Invalid --param format: '{raw}'  (expected key=value)"))
            sys.exit(1)
        k, _, v = raw.partition("=")
        params[k.strip()] = v.strip()

    sep = "─" * 62
    if not args.json:
        print(f"\n{sep}")
        print(bold(" Kno Driver Test Harness"))
        print(sep)

    result = {
        "driver_dir": driver_dir,
        "params":     {k: _mask(k, v) for k, v in params.items()},
        "steps":      {},
        "valid":      False,
    }

    # ── Step 1 : load manifest ────────────────────────────────────────────────
    if not args.json:
        print(f"\n{bold('[1/4]')} Loading manifest.json ...")
    try:
        manifest = load_manifest(driver_dir)
        driver_id   = manifest.get("id",   "?")
        driver_name = manifest.get("name", "?")
        entry       = manifest.get("entry", "driver.py")
        if not args.json:
            print(f"  {green('✓')} {driver_id} — {driver_name}")
            print(f"  {dim('entry:')} {entry}  |  {dim('type:')} {manifest.get('type', '?')}  |  {dim('sdk:')} {manifest.get('kno_sdk_version', '—')}")
        result["steps"]["manifest"] = "ok"
        result["manifest"] = {"id": driver_id, "name": driver_name, "entry": entry}
    except Exception as e:
        if not args.json:
            print(f"  {red('✗')} {e}")
        result["steps"]["manifest"] = f"error: {e}"
        if args.json:
            output_json(result)
        sys.exit(1)

    # ── Step 2 : load module ──────────────────────────────────────────────────
    if not args.json:
        print(f"\n{bold('[2/4]')} Loading driver module ...")
    try:
        module = load_module(driver_dir, entry)
        if not args.json:
            print(f"  {green('✓')} {entry} imported successfully")
        if not hasattr(module, "run"):
            raise AttributeError("run() function not found in entry file.")
        result["steps"]["module"] = "ok"
    except Exception as e:
        if not args.json:
            print(f"  {red('✗')} {e}")
        result["steps"]["module"] = f"error: {e}"
        if args.json:
            output_json(result)
        sys.exit(1)

    # ── Step 3 : fill missing params from manifest defaults ───────────────────
    if not args.json:
        print(f"\n{bold('[3/4]')} Checking params ...")
    for p in manifest.get("params", []):
        key     = p.get("key")
        default = p.get("default")
        if key and key not in params:
            if default is not None:
                params[key] = str(default)
                if not args.json:
                    print(f"  {dim(f'↳  {key!r} not provided — using default: {repr(default)!r}')}")
            elif p.get("type") not in ("password",):
                if not args.json:
                    print(f"  {yellow('⚠')}  '{key}' has no value and no default.")

    if not args.json:
        masked = {k: _mask(k, v) for k, v in params.items()}
        print(f"  {green('✓')} params: {masked}")

    # ── Step 4 : run ──────────────────────────────────────────────────────────
    if not args.json:
        print(f"\n{bold('[4/4]')} Running driver ...")

    collector = ProgressCollector(verbose=not args.json)
    start     = time.time()

    try:
        chunks  = module.run(params=params, progress_callback=collector)
        elapsed = round(time.time() - start, 3)
        result["steps"]["run"] = "ok"
        result["elapsed_s"]    = elapsed
    except NotImplementedError as e:
        if not args.json:
            print(f"\n  {red('✗')} NotImplementedError: {e}")
            print(f"  {dim('→ Implement _fetch() and _to_chunk() in driver.py')}")
        result["steps"]["run"] = f"NotImplementedError: {e}"
        if args.json:
            output_json(result)
        sys.exit(1)
    except Exception as e:
        if not args.json:
            print(f"\n  {red('✗')} run() raised {type(e).__name__}: {e}")
            traceback.print_exc()
        result["steps"]["run"] = f"{type(e).__name__}: {e}"
        if args.json:
            output_json(result)
        sys.exit(1)

    # ── Validate output ───────────────────────────────────────────────────────
    valid, errors, warnings = validate_chunks(chunks)
    result["valid"]       = valid
    result["chunk_count"] = len(chunks) if isinstance(chunks, list) else 0
    result["errors"]      = errors
    result["warnings"]    = warnings

    if not args.json:
        print(f"\n{sep}")
        print(f"  {bold('Results')} — {len(chunks)} chunk(s) in {elapsed}s")
        print(sep)

        # Progress summary
        if collector.scan_announced:
            print(f"  {green('✓')} progress_callback — scan announced total")
        else:
            print(f"  {yellow('⚠')}  progress_callback — no 'scan' event sent")

        if collector.loading_count > 0:
            print(f"  {green('✓')} progress_callback — {collector.loading_count} loading event(s) sent")
        elif len(chunks) > 0:
            print(f"  {yellow('⚠')}  progress_callback — no 'loading' events sent")

        # Errors / warnings
        for e in errors:
            print(f"  {red('✗')}  {e}")
        for w in warnings:
            print(f"  {yellow('⚠')}  {w}")
        if valid and not warnings:
            print(f"  {green('✓')} All chunks have required fields")

        # Sample
        if isinstance(chunks, list) and len(chunks) > 0:
            n = min(args.max_chunks, len(chunks))
            print(f"\n  Sample chunks (first {n} of {len(chunks)}):")
            for i, chunk in enumerate(chunks[:n]):
                if not isinstance(chunk, dict):
                    continue
                title    = str(chunk.get("title", ""))[:55]
                clen     = len(str(chunk.get("content", "")))
                source   = chunk.get("source", "")
                metadata = chunk.get("metadata", {})
                print(f"    [{i}] {cyan(repr(title))}")
                print(f"         source={repr(source)}  content_len={clen}")
                if metadata:
                    print(f"         metadata={json.dumps(metadata, ensure_ascii=False)}")

        print(f"\n{sep}")
        if valid:
            print(f"  {green(bold('✓ Driver is valid and ready to use in Kno.'))}")
        else:
            print(f"  {red(bold(f'✗ {len(errors)} error(s) — fix before deploying.'))}")
        print(sep + "\n")

    else:
        # JSON output — add sample chunks
        if isinstance(chunks, list):
            result["sample_chunks"] = [
                {
                    "title":       c.get("title", "")[:80] if isinstance(c, dict) else str(c),
                    "content_len": len(str(c.get("content", ""))) if isinstance(c, dict) else 0,
                    "source":      c.get("source", "") if isinstance(c, dict) else "",
                }
                for c in chunks[:args.max_chunks]
            ]
        output_json(result)

    sys.exit(0 if valid else 1)


if __name__ == "__main__":
    main()