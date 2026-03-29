#!/usr/bin/env python3
"""
validate_manifest.py — Kno SDK manifest linter

Validates a driver's manifest.json against the Kno SDK contract.
Exits with code 0 if valid, 1 if errors are found.

Usage:
    python tools/validate_manifest.py <path/to/manifest.json>
    python tools/validate_manifest.py <path/to/driver_folder/>

Examples:
    python tools/validate_manifest.py plugins/driver_my_connector/manifest.json
    python tools/validate_manifest.py plugins/driver_my_connector
"""

import sys
import os
import json
import re

# ── Constants ─────────────────────────────────────────────────────────────────

VALID_TYPES        = {"api", "script", "sql", "blob"}
VALID_PARAM_TYPES  = {"text", "password", "number", "textarea", "select"}
VALID_ENTRY_EXTS   = {".py", ".pyc", ".so", ".pyd"}
SEMVER_RE          = re.compile(r"^\d+\.\d+(\.\d+)?(-[\w.]+)?$")
ID_RE              = re.compile(r"^[a-z][a-z0-9_]*$")

TIER_MAP = {
    "api":    "Pro",
    "script": "Pro",
    "sql":    "Business",
    "blob":   "Business",
}

# ── Colours (graceful fallback on Windows without ANSI) ───────────────────────

def _supports_color() -> bool:
    return hasattr(sys.stdout, "isatty") and sys.stdout.isatty()

if _supports_color():
    GREEN  = "\033[32m"
    YELLOW = "\033[33m"
    RED    = "\033[31m"
    CYAN   = "\033[36m"
    BOLD   = "\033[1m"
    RESET  = "\033[0m"
else:
    GREEN = YELLOW = RED = CYAN = BOLD = RESET = ""


# ── Helpers ───────────────────────────────────────────────────────────────────

def ok(msg):    print(f"  {GREEN}✓{RESET}  {msg}")
def warn(msg):  print(f"  {YELLOW}⚠{RESET}  {msg}")
def err(msg):   print(f"  {RED}✗{RESET}  {msg}")
def info(msg):  print(f"     {CYAN}{msg}{RESET}")


# ── Core validation ───────────────────────────────────────────────────────────

def validate(manifest_path: str) -> tuple[bool, list[str], list[str]]:
    """
    Validate a manifest.json file.

    Returns:
        (valid: bool, errors: list[str], warnings: list[str])
    """
    errors   = []
    warnings = []

    # ── Resolve path ──────────────────────────────────────────────────────────
    if os.path.isdir(manifest_path):
        manifest_path = os.path.join(manifest_path, "manifest.json")

    driver_dir = os.path.dirname(os.path.abspath(manifest_path))

    # ── File existence ────────────────────────────────────────────────────────
    if not os.path.exists(manifest_path):
        errors.append(f"manifest.json not found at: {manifest_path}")
        return False, errors, warnings

    # ── JSON parsing ──────────────────────────────────────────────────────────
    try:
        with open(manifest_path, encoding="utf-8") as f:
            m = json.load(f)
    except json.JSONDecodeError as e:
        errors.append(f"Invalid JSON: {e}")
        return False, errors, warnings

    if not isinstance(m, dict):
        errors.append("manifest.json must be a JSON object, not an array or scalar.")
        return False, errors, warnings

    # ── Required fields ───────────────────────────────────────────────────────
    for field in ("id", "name", "type", "entry"):
        if field not in m:
            errors.append(f"Required field missing: '{field}'")
        elif not isinstance(m[field], str) or not m[field].strip():
            errors.append(f"Field '{field}' must be a non-empty string.")

    if errors:
        return False, errors, warnings

    driver_id   = m["id"]
    driver_name = m["name"]
    driver_type = m["type"]
    entry       = m["entry"]

    # ── id format ─────────────────────────────────────────────────────────────
    if not ID_RE.match(driver_id):
        errors.append(
            f"'id' must be lowercase letters, digits and underscores, "
            f"starting with a letter. Got: '{driver_id}'"
        )

    # ── id matches folder name ────────────────────────────────────────────────
    folder_name = os.path.basename(driver_dir)
    if folder_name and folder_name != driver_id:
        warnings.append(
            f"'id' ({driver_id!r}) does not match the folder name ({folder_name!r}). "
            "Kno uses the folder name for plugin discovery."
        )

    # ── type ──────────────────────────────────────────────────────────────────
    if driver_type not in VALID_TYPES:
        errors.append(
            f"'type' must be one of {sorted(VALID_TYPES)}. Got: '{driver_type}'"
        )

    # ── entry file ────────────────────────────────────────────────────────────
    _, ext = os.path.splitext(entry)
    if ext.lower() not in VALID_ENTRY_EXTS:
        errors.append(
            f"'entry' extension must be one of {sorted(VALID_ENTRY_EXTS)}. "
            f"Got: '{ext}'"
        )

    entry_path = os.path.join(driver_dir, entry)
    if not os.path.exists(entry_path):
        errors.append(
            f"'entry' file not found: {entry!r}  "
            f"(looked in {driver_dir})"
        )
    elif ext.lower() == ".py":
        warnings.append(
            f"'entry' points to a .py source file. "
            "Consider compiling to .pyc or .so before distributing."
        )

    # ── optional fields ───────────────────────────────────────────────────────
    if "version" not in m:
        warnings.append("'version' is missing — recommended (e.g. \"1.0.0\").")
    elif not SEMVER_RE.match(str(m["version"])):
        warnings.append(
            f"'version' does not look like a semantic version: {m['version']!r}"
        )

    if "author" not in m:
        warnings.append("'author' is missing — recommended.")

    if "description" not in m:
        warnings.append("'description' is missing — recommended (max 120 chars).")
    elif len(m["description"]) > 120:
        warnings.append(
            f"'description' is {len(m['description'])} chars — keep it under 120."
        )

    if "kno_sdk_version" not in m:
        warnings.append(
            "'kno_sdk_version' is missing — recommended (e.g. \"1.9\"). "
            "Helps Kno detect compatibility mismatches."
        )

    # ── params ────────────────────────────────────────────────────────────────
    params = m.get("params", [])

    if not isinstance(params, list):
        errors.append("'params' must be an array.")
    else:
        seen_keys = set()
        for i, p in enumerate(params):
            prefix = f"params[{i}]"

            if not isinstance(p, dict):
                errors.append(f"{prefix} must be an object.")
                continue

            # required sub-fields
            for sub in ("key", "label", "type"):
                if sub not in p:
                    errors.append(f"{prefix} missing required field: '{sub}'")
                elif not isinstance(p[sub], str) or not p[sub].strip():
                    errors.append(f"{prefix}.{sub} must be a non-empty string.")

            key        = p.get("key", f"<unnamed_{i}>")
            param_type = p.get("type", "")

            # duplicate keys
            if key in seen_keys:
                errors.append(f"{prefix} duplicate key: '{key}'")
            seen_keys.add(key)

            # type value
            if param_type and param_type not in VALID_PARAM_TYPES:
                errors.append(
                    f"{prefix} (key='{key}') invalid type: '{param_type}'. "
                    f"Must be one of {sorted(VALID_PARAM_TYPES)}."
                )

            # select without options
            if param_type == "select":
                options = p.get("options")
                if not options or not isinstance(options, list) or len(options) == 0:
                    errors.append(
                        f"{prefix} (key='{key}') type 'select' requires a "
                        "non-empty 'options' array: [{\"value\": ..., \"label\": ...}]"
                    )
                else:
                    for j, opt in enumerate(options):
                        if not isinstance(opt, dict) or "value" not in opt or "label" not in opt:
                            errors.append(
                                f"{prefix}.options[{j}] must have 'value' and 'label' fields."
                            )

            # password with default
            if param_type == "password" and "default" in p and p["default"]:
                warnings.append(
                    f"{prefix} (key='{key}') has a non-empty 'default' on a "
                    "password field — default values are visible in the form."
                )

    return len(errors) == 0, errors, warnings


