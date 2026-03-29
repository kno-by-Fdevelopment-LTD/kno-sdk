# ──────────────────────────────────────────────────────────────────────────────
#  Kno SDK — Example Driver : Markdown Folder
#  Version : 1.0.0
#  Type    : script  (requires Pro tier or above)
#
#  Reads all .md files from a local folder (optionally recursive),
#  strips YAML frontmatter if requested, and returns one chunk per file.
#
#  No third-party dependencies — uses the Python standard library only.
# ──────────────────────────────────────────────────────────────────────────────

import os
import re

DRIVER_ID = "driver_markdown_folder"

# Regex to detect and strip YAML frontmatter (--- ... ---)
_FRONTMATTER_RE = re.compile(r"^\s*---\s*\n.*?\n---\s*\n", re.DOTALL)


# ── Entry point ───────────────────────────────────────────────────────────────

def run(params: dict, progress_callback=None) -> list[dict]:
    """
    Entry point called by Kno when the user triggers indexing.

    Params (from manifest.json):
        folder_path       : absolute path to the folder to scan
        recursive         : "yes" | "no" — scan subfolders
        strip_frontmatter : "yes" | "no" — remove YAML frontmatter
        min_length        : minimum content length after stripping (default 50)
    """

    # ── 1. Read and validate parameters ───────────────────────────────────────
    folder_path       = params.get("folder_path", "").strip()
    recursive         = params.get("recursive",         "yes") == "yes"
    strip_frontmatter = params.get("strip_frontmatter", "yes") == "yes"
    min_length        = int(params.get("min_length", "50") or "50")

    if not folder_path:
        raise ValueError("'folder_path' parameter is required.")

    if not os.path.isdir(folder_path):
        raise FileNotFoundError(
            f"Folder not found: {folder_path!r}. "
            "Check the path and make sure Kno has read access."
        )

    # ── 2. Collect .md files ──────────────────────────────────────────────────
    md_files = _collect_files(folder_path, recursive)

    if not md_files:
        return []

    # ── 3. Announce total to the progress bar ─────────────────────────────────
    if progress_callback:
        progress_callback({"type": "scan", "total": len(md_files)})

    # ── 4. Read and convert each file ─────────────────────────────────────────
    chunks = []

    for index, filepath in enumerate(md_files):

        if progress_callback:
            progress_callback({
                "type":  "loading",
                "file":  os.path.relpath(filepath, folder_path),
                "index": index + 1,
                "total": len(md_files),
            })

        chunk = _file_to_chunk(filepath, folder_path,
                               strip_frontmatter, min_length)
        if chunk:
            chunks.append(chunk)

    return chunks


# ── File collection ───────────────────────────────────────────────────────────

def _collect_files(folder_path: str, recursive: bool) -> list[str]:
    """
    Return a sorted list of absolute paths to all .md files in folder_path.
    """
    files = []

    if recursive:
        for root, _, filenames in os.walk(folder_path):
            for name in filenames:
                if name.lower().endswith(".md"):
                    files.append(os.path.join(root, name))
    else:
        for name in os.listdir(folder_path):
            if name.lower().endswith(".md"):
                full = os.path.join(folder_path, name)
                if os.path.isfile(full):
                    files.append(full)

    return sorted(files)


# ── File → chunk ──────────────────────────────────────────────────────────────

def _file_to_chunk(filepath: str, base_folder: str,
                   strip_frontmatter: bool, min_length: int) -> dict | None:
    """
    Read one .md file and return a Kno chunk, or None if it should be skipped.
    """
    try:
        with open(filepath, encoding="utf-8", errors="replace") as f:
            raw = f.read()
    except OSError as e:
        # Unreadable file — skip silently rather than crashing the whole import
        return None

    content = raw

    # ── Strip YAML frontmatter ────────────────────────────────────────────────
    frontmatter_meta = {}
    if strip_frontmatter:
        content, frontmatter_meta = _parse_frontmatter(content)

    content = content.strip()

    # ── Skip files that are too short ─────────────────────────────────────────
    if len(content) < min_length:
        return None

    # ── Build title ───────────────────────────────────────────────────────────
    # Priority: frontmatter "title" > first # heading > filename
    title = (
        frontmatter_meta.get("title")
        or _extract_heading(content)
        or _filename_to_title(filepath)
    )

    # ── Build relative path for metadata ──────────────────────────────────────
    rel_path = os.path.relpath(filepath, base_folder)

    return {
        "title":   title,
        "content": content,
        "source":  DRIVER_ID,
        "metadata": {
            "path":     rel_path,
            "filename": os.path.basename(filepath),
            "size":     len(raw),
            **frontmatter_meta,             # include any frontmatter fields
        },
    }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _parse_frontmatter(text: str) -> tuple[str, dict]:
    """
    Detect and strip YAML frontmatter (--- ... ---).
    Returns (text_without_frontmatter, metadata_dict).
    Only extracts simple key: value pairs — no nested YAML.
    """
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return text, {}

    frontmatter_block = match.group(0)
    remaining         = text[match.end():]
    meta              = {}

    for line in frontmatter_block.splitlines():
        if ":" in line and not line.startswith("---"):
            key, _, value = line.partition(":")
            key   = key.strip().lower()
            value = value.strip().strip('"').strip("'")
            if key and value:
                meta[key] = value

    return remaining, meta


def _extract_heading(text: str) -> str | None:
    """Extract the first # Heading from the markdown content."""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#"):
            # Strip leading # characters and whitespace
            return re.sub(r"^#+\s*", "", line).strip() or None
    return None


def _filename_to_title(filepath: str) -> str:
    """Convert a filename to a readable title: my-doc_name.md → My doc name"""
    name = os.path.splitext(os.path.basename(filepath))[0]
    return re.sub(r"[-_]+", " ", name).strip().capitalize()