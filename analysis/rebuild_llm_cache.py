"""Rebuild the LLM classification cache from a layer_classifications.csv.

The classification cache (``llm_layer_cache.json``) is gitignored and may not
exist locally, but every published run keeps its full per-project outputs in
``layer_classifications.csv``. This tool reconstructs a schema-v6 cache from
that CSV — including content fingerprints computed from the Title and
"Datasets Used" text that produced each classification — so a register refresh
only pays API calls for new or changed projects instead of re-classifying the
whole register.

The cache records the model, prompt version and effort the classifications were
produced with, read from the release's own ``run_metadata.json``, so the
classifier never mistakes them for output of different settings.

Usage (by default it reads the published release in data/release_pointers.json;
the output path is required and belongs in a gitignored working folder):
    python -m analysis.rebuild_llm_cache --output analysis/outputs_v3/llm_layer_cache.json
    python -m analysis.rebuild_llm_cache \
        --classifications analysis/outputs_classified_<version>/layer_classifications.csv \
        --output analysis/outputs_v3/llm_layer_cache.json
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile

import pandas as pd

try:
    from analysis.llm_theme_analysis_v3 import (
        CACHE_SCHEMA_VERSION,
        RATIONALE_PLACEHOLDER,
        _classification_fingerprint,
        _sanitise_prompt_text,
        _summarise_datasets,
    )
except ModuleNotFoundError:
    from llm_theme_analysis_v3 import (  # type: ignore
        CACHE_SCHEMA_VERSION,
        RATIONALE_PLACEHOLDER,
        _classification_fingerprint,
        _sanitise_prompt_text,
        _summarise_datasets,
    )

ANALYSIS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(ANALYSIS_DIR)
RELEASE_POINTERS_PATH = os.path.join(PROJECT_ROOT, "data", "release_pointers.json")

# The settings that must match before a release's labels can be reused: the
# classifier checks model, prompt version and effort in load_cache; taxonomy
# version is checked here because the prompt is built from the dictionary.
SETTINGS_KEYS = ("model", "prompt_version", "effort", "taxonomy_version")

REQUIRED_COLUMNS = [
    "Record ID",
    "Title",
    "Datasets Used",
    "substantive_domains",
    "analytical_purpose",
]


def published_classifications_csv(pointers_path: str = RELEASE_POINTERS_PATH) -> str:
    """The layer_classifications.csv of the release the dashboard serves."""
    with open(pointers_path, encoding="utf-8") as f:
        classification_dir = json.load(f)["classification_dir"]
    return os.path.join(PROJECT_ROOT, *classification_dir.split("/"), "layer_classifications.csv")


def release_settings(classification_dir: str) -> dict[str, str]:
    """Model, prompt version and effort a release was produced with.

    Read from the release's run_metadata.json, never assumed from the current
    classifier defaults. A release without that record cannot seed a cache.
    """
    path = os.path.join(classification_dir, "run_metadata.json")
    if not os.path.isfile(path):
        raise FileNotFoundError(
            f"{path} is missing, so the settings that produced these classifications are unknown"
        )
    with open(path, encoding="utf-8") as f:
        metadata = json.load(f)
    missing = [key for key in SETTINGS_KEYS if not metadata.get(key)]
    if missing:
        raise ValueError(f"{path} does not record {', '.join(missing)}")
    return {key: str(metadata[key]) for key in SETTINGS_KEYS}


def _split_joined(value) -> list[str]:
    if pd.isna(value):
        return []
    return [part.strip() for part in str(value).split(";") if part.strip()]


def build_cache_entries(classifications: pd.DataFrame) -> dict:
    missing = [col for col in REQUIRED_COLUMNS if col not in classifications.columns]
    if missing:
        raise ValueError(f"Classifications CSV is missing columns: {', '.join(missing)}")

    duplicate_ids = classifications["Record ID"].astype(str).duplicated()
    if duplicate_ids.any():
        raise ValueError(
            f"Classifications CSV contains {int(duplicate_ids.sum())} duplicate Record IDs"
        )

    entries: dict[str, dict] = {}
    for _, row in classifications.iterrows():
        record_id = str(row["Record ID"])
        prompt_title = _sanitise_prompt_text(row["Title"])
        prompt_datasets = _summarise_datasets(row.get("Datasets Used", ""))
        rationale = row.get("rationale")
        entries[record_id] = {
            "substantive_domains": _split_joined(row["substantive_domains"]),
            "analytical_purpose": _split_joined(row["analytical_purpose"]),
            "cross_cutting_tags": _split_joined(row.get("cross_cutting_tags")),
            "rationale": (
                str(rationale)
                if rationale is not None and not pd.isna(rationale) and str(rationale).strip()
                else RATIONALE_PLACEHOLDER
            ),
            "fingerprint": _classification_fingerprint(prompt_title, prompt_datasets),
        }
    return entries


def write_cache(
    entries: dict,
    output_path: str,
    *,
    model: str,
    prompt_version: str,
    effort: str | None = None,
    taxonomy_version: str | None = None,
) -> None:
    meta = {
        "cache_schema_version": CACHE_SCHEMA_VERSION,
        "prompt_version": prompt_version,
        "model": model,
    }
    if effort is not None:
        meta["effort"] = effort
    if taxonomy_version is not None:
        meta["taxonomy_version"] = taxonomy_version
    payload = {
        "__meta__": meta,
        "entries": entries,
    }
    output_dir = os.path.dirname(output_path) or "."
    os.makedirs(output_dir, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix="llm_layer_cache_", suffix=".json", dir=output_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
    except Exception:
        try:
            os.unlink(tmp_path)
        except FileNotFoundError:
            pass
        raise
    os.replace(tmp_path, output_path)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Rebuild llm_layer_cache.json from a layer_classifications.csv"
    )
    parser.add_argument(
        "--classifications",
        default=None,
        help="layer_classifications.csv to rebuild from (default: the published release)",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Where to write the cache; keep it in a gitignored working folder",
    )
    args = parser.parse_args()

    classifications_csv = args.classifications or published_classifications_csv()
    settings = release_settings(os.path.dirname(os.path.abspath(classifications_csv)))
    classifications = pd.read_csv(classifications_csv, encoding="utf-8-sig")
    entries = build_cache_entries(classifications)
    write_cache(entries, args.output, **settings)
    print(
        f"Rebuilt cache with {len(entries):,} entries from {classifications_csv} "
        f"(schema v{CACHE_SCHEMA_VERSION}, prompt {settings['prompt_version']}, "
        f"model {settings['model']}, effort {settings['effort']})"
    )
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
