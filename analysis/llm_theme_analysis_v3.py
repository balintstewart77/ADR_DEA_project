"""
LLM Classification of DEA Project Titles
========================================
Implements a classification framework that avoids collapsing all nuance into a
single subject-area label:

    Layer A — Substantive Domain   (1 or more from 14 themes)
    Layer C — Analytical Purpose   (1 or 2)
    Cross-cutting tags             (0 or more)

Each output is classified independently so that patterns across dimensions can
be analysed separately (e.g. all COVID-tagged projects, or all "Policy Evaluation"
projects regardless of domain). Record linkage is no longer an LLM output; it is
derived deterministically from the register reference layer.

Output format per project:
{
  "ProjectID": {
    "substantive_domains": ["Education & Skills", "Labour Market & Employment"],
    "analytical_purpose": ["Life-Course / Trajectory Analysis"],
    "cross_cutting_tags": ["COVID-19 & Pandemic"]
  }
}

Requirements:
    pip install anthropic pandas pydantic

Usage:
    export ANTHROPIC_API_KEY=sk-ant-...   (Unix)
    set   ANTHROPIC_API_KEY=sk-ant-...   (Windows)

    python analysis/llm_theme_analysis_v3.py
    python analysis/llm_theme_analysis_v3.py --model claude-fable-5 --output-dir analysis/outputs_classified_YYYYMMDD_fable5
    python analysis/llm_theme_analysis_v3.py --model claude-opus-4-8 --output-dir analysis/outputs_opus_4_8

Outputs (written to analysis/outputs_v3/):
    - layer_classifications.csv     : One row per project, all LLM outputs
    - layer_a_by_year.csv           : Domain frequency by year
    - layer_c_by_year.csv           : Analytical purpose frequency by year
    - layer_summary.txt             : Narrative analysis
    - llm_layer_cache.json          : Cache of raw LLM outputs
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import textwrap
import time
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

try:
    import anthropic
except ImportError:  # optional dependency: only needed to run classification
    anthropic = None
import pandas as pd
import yaml
from pydantic import BaseModel, Field, TypeAdapter, ValidationError, field_validator


def _require_anthropic():
    if anthropic is None:
        raise ImportError(
            "The 'anthropic' package is required to run LLM classification. "
            "Install it with: pip install -r requirements-llm.txt"
        )
    return anthropic

try:
    from analysis.register_cleaning import DATA_DIR, clean_register_dataframe, load_raw_register
except ModuleNotFoundError:
    from register_cleaning import DATA_DIR, clean_register_dataframe, load_raw_register  # type: ignore


def _make_console_output_safe() -> None:
    """Prevent Unicode log output from crashing on legacy Windows consoles."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(errors="backslashreplace")
            except (OSError, ValueError):
                pass


_make_console_output_safe()

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "outputs_v3")

CACHE_FILE = os.path.join(OUTPUT_DIR, "llm_layer_cache.json")
# v6: entries carry a "fingerprint" of the prompt inputs so register content
# changes invalidate per-project rather than being silently reused.
CACHE_SCHEMA_VERSION = 6
PROMPT_VERSION = "dict-1.0-rc2"

MODEL      = "claude-fable-5"
# Reasoning effort, sent explicitly on every request. "high" is what the API
# applies to this model when output_config is omitted, so pinning it records
# the setting without changing what earlier runs did. Classifications depend
# on it, so it is written into the cache metadata and a change invalidates the
# cache. Raise it only against a measured comparison.
EFFORT     = "high"      # low | medium | high | xhigh | max
BATCH_SIZE = 10          # projects per LLM batch
MAX_TOKENS = 8192        # generous ceiling -- BATCH_SIZE projects x ~180 tokens/entry
MAX_RETRIES = 3          # retry transient API failures before giving up
RATIONALE_PLACEHOLDER = "(rationale not provided)"
LAST_PROMPT_CACHE_USAGE: dict[str, int | None] = {}

# Facts about this run, accumulated as it goes and written to
# run_metadata.json at the end. Only what the run observes directly.
RUN_STATS: dict = {
    "source_register": None,
    "seed_cache_entries": 0,
    "fresh_api_classifications": 0,
    "api_batch_sizes": [],
    "cache_creation_input_tokens": 0,
    "cache_read_input_tokens": 0,
    "prompt_cache_reuse_batches": 0,
}

# ---------------------------------------------------------------------------
# Taxonomy data dictionary
# ---------------------------------------------------------------------------

TAXONOMY_FILENAME = "taxonomy_data_dictionary.yaml"
LAYER_A_DOMAIN = "Layer A -- domain"
LAYER_C_PURPOSE = "Layer C -- purpose"
LAYER_CROSS_CUTTING_TAG = "Cross-cutting tag"
PROMPT_LAYERS = (LAYER_A_DOMAIN, LAYER_C_PURPOSE, LAYER_CROSS_CUTTING_TAG)


def _find_taxonomy_path() -> Path:
    """Locate the taxonomy dictionary by walking up from this file."""
    script_path = Path(__file__).resolve()
    for directory in script_path.parents:
        candidate = directory / TAXONOMY_FILENAME
        if candidate.is_file():
            return candidate
    expected = script_path.parent.parent / TAXONOMY_FILENAME
    raise FileNotFoundError(
        f"Taxonomy data dictionary not found. Expected {TAXONOMY_FILENAME} at {expected}"
    )