# ── Report printer ────────────────────────────────────────────────────────────

def print_report(manifest_path: str, valid: bool,
                 errors: list, warnings: list, manifest: dict = None):

    sep = "─" * 60
    print(f"\n{sep}")
    print(f"{BOLD} Kno manifest validator{RESET}")
    print(sep)
    print(f"  File : {manifest_path}\n")

    if manifest:
        m_id    = manifest.get("id",    "—")
        m_name  = manifest.get("name",  "—")
        m_type  = manifest.get("type",  "—")
        m_entry = manifest.get("entry", "—")
        m_ver   = manifest.get("version", "—")
        m_sdk   = manifest.get("kno_sdk_version", "—")
        params  = manifest.get("params", [])
        tier    = TIER_MAP.get(m_type, "—")

        print(f"  {'id':<18} {CYAN}{m_id}{RESET}")
        print(f"  {'name':<18} {m_name}")
        print(f"  {'type':<18} {m_type}  (requires {tier} tier)")
        print(f"  {'entry':<18} {m_entry}")
        print(f"  {'version':<18} {m_ver}")
        print(f"  {'kno_sdk_version':<18} {m_sdk}")
        print(f"  {'params':<18} {len(params)} defined")
        if params:
            for p in params:
                key     = p.get("key", "?")
                ptype   = p.get("type", "?")
                default = p.get("default")
                dflt    = f"  default={repr(default)}" if default is not None else "  (no default)"
                print(f"    {'':4}{'— ' + key:<22} {ptype:<10}{dflt}")
        print()

    if errors:
        print(f"  {RED}{BOLD}Errors ({len(errors)}){RESET}")
        for e in errors:
            err(e)
        print()

    if warnings:
        print(f"  {YELLOW}Warnings ({len(warnings)}){RESET}")
        for w in warnings:
            warn(w)
        print()

    print(sep)
    if valid and not warnings:
        print(f"  {GREEN}{BOLD}✓ manifest.json is valid{RESET}")
    elif valid:
        print(f"  {YELLOW}{BOLD}✓ manifest.json is valid  ({len(warnings)} warning(s)){RESET}")
    else:
        print(f"  {RED}{BOLD}✗ manifest.json has {len(errors)} error(s){RESET}")
    print(sep + "\n")


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    path = sys.argv[1]

    # Resolve to manifest.json if a folder was given
    manifest_path = os.path.join(path, "manifest.json") if os.path.isdir(path) else path

    valid, errors, warnings = validate(manifest_path)

    # Load manifest again for the report (only if file was parseable)
    manifest = None
    if os.path.exists(manifest_path):
        try:
            with open(manifest_path, encoding="utf-8") as f:
                manifest = json.load(f)
        except Exception:
            pass

    print_report(manifest_path, valid, errors, warnings, manifest)
    sys.exit(0 if valid else 1)


if __name__ == "__main__":
    main()