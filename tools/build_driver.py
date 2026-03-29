#!/usr/bin/env python3
"""
build_driver.py — Kno SDK driver compiler & packager

Validates, compiles, and packages a driver into a zip ready for deployment.

Usage:
    python tools/build_driver.py <driver_folder> [options]

Options:
    --output DIR        Output directory for the zip file (default: ./dist)
    --no-compile        Skip .pyc compilation — include .py source as-is
    --force             Overwrite existing output zip without prompting
    --no-color          Disable coloured output

Steps performed:
    1. Validate manifest.json
    2. Compile driver entry .py → .pyc  (unless --no-compile)
    3. Copy manifest.json + compiled entry + README.txt (if present)
    4. Create <driver_id>_v<version>.zip in the output directory

Examples:
    python tools/build_driver.py plugins/driver_my_connector
    python tools/build_driver.py plugins/driver_my_connector --output ./dist
    python tools/build_driver.py plugins/driver_my_connector --no-compile
"""

import sys
import os
import json
import shutil
import zipfile
import argparse
import tempfile
import importlib.util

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

def ok(msg):   print(f"  {green('✓')}  {msg}")
def warn(msg): print(f"  {yellow('⚠')}  {msg}")
def err(msg):  print(f"  {red('✗')}  {msg}")
def step(n, total, msg): print(f"\n{bold(f'[{n}/{total}]')} {msg} ...")


# ── Manifest loader ───────────────────────────────────────────────────────────

def load_manifest(driver_dir: str) -> dict:
    path = os.path.join(driver_dir, "manifest.json")
    if not os.path.exists(path):
        raise FileNotFoundError(f"manifest.json not found in {driver_dir}")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ── Inline manifest validator (subset — full validation via validate_manifest.py) ──

def quick_validate(manifest: dict, driver_dir: str) -> tuple[bool, list[str]]:
    errors = []
    for field in ("id", "name", "type", "entry"):
        if not manifest.get(field):
            errors.append(f"Required field missing or empty: '{field}'")

    valid_types = {"api", "script", "sql", "blob"}
    if manifest.get("type") and manifest["type"] not in valid_types:
        errors.append(f"'type' must be one of {sorted(valid_types)} — got: '{manifest['type']}'")

    entry = manifest.get("entry", "")
    if entry:
        entry_path = os.path.join(driver_dir, entry)
        if not os.path.exists(entry_path):
            errors.append(f"'entry' file not found: '{entry}'")

    return len(errors) == 0, errors


# ── Compiler ──────────────────────────────────────────────────────────────────

def compile_to_pyc(source_path: str, dest_dir: str) -> str:
    """
    Compile a .py file to .pyc and place it in dest_dir.
    Returns the filename of the generated .pyc (basename only).
    """
    import py_compile
    import importlib.util

    py_compile.compile(source_path, cfile=None, doraise=True)

    # Find the generated .pyc in __pycache__
    cache_dir  = os.path.join(os.path.dirname(source_path), "__pycache__")
    base       = os.path.splitext(os.path.basename(source_path))[0]
    pyc_files  = [f for f in os.listdir(cache_dir) if f.startswith(base + ".") and f.endswith(".pyc")]

    if not pyc_files:
        raise FileNotFoundError(f"No .pyc found in {cache_dir} after compilation")

    pyc_src      = os.path.join(cache_dir, sorted(pyc_files)[-1])
    pyc_destname = base + ".pyc"
    pyc_dest     = os.path.join(dest_dir, pyc_destname)
    shutil.copy2(pyc_src, pyc_dest)
    return pyc_destname


# ── Patcher — update entry in manifest copy ───────────────────────────────────

def patch_manifest_entry(manifest: dict, new_entry: str) -> dict:
    m = dict(manifest)
    m["entry"] = new_entry
    return m


# ── Zip builder ───────────────────────────────────────────────────────────────