def _load_taxonomy_dictionary() -> dict:
    path = _find_taxonomy_path()
    try:
        with path.open(encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except yaml.YAMLError as e:
        raise RuntimeError(f"Failed to parse taxonomy data dictionary at {path}") from e
    except OSError as e:
        raise RuntimeError(f"Failed to read taxonomy data dictionary at {path}") from e
    if not isinstance(data, dict):
        raise RuntimeError(f"Taxonomy data dictionary at {path} did not parse to a mapping")
    if not isinstance(data.get("categories"), list):
        raise RuntimeError(f"Taxonomy data dictionary at {path} is missing a categories list")
    if not isinstance(data.get("metadata"), dict):
        raise RuntimeError(f"Taxonomy data dictionary at {path} is missing a metadata block")
    return data


TAXONOMY_DATA = _load_taxonomy_dictionary()


def _flatten_dictionary_text(value: object) -> str:
    """Collapse YAML-folded whitespace without changing wording."""
    return " ".join(str(value or "").split()).strip()


def _in_prompt_category(category: dict, layer: str) -> bool:
    status = _flatten_dictionary_text(category.get("status")).lower()
    return (
        category.get("layer") == layer
        and category.get("include_in_prompt") is True
        and not status.startswith("removed")
    )


def _categories_for_layer(layer: str) -> list[dict]:
    return [
        category
        for category in TAXONOMY_DATA["categories"]
        if isinstance(category, dict) and _in_prompt_category(category, layer)
    ]


LAYER_CATEGORIES = {layer: _categories_for_layer(layer) for layer in PROMPT_LAYERS}


def _labels_for_layer(layer: str) -> list[str]:
    labels = []
    for category in LAYER_CATEGORIES[layer]:
        label = category.get("label")
        if not isinstance(label, str) or not label.strip():
            raise RuntimeError(f"Taxonomy category in {layer} is missing a label")
        labels.append(label)
    return labels


DOMAINS = _labels_for_layer(LAYER_A_DOMAIN)
PURPOSES = _labels_for_layer(LAYER_C_PURPOSE)
CROSS_CUTTING_TAGS = _labels_for_layer(LAYER_CROSS_CUTTING_TAG)

DOMAIN_LABELS = set(DOMAINS)
PURPOSE_LABELS = set(PURPOSES)
CROSS_CUTTING_TAG_LABELS = set(CROSS_CUTTING_TAGS)


def _fallback_label_for_layer(layer: str) -> str:
    matches = [
        label
        for label in _labels_for_layer(layer)
        if label.lower().startswith("unclear ")
    ]
    if len(matches) != 1:
        raise RuntimeError(f"Expected exactly one unclear fallback label for {layer}, found {matches}")
    return matches[0]


UNCLEAR_DOMAIN_LABEL = _fallback_label_for_layer(LAYER_A_DOMAIN)
UNCLEAR_PURPOSE_LABEL = _fallback_label_for_layer(LAYER_C_PURPOSE)


def _render_category_guidance(category: dict) -> str:
    label = _flatten_dictionary_text(category.get("label"))
    definition = _flatten_dictionary_text(category.get("definition"))
    include = _flatten_dictionary_text(category.get("inclusion_rules"))
    exclude = _flatten_dictionary_text(category.get("exclusion_rules"))
    return "\n".join([
        label,
        f"  Definition: {definition}",
        f"  Include: {include}",
        f"  Exclude: {exclude}",
    ])


def _render_layer_guidance(layer: str) -> str:
    return "\n\n".join(_render_category_guidance(category) for category in LAYER_CATEGORIES[layer])


METADATA_RULE_KEYS = (
    "layer_a_assignment_rule",
    "layer_c_assignment_rule",
    "unclear_fallback_rule",
)

def _metadata_rule_value(key: str) -> str:
    metadata = TAXONOMY_DATA["metadata"]
    if key not in metadata:
        raise RuntimeError(f"Taxonomy metadata is missing {key}")
    return _flatten_dictionary_text(metadata[key])


def _cross_layer_principle_values() -> list[str]:
    principles = TAXONOMY_DATA["metadata"].get("cross_layer_assignment_principles")
    if not isinstance(principles, dict):
        raise RuntimeError("Taxonomy metadata is missing cross_layer_assignment_principles")
    return [_flatten_dictionary_text(value) for value in principles.values()]


def _render_assignment_rules() -> str:
    lines = [_metadata_rule_value(key) for key in METADATA_RULE_KEYS]
    lines.extend(_cross_layer_principle_values())
    lines.append(_metadata_rule_value("methodology_domain_purpose_distinction"))
    return "\n\n".join(lines)


# ---------------------------------------------------------------------------
# Pydantic models for structured output
# ---------------------------------------------------------------------------

class ProjectLayers(BaseModel):
    project_id: str
    substantive_domains: list[str]
    analytical_purpose: list[str]
    cross_cutting_tags: list[str] = Field(default_factory=list)
    rationale: str

    @field_validator("substantive_domains")
    @classmethod
    def clean_domains(cls, v):
        if not v:
            return [UNCLEAR_DOMAIN_LABEL]
        invalid = [d for d in v if d not in DOMAIN_LABELS]
        if invalid:
            raise ValueError(f"Unknown Layer A domain label(s): {invalid}")
        # Deduplicate while preserving order
        seen, deduped = set(), []
        for d in v:
            if d not in seen:
                seen.add(d)
                deduped.append(d)
        # Drop the unclear fallback if a real domain is present
        if len(deduped) > 1:
            deduped = [d for d in deduped if d != UNCLEAR_DOMAIN_LABEL] or [UNCLEAR_DOMAIN_LABEL]
        return deduped

    @field_validator("analytical_purpose")
    @classmethod
    def clean_purposes(cls, v):
        if not v:
            return [UNCLEAR_PURPOSE_LABEL]
        invalid = [p for p in v if p not in PURPOSE_LABELS]
        if invalid:
            raise ValueError(f"Unknown Layer C purpose label(s): {invalid}")
        # Deduplicate while preserving order, cap at 2
        seen, deduped = set(), []
        for p in v:
            if p not in seen:
                seen.add(p)
                deduped.append(p)
        deduped = deduped[:2]
        # Drop the unclear fallback if a real purpose is present
        if len(deduped) > 1:
            deduped = [p for p in deduped if p != UNCLEAR_PURPOSE_LABEL] or [UNCLEAR_PURPOSE_LABEL]
        return deduped

    @field_validator("cross_cutting_tags")
    @classmethod
    def clean_cross_cutting_tags(cls, v):
        if not v:
            return []
        seen, deduped = set(), []
        for tag in v:
            if tag in CROSS_CUTTING_TAG_LABELS and tag not in seen:
                seen.add(tag)
                deduped.append(tag)
        return deduped

    @field_validator("rationale")
    @classmethod
    def validate_rationale(cls, v):
        if not isinstance(v, str) or not v.strip():
            raise ValueError("rationale must be a non-empty string")
        return v.strip()


class BatchLayerResult(BaseModel):
    classifications: list[ProjectLayers]


class BatchClassificationError(RuntimeError):
    """Raised when a batch response cannot be safely accepted."""


# ---------------------------------------------------------------------------
# Label normalisation (for replies that miss the label vocabulary)
# ---------------------------------------------------------------------------

# Build lookup tables: lowercase → canonical label
_DOMAIN_LOOKUP = {d.lower(): d for d in DOMAINS}
_PURPOSE_LOOKUP = {p.lower(): p for p in PURPOSES}
_TAG_LOOKUP = {tag.lower(): tag for tag in CROSS_CUTTING_TAGS}


def _normalise_label(value: str, lookup: dict) -> str | None:
    """Try to match a label to a canonical form. Returns None if no match."""
    v = value.strip()
    # Exact match
    if v in lookup.values():
        return v
    # Case-insensitive match
    low = v.lower()
    if low in lookup:
        return lookup[low]
    # Strip trailing/leading whitespace variants and common punctuation
    cleaned = low.strip(" .,;")
    if cleaned in lookup:
        return lookup[cleaned]
    return None


def _normalise_classification_dict(raw_dict: dict) -> dict:
    """
    Normalise label strings in a raw classification dict before Pydantic validation.
    Fixes case mismatches, cross-layer label swaps, and minor spelling variants.
    """
    if "classifications" not in raw_dict:
        return raw_dict

    for entry in raw_dict["classifications"]:
        # Normalise domains
        if "substantive_domains" in entry and isinstance(entry["substantive_domains"], list):
            normalised = []
            for d in entry["substantive_domains"]:
                canon = _normalise_label(d, _DOMAIN_LOOKUP)
                if canon:
                    normalised.append(canon)
                # else: drop unrecognised labels rather than failing
            entry["substantive_domains"] = normalised if normalised else [UNCLEAR_DOMAIN_LABEL]

        # Normalise purposes
        if "analytical_purpose" in entry and isinstance(entry["analytical_purpose"], list):
            normalised = []
            for p in entry["analytical_purpose"]:
                canon = _normalise_label(p, _PURPOSE_LOOKUP)
                if canon:
                    normalised.append(canon)
            entry["analytical_purpose"] = normalised if normalised else [UNCLEAR_PURPOSE_LABEL]

        # Normalise cross-cutting tags
        if "cross_cutting_tags" in entry and isinstance(entry["cross_cutting_tags"], list):
            normalised = []
            for tag in entry["cross_cutting_tags"]:
                canon = _normalise_label(tag, _TAG_LOOKUP)
                if canon:
                    normalised.append(canon)
            entry["cross_cutting_tags"] = normalised
        else:
            entry["cross_cutting_tags"] = []

        rationale = entry.get("rationale")
        if not isinstance(rationale, str) or not rationale.strip():
            project_id = entry.get("project_id", "<unknown>")
            print(f"  [warning] Missing rationale for {project_id}; using placeholder")
            entry["rationale"] = RATIONALE_PLACEHOLDER
        else:
            entry["rationale"] = rationale.strip()

    return raw_dict


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------


def load_data(data_dir: str = DATA_DIR) -> pd.DataFrame:
    df_raw, source_file = load_raw_register(data_dir)
    RUN_STATS["source_register"] = _relative_to_project(source_file)
    df, _stats = clean_register_dataframe(df_raw, output_dir=OUTPUT_DIR)
    return df


def filter_to_record_ids(df: pd.DataFrame, record_ids_path: str) -> pd.DataFrame:
    """Restrict the dataset to record IDs listed in a CSV file."""
    subset = pd.read_csv(record_ids_path, encoding="utf-8-sig")
    if "Record ID" not in subset.columns:
        raise ValueError(f"{record_ids_path} must contain a 'Record ID' column")

    wanted_ids = subset["Record ID"].astype(str).dropna().tolist()
    out = df[df["Record ID"].astype(str).isin(wanted_ids)].copy()
    missing = sorted(set(wanted_ids) - set(out["Record ID"].astype(str)))
    if missing:
        raise ValueError(f"{len(missing)} Record ID(s) from {record_ids_path} were not found in the DEA data")
    return out.reset_index(drop=True)


# ---------------------------------------------------------------------------
# Caching helpers
# ---------------------------------------------------------------------------

def load_cache(cache_path: str) -> dict:
    if os.path.exists(cache_path):
        try:
            with open(cache_path, encoding="utf-8") as f:
                raw = json.load(f)
        except (json.JSONDecodeError, ValueError) as e:
            print(f"[cache] Corrupt cache file ({e}) - starting fresh")
            return {}
        if not isinstance(raw, dict) or "entries" not in raw:
            print("[cache] Unrecognised cache format - invalidating cache")
            return {}
        meta = raw.get("__meta__", {})
        if meta.get("cache_schema_version") != CACHE_SCHEMA_VERSION:
            print(
                "[cache] Schema version mismatch - invalidating cache. "
                "To upgrade a pre-v6 cache (or rebuild one from a previous "
                "layer_classifications.csv) without re-classifying, run: "
                "python -m analysis.rebuild_llm_cache"
            )
            return {}
        if meta.get("prompt_version") != PROMPT_VERSION:
            print(f"[cache] Prompt version changed ({meta.get('prompt_version')} -> {PROMPT_VERSION}) "
                  f"- invalidating cache")
            return {}
        if meta.get("model") != MODEL:
            print(f"[cache] Model changed ({meta.get('model')} -> {MODEL}) "
                  f"- invalidating cache")
            return {}
        cached_effort = meta.get("effort")
        if cached_effort is None:
            # Written before effort was pinned. The entries were produced at
            # the API default, which EFFORT now names, so they stay valid and
            # the setting is recorded from this run on.
            print(f"[cache] Effort not recorded in this cache; keeping entries "
                  f"and recording '{EFFORT}' from now on")
        elif cached_effort != EFFORT:
            print(f"[cache] Effort changed ({cached_effort} -> {EFFORT}) "
                  f"- invalidating cache")
            return {}
        return raw.get("entries", {})
    return {}


def save_cache(cache: dict, cache_path: str):
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    payload = {
        "__meta__": {
            "cache_schema_version": CACHE_SCHEMA_VERSION,
            "prompt_version": PROMPT_VERSION,
            "model": MODEL,
            "effort": EFFORT,
        },
        "entries": cache,
    }
    cache_dir = os.path.dirname(cache_path)
    fd, tmp_path = tempfile.mkstemp(prefix="llm_layer_cache_", suffix=".json", dir=cache_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, cache_path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except FileNotFoundError:
            pass
        raise


# ---------------------------------------------------------------------------
# LLM classification
# ---------------------------------------------------------------------------

def _sanitise_prompt_text(value: str) -> str:
    """Normalise text before inserting it into the prompt."""
    text = " ".join(str(value).split())
    text = text.replace("```", "'''")
    text = text.replace("{", "(").replace("}", ")")
    text = text.replace("[", "(").replace("]", ")")
    return text.strip()


def _summarise_datasets(raw: str, max_chars: int = 600) -> str:
    """Produce a concise, prompt-safe summary of the 'Datasets Used' field."""
    if not isinstance(raw, str) or not raw.strip():
        return "(no datasets listed)"
    # Register text cleaning is owned by clean_register_dataframe(); this only
    # flattens the cleaned dataset field for compact prompt display.
    text = " ".join(raw.split())
    if len(text) > max_chars:
        text = text[:max_chars] + "..."
    text = _sanitise_prompt_text(text)
    return text


def _classification_fingerprint(prompt_title: str, prompt_datasets: str) -> str:
    """Hash of the exact prompt inputs for a project.

    Stored on each cache entry; a mismatch means the register content behind a
    Record ID changed since classification, so the entry must not be reused.
    """
    payload = f"{prompt_title}\n{prompt_datasets}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _build_projects_block(projects: list[dict]) -> str:
    numbered = "\n".join(
        f'{i + 1}. [{p["prompt_id"]}] Title: {p["prompt_title"]} | Datasets: {p["prompt_datasets"]}'
        for i, p in enumerate(projects)
    )
    return "\n".join([
        "══════════════════════════════════════════════════════════════",
        "PROJECTS TO CLASSIFY",
        "══════════════════════════════════════════════════════════════",
        numbered,
    ])


@lru_cache(maxsize=1)
def _build_static_prompt() -> str:
    prompt = textwrap.dedent("""
        You are a research classification expert specialising in UK administrative data research.
        Classify each project below using the active LLM outputs: substantive domains,
        analytical purpose, and cross-cutting tags.
        Each project shows a title and the datasets it accesses.

        ══════════════════════════════════════════════════════════════
        LAYER A — SUBSTANTIVE DOMAIN  (assign 1 or more)
        ══════════════════════════════════════════════════════════════
        __DOMAIN_GUIDANCE__

        ══════════════════════════════════════════════════════════════
        LAYER C — ANALYTICAL PURPOSE  (assign 1 or 2)
        ══════════════════════════════════════════════════════════════
        __PURPOSE_GUIDANCE__

        ══════════════════════════════════════════════════════════════
        CROSS-CUTTING TAGS  (assign zero or more)
        ══════════════════════════════════════════════════════════════
        __TAG_GUIDANCE__

        ══════════════════════════════════════════════════════════════
        CLASSIFICATION RULES
        ══════════════════════════════════════════════════════════════
        __ASSIGNMENT_RULES__

        Respond with a JSON object matching this schema exactly:
        {
          "classifications": [
            {
              "project_id": "<Record ID shown in brackets, e.g. 2020/001>",
              "substantive_domains": ["<domain>", ...],
              "analytical_purpose": ["<purpose>"],
              "cross_cutting_tags": ["<tag>", ...],
              "rationale": "Assigned <domains> because <evidence>; <purpose> because <evidence>; <tag or no tag> because <evidence>."
            },
            ...
          ]
        }

        The "project_id" field must repeat the exact Record ID shown in brackets
        for each project (e.g. "2020/001" or "2023/045").
        Use only the labels defined above, spelled exactly as shown.
        The "cross_cutting_tags" list may be empty ([]), contain one tag, or contain
        multiple tags; assign each tag independently of the other outputs.
        For each project, also provide a "rationale" field: a single concise
        sentence explaining each layer's assignment in turn. Use the structure:
        "Assigned <domains> because <evidence>; <purpose> because <evidence>;
        <tag or no tag> because <evidence>."
        The rationale should cite specific evidence from the title and dataset
        field, not restate the category definition.
        Produce one entry per project in the same order as listed.
    """).strip()
    return (
        prompt
        .replace("__DOMAIN_GUIDANCE__", _render_layer_guidance(LAYER_A_DOMAIN))
        .replace("__PURPOSE_GUIDANCE__", _render_layer_guidance(LAYER_C_PURPOSE))
        .replace("__TAG_GUIDANCE__", _render_layer_guidance(LAYER_CROSS_CUTTING_TAG))
        .replace("__ASSIGNMENT_RULES__", _render_assignment_rules())
    )


def _build_prompt(projects: list[dict]) -> str:
    return f"{_build_static_prompt()}\n\n{_build_projects_block(projects)}"


def _build_prompt_messages(projects: list[dict]) -> list[dict]:
    return [{
        "role": "user",
        "content": [
            {
                "type": "text",
                "text": _build_static_prompt(),
                "cache_control": {"type": "ephemeral"},
            },
            {
                "type": "text",
                "text": _build_projects_block(projects),
            },
        ],
    }]


def _parse_raw_json(raw: str, projects: list[dict]) -> dict:
    """Extract JSON from response, with fallback extraction."""
    text = raw.strip()

    # Strip markdown fences if present
    if "```" in text:
        m = re.search(r"```(?:json)?\s*([\s\S]+?)```", text)
        if m:
            text = m.group(1).strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{[\s\S]+\}", text)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass

    raise BatchClassificationError("Could not parse JSON from LLM response")


def _record_prompt_cache_usage(response) -> dict[str, int | None]:
    usage = getattr(response, "usage", None)
    cache_creation = getattr(usage, "cache_creation_input_tokens", None)
    cache_read = getattr(usage, "cache_read_input_tokens", None)
    LAST_PROMPT_CACHE_USAGE.clear()
    LAST_PROMPT_CACHE_USAGE.update({
        "cache_creation_input_tokens": cache_creation,
        "cache_read_input_tokens": cache_read,
    })
    # Only real counts are accumulated, so an unexpected usage shape cannot
    # make run_metadata.json unserialisable.
    if isinstance(cache_creation, int):
        RUN_STATS["cache_creation_input_tokens"] += cache_creation
    if isinstance(cache_read, int):
        RUN_STATS["cache_read_input_tokens"] += cache_read
        if cache_read:
            RUN_STATS["prompt_cache_reuse_batches"] += 1
    print(
        "  [prompt-cache] "
        f"cache_creation_input_tokens={cache_creation}; "
        f"cache_read_input_tokens={cache_read}"
    )
    return dict(LAST_PROMPT_CACHE_USAGE)


def _validate_batch_integrity(
    classifications: list[ProjectLayers],
    projects: list[dict],
) -> None:
    """Check that the LLM returned exactly the IDs we asked for.

    The prompt shows sanitised ``prompt_id`` values to the LLM, so the
    returned ``project_id`` fields are compared against those. Duplicate
    entries are dropped (first kept) by ``classify_batch`` before this check.
    """
    expected_ids = [p["prompt_id"] for p in projects]
    returned_ids = {cls.project_id for cls in classifications}
    unexpected_ids = returned_ids - set(expected_ids)
    missing_ids = [pid for pid in expected_ids if pid not in returned_ids]
    problems = []
    if unexpected_ids:
        problems.append(f"unexpected IDs: {sorted(unexpected_ids)}")
    if missing_ids:
        problems.append(f"missing IDs: {missing_ids}")
    if problems:
        raise BatchClassificationError("; ".join(problems))


def _output_config() -> dict:
    """Reasoning effort for every request this run makes."""
    return {"effort": EFFORT}


_STOPPED_EARLY_REASONS = {"max_tokens", "refusal"}


def _raise_if_stopped_early(response) -> None:
    """Reject truncated or refused output rather than salvaging part of it."""
    stop_reason = getattr(response, "stop_reason", None)
    if stop_reason in _STOPPED_EARLY_REASONS:
        raise BatchClassificationError(f"Classification stopped early: stop_reason={stop_reason}")


@lru_cache(maxsize=1)
def _batch_output_format() -> dict:
    """The structured-output format messages.parse would send for BatchLayerResult."""
    schema = TypeAdapter(BatchLayerResult).json_schema()
    return {"type": "json_schema", "schema": _require_anthropic().transform_schema(schema)}


def classify_batch(client: anthropic.Anthropic, projects: list[dict]) -> dict:
    """
    Returns dict: project_id -> classification fields.

    One request per call. It carries the schema messages.parse would send,
    but the reply is validated here, after its stop_reason: messages.parse
    validates first, so a refused or truncated reply only surfaced as a
    schema error and triggered a second paid request. API errors (rate
    limits, auth, timeouts, 5xx) propagate to classify_all's retry loop.
    """
    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        messages=_build_prompt_messages(projects),
        output_config={**_output_config(), "format": _batch_output_format()},
    )
    _record_prompt_cache_usage(response)
    _raise_if_stopped_early(response)
    # Thinking blocks precede the answer, so take the first text block.
    text = next((block.text for block in response.content or [] if block.type == "text"), None)
    if not text:
        raise BatchClassificationError("API response contained no text block")
    try:
        classifications = BatchLayerResult.model_validate_json(text).classifications
    except ValidationError as e:
        # The schema fixes the reply's shape, not the label vocabulary: map
        # near-miss labels in this reply instead of paying for another request.
        print(
            f"  [warning] Structured output failed validation "
            f"({e.error_count()} error(s)); normalising labels"
        )
        raw_dict = _normalise_classification_dict(_parse_raw_json(text, projects))
        try:
            classifications = BatchLayerResult(**raw_dict).classifications
        except (ValidationError, TypeError) as e2:
            raise BatchClassificationError(f"Pydantic validation failed: {e2}") from e2

    # Deduplicate: keep first occurrence of each project_id
    seen_ids: set[str] = set()
    deduped: list[ProjectLayers] = []
    for cls in classifications:
        if cls.project_id not in seen_ids:
            seen_ids.add(cls.project_id)
            deduped.append(cls)
    if len(deduped) < len(classifications):
        n_dropped = len(classifications) - len(deduped)
        print(f"  [info] Dropped {n_dropped} duplicate classification(s) from LLM response")
    classifications = deduped

    _validate_batch_integrity(classifications, projects)
    prompt_to_actual = {p["prompt_id"]: p["id"] for p in projects}

    # Build output dict
    out = {}
    for cls in classifications:
        actual_id = prompt_to_actual[cls.project_id]
        out[actual_id] = {
            "substantive_domains": cls.substantive_domains,
            "analytical_purpose":  cls.analytical_purpose,
            "cross_cutting_tags":  cls.cross_cutting_tags,
            "rationale":           cls.rationale,
        }

    return out


def classify_all(df: pd.DataFrame, client: anthropic.Anthropic) -> pd.DataFrame:
    """Classify all projects, using cache to skip already-classified ones."""
    cache = load_cache(CACHE_FILE)
    valid_ids = set(df["Record ID"].astype(str))
    cache = {k: v for k, v in cache.items() if k in valid_ids}

    to_classify = []
    stale_count = 0
    for _, row in df.iterrows():
        record_id = str(row["Record ID"])
        prompt_title = _sanitise_prompt_text(row["Title"])
        prompt_datasets = _summarise_datasets(row.get("Datasets Used", ""))
        fingerprint = _classification_fingerprint(prompt_title, prompt_datasets)
        cached = cache.get(record_id)
        if cached is not None and cached.get("fingerprint") == fingerprint:
            continue
        if cached is not None:
            stale_count += 1
        to_classify.append({
            "id": record_id,
            "title": row["Title"],
            "prompt_title": prompt_title,
            "prompt_datasets": prompt_datasets,
            "fingerprint": fingerprint,
        })

    RUN_STATS["seed_cache_entries"] = len(cache)
    print(
        f"[llm] {len(df) - len(to_classify):,} projects cached; "
        f"{len(to_classify):,} to classify"
        + (
            f" (including {stale_count} stale cache entries whose register "
            f"content changed)"
            if stale_count
            else ""
        )
    )

    if to_classify:
        failed_batches = []
        n_batches = (len(to_classify) - 1) // BATCH_SIZE + 1
        for i in range(0, len(to_classify), BATCH_SIZE):
            batch = to_classify[i: i + BATCH_SIZE]
            batch = [
                {
                    **project,
                    "prompt_id": project["id"],
                }
                for project in batch
            ]
            batch_num = i // BATCH_SIZE + 1
            print(f"  Batch {batch_num}/{n_batches} ({len(batch)} projects)...")

            for attempt in range(1, MAX_RETRIES + 1):
                try:
                    results = classify_batch(client, batch)
                    for project in batch:
                        entry = results.get(project["id"])
                        if entry is not None:
                            entry["fingerprint"] = project["fingerprint"]
                    cache.update(results)
                    save_cache(cache, CACHE_FILE)
                    RUN_STATS["api_batch_sizes"].append(len(batch))
                    RUN_STATS["fresh_api_classifications"] += len(results)
                    break
                except Exception as e:
                    if attempt < MAX_RETRIES:
                        wait = 2 ** attempt
                        print(f"  [retry] Attempt {attempt}/{MAX_RETRIES} failed ({e}); "
                              f"retrying in {wait}s...")
                        time.sleep(wait)
                    else:
                        print(f"  [error] Batch {batch_num} failed after {MAX_RETRIES} "
                              f"attempts: {e}")
                        failed_batches.append(batch_num)

            time.sleep(0.5)

        if failed_batches:
            n_failed = len(failed_batches)
            raise RuntimeError(
                f"{n_failed} batch(es) failed after {MAX_RETRIES} retries each "
                f"(batches: {failed_batches}). Successfully classified batches "
                f"have been cached — re-run to retry only the failed ones."
            )

    # Attach to DataFrame
    df = df.copy()

    def _get(record_id, key, default):
        entry = cache.get(str(record_id))
        if isinstance(entry, dict):
            return entry.get(key, default)
        return default

    df["substantive_domains"] = df["Record ID"].apply(
        lambda record_id: _get(record_id, "substantive_domains", [UNCLEAR_DOMAIN_LABEL])
    )
    df["analytical_purpose"] = df["Record ID"].apply(
        lambda record_id: _get(record_id, "analytical_purpose", [UNCLEAR_PURPOSE_LABEL])
    )
    df["cross_cutting_tags"] = df["Record ID"].apply(
        lambda record_id: _get(record_id, "cross_cutting_tags", [])
    )
    df["rationale"] = df["Record ID"].apply(
        lambda record_id: _get(record_id, "rationale", RATIONALE_PLACEHOLDER)
    )
    # Preserve the existing primary-domain summary convention.
    df["primary_domain"] = df["substantive_domains"].apply(
        lambda x: x[0] if x else UNCLEAR_DOMAIN_LABEL
    )

    return df


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------

def analyse_layers(df: pd.DataFrame) -> dict:
    """Compute frequency tables for the active LLM outputs."""
    # Use Record ID as the unique identifier (handles duplicate Project IDs
    # that were disambiguated by title in load_data).
    rid = "Record ID"

    # ---- Layer A: domains (exploded, multiple per project) ----
    df_a = df.explode("substantive_domains").rename(columns={"substantive_domains": "domain"})
    by_year_a = (
        df_a.groupby(["Year", "domain"])[rid].count()
        .reset_index().rename(columns={rid: "count"})
    )
    total_a = df.groupby("Year")[rid].count().rename("total")
    by_year_a = by_year_a.merge(total_a, on="Year")
    # NB: multi-label — percentages can sum above 100% across domains in a year
    by_year_a["pct_of_projects"] = (by_year_a["count"] / by_year_a["total"] * 100).round(1)

    totals_a = (
        df_a.groupby("domain")[rid].count()
        .reset_index().rename(columns={rid: "count"})
        .sort_values("count", ascending=False)
    )

    # ---- Layer C: purpose (exploded, 1-2 per project) ----
    df_c = df.explode("analytical_purpose").rename(columns={"analytical_purpose": "purpose"})
    by_year_c = (
        df_c.groupby(["Year", "purpose"])[rid].count()
        .reset_index().rename(columns={rid: "count"})
    )
    by_year_c = by_year_c.merge(total_a, on="Year")
    # NB: multi-label — percentages can sum above 100% across purposes in a year
    by_year_c["pct_of_projects"] = (by_year_c["count"] / by_year_c["total"] * 100).round(1)

    totals_c = (
        df_c.groupby("purpose")[rid].count()
        .reset_index().rename(columns={rid: "count"})
        .sort_values("count", ascending=False)
    )

    # ---- Cross-tabulations (multi-label: one count per assigned domain, all
    # domains shown — Layer A is non-hierarchical, so there is no "primary"
    # domain to key on) ----
    # reset_index after explode: duplicate index labels make pd.crosstab raise on newer pandas
    df_dom = df.explode("substantive_domains").rename(columns={"substantive_domains": "domain"})
    df_dom = df_dom[df_dom["domain"].notna()].reset_index(drop=True)

    # Domain × analytical purpose (both multi-label, exploded)
    df_dp = df_dom.explode("analytical_purpose").rename(
        columns={"analytical_purpose": "purpose"}
    ).reset_index(drop=True)
    cross_domain_purpose = pd.crosstab(df_dp["domain"], df_dp["purpose"])

    return {
        "by_year_a":            by_year_a,
        "totals_a":             totals_a,
        "by_year_c":            by_year_c,
        "totals_c":             totals_c,
        "cross_domain_purpose": cross_domain_purpose,
    }


# ---------------------------------------------------------------------------
# Quick print
# ---------------------------------------------------------------------------

def print_quick_stats(trends: dict):
    print("\n=== Layer A — Substantive Domain Totals ===")
    print(trends["totals_a"].to_string(index=False))

    print("\n=== Layer C — Analytical Purpose Totals ===")
    print(trends["totals_c"].to_string(index=False))

    print("\n=== Cross-tab: Substantive Domain × Analytical Purpose ===")
    print(trends["cross_domain_purpose"].to_string())


# ---------------------------------------------------------------------------
# Narrative summary
# ---------------------------------------------------------------------------

def generate_narrative(
    client: anthropic.Anthropic,
    trends: dict,
    n_projects: int,
) -> str:
    a_str = trends["totals_a"].to_string(index=False)
    c_str = trends["totals_c"].to_string(index=False)
    cross_purpose_str = trends["cross_domain_purpose"].to_string()

    year_a_pivot = (
        trends["by_year_a"]
        .pivot(index="Year", columns="domain", values="pct_of_projects")
        .fillna(0).round(1)
    ).to_string()

    year_c_pivot = (
        trends["by_year_c"]
        .pivot(index="Year", columns="purpose", values="pct_of_projects")
        .fillna(0).round(1)
    ).to_string()

    prompt = textwrap.dedent(f"""
        You are a research policy analyst. Below are statistics from an LLM
        classification of {n_projects:,} DEA-accredited research projects in the UK.

        LAYER A — SUBSTANTIVE DOMAIN TOTALS:
        {a_str}

        LAYER A — DOMAIN % BY YEAR (% of projects mentioning each domain; multi-domain
        projects are counted once per domain, so columns may sum above 100%):
        {year_a_pivot}

        LAYER C — ANALYTICAL PURPOSE TOTALS:
        {c_str}

        LAYER C — PURPOSE % BY YEAR (projects may have 1–2 purposes, so columns
        may sum above 100%):
        {year_c_pivot}

        SUBSTANTIVE DOMAIN × ANALYTICAL PURPOSE CROSS-TAB (multi-label):
        {cross_purpose_str}

        Write a concise analytical summary (5–7 paragraphs) covering:
        1. The dominant substantive domains and how the research landscape has evolved
        2. The main analytical purposes and which are growing or declining
        3. Interesting combinations revealed by the cross-tabs (e.g. which domains favour
           policy evaluation?)
        4. Domains or purposes with notably low or declining share — flag these as
           under-represented areas visible in the data (do not speculate about why)

        Write in a professional policy-briefing style, suitable for a senior civil servant audience.
        STRICT RULES:
        • Cite exact numbers and percentages from the tables above — do not round, smooth,
          or invent ranges.
        • Only describe patterns that are directly visible in the tables. Do not speculate
          about causes, motivations, or external factors (e.g. "reflecting the post-pandemic
          equity agenda").
        • Do not editorialize or make recommendations. The summary should be a factual
          description of what the data shows, not an interpretation of what it means.
    """).strip()

    response = client.messages.create(
        model=MODEL,
        max_tokens=2000,
        messages=[{"role": "user", "content": prompt}],
        output_config=_output_config(),
    )
    if not response.content or not hasattr(response.content[0], "text"):
        raise RuntimeError("Narrative generation failed: API returned empty or non-text response")
    return response.content[0].text.strip()


# ---------------------------------------------------------------------------
# Save outputs
# ---------------------------------------------------------------------------

def _build_inspection_csv(df: pd.DataFrame) -> pd.DataFrame:
    """Build a spreadsheet-friendly CSV with one boolean column per domain/purpose/tag."""
    out = df[["Project ID", "Record ID", "Title", "Datasets Used",
              "Accreditation Date", "Year"]].copy()

    # Layer A — one boolean column per domain
    for domain in DOMAINS:
        col = f"domain: {domain}"
        out[col] = df["substantive_domains"].apply(
            lambda x: 1 if isinstance(x, list) and domain in x else 0
        )
    out["primary_domain"] = df["primary_domain"]

    # Layer C — one boolean column per purpose
    for purpose in PURPOSES:
        col = f"purpose: {purpose}"
        out[col] = df["analytical_purpose"].apply(
            lambda x: 1 if isinstance(x, list) and purpose in x else 0
        )

    # Cross-cutting tags — one boolean column per tag
    tag_values = df["cross_cutting_tags"] if "cross_cutting_tags" in df else pd.Series([[]] * len(df), index=df.index)
    for tag in CROSS_CUTTING_TAGS:
        col = f"tag: {tag}"
        out[col] = tag_values.apply(
            lambda x: 1 if isinstance(x, list) and tag in x else 0
        )

    out["rationale"] = df["rationale"] if "rationale" in df else RATIONALE_PLACEHOLDER

    return out


def save_outputs(df: pd.DataFrame, trends: dict, narrative: str, output_dir: str):
    os.makedirs(output_dir, exist_ok=True)

    # Flat CSV — lists as semicolon-separated strings
    df_out = df.copy()
    df_out["substantive_domains"] = df_out["substantive_domains"].apply(
        lambda x: "; ".join(x) if isinstance(x, list) else str(x)
    )
    df_out["analytical_purpose"] = df_out["analytical_purpose"].apply(
        lambda x: "; ".join(x) if isinstance(x, list) else str(x)
    )
    if "cross_cutting_tags" not in df_out:
        df_out["cross_cutting_tags"] = [[] for _ in range(len(df_out))]
    df_out["cross_cutting_tags"] = df_out["cross_cutting_tags"].apply(
        lambda x: "; ".join(x) if isinstance(x, list) else str(x)
    )
    if "rationale" not in df_out:
        df_out["rationale"] = RATIONALE_PLACEHOLDER
    df_out.to_csv(
        os.path.join(output_dir, "layer_classifications.csv"),
        index=False, encoding="utf-8-sig",
    )

    # Inspection-friendly CSV with boolean columns
    df_inspect = _build_inspection_csv(df)
    df_inspect.to_csv(
        os.path.join(output_dir, "all_projects_classified.csv"),
        index=False, encoding="utf-8-sig",
    )

    trends["by_year_a"].to_csv(
        os.path.join(output_dir, "layer_a_by_year.csv"), index=False, encoding="utf-8-sig"
    )
    trends["by_year_c"].to_csv(
        os.path.join(output_dir, "layer_c_by_year.csv"), index=False, encoding="utf-8-sig"
    )
    trends["totals_a"].to_csv(
        os.path.join(output_dir, "layer_a_totals.csv"), index=False, encoding="utf-8-sig"
    )
    trends["totals_c"].to_csv(
        os.path.join(output_dir, "layer_c_totals.csv"), index=False, encoding="utf-8-sig"
    )
    trends["cross_domain_purpose"].to_csv(
        os.path.join(output_dir, "cross_domain_purpose.csv"), encoding="utf-8-sig"
    )

    with open(os.path.join(output_dir, "layer_summary.txt"), "w", encoding="utf-8") as f:
        f.write(narrative)

    print(f"\n[output] Files saved to {output_dir}/")
    for name in [
        "all_projects_classified.csv",
        "layer_classifications.csv",
        "layer_a_by_year.csv", "layer_c_by_year.csv",
        "layer_a_totals.csv", "layer_c_totals.csv",
        "cross_domain_purpose.csv", "layer_summary.txt",
    ]:
        print(f"  - {name}")


def _relative_to_project(path) -> str:
    """Project-relative POSIX path, so the record is not machine-specific."""
    try:
        return os.path.relpath(str(path), PROJECT_ROOT).replace(os.sep, "/")
    except ValueError:  # different drive on Windows
        return str(path)


def _taxonomy_version() -> str:
    """Dictionary version the prompt was built from, as the project writes it.

    Read from the dictionary rather than mirrored from PROMPT_VERSION, so a
    dictionary bumped without a matching prompt version shows up in the record
    instead of being papered over.
    """
    try:
        version = _load_taxonomy_dictionary().get("metadata", {}).get("dictionary_version")
    except Exception:  # the dictionary is validated elsewhere; never block the record
        version = None
    return f"dict-{version}" if version else PROMPT_VERSION


def static_prompt_sha256() -> str:
    """SHA-256 of the rendered static prompt (instructions and taxonomy).

    Recorded with every run so a change to the prompt or the dictionary it is
    built from is visible even when no version number was bumped.
    """
    return hashlib.sha256(_build_static_prompt().encode("utf-8")).hexdigest()


def write_run_metadata(
    output_dir: str,
    *,
    n_projects: int,
    final_cache_entries: int,
    run_type: str | None = None,
    seed_classification_csv: str | None = None,
) -> str:
    """Record what produced this run's classifications, beside its outputs.

    Written by the run itself so model, effort and prompt version are never
    reconstructed by hand afterwards. Fields the run cannot observe are
    omitted rather than guessed; a caller that knows them (the refresh
    pipeline) passes them in.
    """
    batch_sizes = list(RUN_STATS["api_batch_sizes"])
    metadata = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "model": MODEL,
        "effort": EFFORT,
        "prompt_version": PROMPT_VERSION,
        "taxonomy_version": _taxonomy_version(),
        "prompt_sha256": static_prompt_sha256(),
        "cache_schema_version": CACHE_SCHEMA_VERSION,
        "n_projects": n_projects,
        "seed_cache_entries": RUN_STATS["seed_cache_entries"],
        "fresh_api_classifications": RUN_STATS["fresh_api_classifications"],
        "api_batches": len(batch_sizes),
        "api_batch_sizes": batch_sizes,
        "final_cache_entries": final_cache_entries,
        "output_dir": _relative_to_project(output_dir),
        "prompt_cache_observed": {
            "cache_creation_input_tokens": RUN_STATS["cache_creation_input_tokens"],
            "cache_read_input_tokens": RUN_STATS["cache_read_input_tokens"],
            "reuse_batches": RUN_STATS["prompt_cache_reuse_batches"],
        },
        "usage_note": (
            "Prompt-cache token counts are summed from the responses this run "
            "observed. Complete per-response input/output token usage is not "
            "persisted, so no total token count or cost is asserted here."
        ),
    }
    if RUN_STATS["source_register"]:
        metadata["source_register"] = RUN_STATS["source_register"]
    sdk_version = getattr(anthropic, "__version__", None) if anthropic is not None else None
    if sdk_version:
        metadata["anthropic_sdk_version"] = sdk_version
    if run_type:
        metadata["run_type"] = run_type
    if seed_classification_csv:
        metadata["seed_classification_csv"] = _relative_to_project(seed_classification_csv)

    path = os.path.join(output_dir, "run_metadata.json")
    os.makedirs(output_dir, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(metadata, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    print(f"[run-metadata] model={MODEL} effort={EFFORT} -> {path}")
    return path


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="DEA LLM thematic analysis")
    parser.add_argument(
        "--model",
        default=MODEL,
        help="Anthropic model ID to use for classification and narrative generation",
    )
    parser.add_argument(
        "--effort",
        default=EFFORT,
        choices=["low", "medium", "high", "xhigh", "max"],
        help=(
            "Reasoning effort sent with every request (default: %(default)s, "
            "which matches the API default for this model). Changing it "
            "invalidates the classification cache."
        ),
    )
    parser.add_argument(
        "--output-dir",
        default=OUTPUT_DIR,
        help="Directory to write outputs and cache into",
    )
    parser.add_argument(
        "--record-ids-csv",
        default=None,
        help="Optional CSV containing a 'Record ID' column to restrict the run to a fixed subset",
    )
    parser.add_argument(
        "--run-type",
        default=None,
        help="Optional label recorded in run_metadata.json (e.g. incremental_register_refresh)",
    )
    parser.add_argument(
        "--seed-classification-csv",
        default=None,
        help="Optional path recorded in run_metadata.json as the cache seed source",
    )
    parser.add_argument(
        "--skip-narrative",
        action="store_true",
        help="Skip the narrative summary call and save an empty layer_summary.txt",
    )
    args = parser.parse_args()

    MODEL = args.model
    EFFORT = args.effort
    OUTPUT_DIR = args.output_dir
    CACHE_FILE = os.path.join(OUTPUT_DIR, "llm_layer_cache.json")

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise EnvironmentError(
            "ANTHROPIC_API_KEY environment variable not set.\n"
            "Set it with:  set ANTHROPIC_API_KEY=sk-ant-..."
        )

    client = _require_anthropic().Anthropic(api_key=api_key)
    print(f"[config] model={MODEL} effort={EFFORT} prompt_version={PROMPT_VERSION}")

    # Load data
    df = load_data()
    if args.record_ids_csv:
        df = filter_to_record_ids(df, args.record_ids_csv)
    print(f"[data] {len(df):,} DEA projects, {df['Year'].min()}-{df['Year'].max()}")

    # Classify
    df_classified = classify_all(df, client)

    # Analyse
    print("\n[analysis] Computing layer frequency tables...")
    trends = analyse_layers(df_classified)
    print_quick_stats(trends)

    # Narrative
    if args.skip_narrative:
        narrative = ""
        print("\n[llm] Skipping narrative summary (--skip-narrative)")
    else:
        print("\n[llm] Generating narrative summary...")
        narrative = generate_narrative(client, trends, n_projects=len(df_classified))
        print("\n--- NARRATIVE SUMMARY ---")
        print(narrative)

    # Save
    save_outputs(df_classified, trends, narrative, OUTPUT_DIR)
    write_run_metadata(
        OUTPUT_DIR,
        n_projects=len(df_classified),
        final_cache_entries=len(load_cache(CACHE_FILE)),
        run_type=args.run_type,
        seed_classification_csv=args.seed_classification_csv,
    )
    print("\n[done]")