def build_zip(stage_dir: str, driver_id: str, output_path: str):
    """
    Create a zip where all files are inside a <driver_id>/ subfolder.
    """
    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for fname in os.listdir(stage_dir):
            fpath    = os.path.join(stage_dir, fname)
            arcname  = os.path.join(driver_id, fname)
            zf.write(fpath, arcname)


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    global USE_COLOR

    parser = argparse.ArgumentParser(
        description="Kno SDK — driver compiler & packager",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("driver_dir",              help="Path to the driver folder")
    parser.add_argument("--output",  default="dist", metavar="DIR",
                        help="Output directory (default: ./dist)")
    parser.add_argument("--no-compile", action="store_true",
                        help="Skip .pyc compilation — bundle .py source as-is")
    parser.add_argument("--force",      action="store_true",
                        help="Overwrite existing zip without prompting")
    parser.add_argument("--no-color",   action="store_true",
                        help="Disable coloured output")
    args = parser.parse_args()

    if args.no_color:
        USE_COLOR = False

    driver_dir = os.path.abspath(args.driver_dir)
    output_dir = os.path.abspath(args.output)
    TOTAL_STEPS = 4

    sep = "─" * 62
    print(f"\n{sep}")
    print(bold(" Kno Driver Builder"))
    print(sep)
    print(f"  {dim('Source :')} {driver_dir}")
    print(f"  {dim('Output :')} {output_dir}")

    # ── Step 1 : load & validate manifest ────────────────────────────────────
    step(1, TOTAL_STEPS, "Validating manifest.json")

    try:
        manifest = load_manifest(driver_dir)
    except Exception as e:
        err(str(e))
        sys.exit(1)

    valid, errors = quick_validate(manifest, driver_dir)
    if not valid:
        for e in errors:
            err(e)
        print(f"\n  {red('Run validate_manifest.py for a full report.')}")
        sys.exit(1)

    driver_id   = manifest["id"]
    driver_name = manifest["name"]
    driver_type = manifest["type"]
    entry       = manifest["entry"]
    version     = manifest.get("version", "0.0.0")
    entry_ext   = os.path.splitext(entry)[1].lower()

    ok(f"{driver_id} — {driver_name}  (type={driver_type}, v{version})")

    # ── Step 2 : determine output zip path ────────────────────────────────────
    zip_name = f"{driver_id}_v{version}.zip"
    zip_path = os.path.join(output_dir, zip_name)

    if os.path.exists(zip_path) and not args.force:
        print(f"\n  {yellow('⚠')}  Output file already exists: {zip_path}")
        answer = input("     Overwrite? [y/N] ").strip().lower()
        if answer not in ("y", "yes"):
            print("  Aborted.")
            sys.exit(0)

    os.makedirs(output_dir, exist_ok=True)

    # ── Step 3 : compile ──────────────────────────────────────────────────────
    step(2, TOTAL_STEPS, "Compiling entry file")

    with tempfile.TemporaryDirectory() as stage_dir:

        compiled_entry = entry  # default — may be updated

        if args.no_compile:
            warn("--no-compile set — bundling source .py as-is")
            if entry_ext == ".py":
                shutil.copy2(os.path.join(driver_dir, entry), stage_dir)
        elif entry_ext == ".py":
            try:
                source_path    = os.path.join(driver_dir, entry)
                compiled_entry = compile_to_pyc(source_path, stage_dir)
                ok(f"{entry}  →  {compiled_entry}")
            except Exception as e:
                err(f"Compilation failed: {e}")
                print(f"  {dim('→ Use --no-compile to bundle source .py instead.')}")
                sys.exit(1)
        elif entry_ext in (".pyc", ".so", ".pyd"):
            # Already compiled — just copy
            shutil.copy2(os.path.join(driver_dir, entry), stage_dir)
            ok(f"{entry} already compiled — copied as-is")
        else:
            err(f"Unsupported entry extension: '{entry_ext}'")
            sys.exit(1)

        # ── Step 4 : assemble stage dir ───────────────────────────────────────
        step(3, TOTAL_STEPS, "Assembling package")

        # Write patched manifest.json (entry updated to .pyc if compiled)
        patched = patch_manifest_entry(manifest, compiled_entry)
        with open(os.path.join(stage_dir, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump(patched, f, indent=2, ensure_ascii=False)
        ok("manifest.json written")

        # Optional files
        for optional in ("README.txt", "README.md", "CHANGELOG.txt"):
            src = os.path.join(driver_dir, optional)
            if os.path.exists(src):
                shutil.copy2(src, stage_dir)
                ok(f"{optional} included")

        # List what's in the package
        files_in_package = sorted(os.listdir(stage_dir))
        print(f"\n  Package contents ({len(files_in_package)} file(s)):")
        for fname in files_in_package:
            fsize = os.path.getsize(os.path.join(stage_dir, fname))
            print(f"    {cyan(driver_id)}/{fname}  {dim(f'({_human_size(fsize)})')}")

        # ── Step 5 : zip ──────────────────────────────────────────────────────
        step(4, TOTAL_STEPS, "Creating zip archive")

        try:
            build_zip(stage_dir, driver_id, zip_path)
        except Exception as e:
            err(f"Failed to create zip: {e}")
            sys.exit(1)

        zip_size = os.path.getsize(zip_path)
        ok(f"{zip_name}  ({_human_size(zip_size)})")

    # ── Summary ───────────────────────────────────────────────────────────────
    print(f"\n{sep}")
    print(f"  {green(bold('✓ Build successful'))}")
    print(f"\n  {dim('Output  :')} {zip_path}")
    print(f"  {dim('Deploy  :')} unzip {zip_name} -d <kno_release>/plugins/")
    print(f"\n  {dim('Tip     : verify the compiled driver before shipping:')}")
    print(f"  {dim(f'           python tools/test_harness.py plugins/{driver_id}')}")
    print(sep + "\n")


# ── Helpers ───────────────────────────────────────────────────────────────────

def _human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


if __name__ == "__main__":
    main()