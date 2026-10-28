"""
golden_validator.py — live answer validation for the Returns Routing agent.

Pattern A: compare the agent's LIVE answer against a per-category GOLDEN set
using the UiPath SDK evaluators, then threshold the score into `outputOk`.
Falls back to a deterministic check when there is no golden entry for the query.

Flow:  query, agent_output, category
         -> GOLDEN[category]            (Level-1: route by agent-declared category)
         -> best_match(query)           (Level-2: match the question within that set)
             - hit  -> JsonSimilarity (exact) / Gemini (semantic) / LLMJudgeOutput
                       -> score >= threshold -> outputOk
             - miss -> fallback_validate(output) -> outputOk

Signatures verified against the installed `uipath` SDK (uipath.eval.evaluators.*).
Call `validate_sync(query, agent_output, category)` from the Maestro coded step.
"""

from __future__ import annotations

import asyncio
import difflib
import json
import os
import re
from pathlib import Path
from typing import Any, Optional

from uipath.eval.evaluators.json_similarity_evaluator import (
    JsonSimilarityEvaluator,
    JsonSimilarityEvaluatorConfig,
    JsonSimilarityJustification,
)
from uipath.eval.evaluators.llm_as_judge_evaluator import LLMJudgeJustification
from uipath.eval.evaluators.llm_judge_output_evaluator import (
    LLMJudgeOutputEvaluator,
    LLMJudgeOutputEvaluatorConfig,
)
from uipath.eval.evaluators.output_evaluator import OutputEvaluationCriteria
from uipath.eval.models.models import ScoreType, WorkloadExecution

# ---------------------------------------------------------------------------
# 1. GOLDEN SETS — loaded from an EXTERNAL JSON file (data, not code), so adding
#    an eval set or tuning a threshold is a file edit, never a code change.
#
#    Prod home: a UiPath Storage Bucket. At component startup, download the
#    bucket's golden_sets.json to a local path and point GOLDEN_SETS_PATH at it
#    (see `fetch_from_bucket`). If that env var is unset, it falls back to the
#    golden_sets.json shipped next to this module.
#
#    JSON shape:
#      { "match_min": 0.55,
#        "default_config": {evaluator, threshold, target_key},
#        "categories": { "<cat>": { "config": {...},
#                                   "entries": [ {"q": ..., "expected": ...} ] } } }
#    `expected` may be a str (prose) or an object (structured).
# ---------------------------------------------------------------------------
GOLDEN_SETS_PATH = os.environ.get(
    "GOLDEN_SETS_PATH", str(Path(__file__).with_name("golden_sets.json"))
)

GOLDEN: dict[str, list[dict[str, Any]]] = {}
CATEGORY_CONFIG: dict[str, dict[str, Any]] = {}
DEFAULT_CONFIG: dict[str, Any] = {"evaluator": "llm", "threshold": 0.75, "target_key": "*"}
MATCH_MIN: float = 0.55  # min question-similarity (Level-2) to accept a golden entry


def load_golden(path: str = GOLDEN_SETS_PATH) -> None:
    """(Re)load golden sets + config from the JSON file into the module globals.
    Runs once at import; call again to hot-reload after the bucket file changes.
    """
    global GOLDEN, CATEGORY_CONFIG, DEFAULT_CONFIG, MATCH_MIN
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    DEFAULT_CONFIG = data.get("default_config", DEFAULT_CONFIG)
    MATCH_MIN = float(data.get("match_min", MATCH_MIN))

    golden: dict[str, list[dict[str, Any]]] = {}
    config: dict[str, dict[str, Any]] = {}
    for cat, block in data.get("categories", {}).items():
        golden[cat] = block.get("entries", [])
        if "config" in block:
            config[cat] = block["config"]
    GOLDEN, CATEGORY_CONFIG = golden, config


def fetch_from_bucket(bucket: str, blob: str, dest: str = GOLDEN_SETS_PATH) -> None:
    """OPTIONAL prod helper: pull golden_sets.json from a UiPath Storage Bucket to
    `dest`, then reload. Call at component startup. Kept inert here so offline
    tests need no Orchestrator connection — wire the body at deploy time:

        from uipath import UiPath
        sdk = UiPath()
        sdk.buckets.download(bucket_key=bucket, blob_file_path=blob,
                             destination_path=dest)
        load_golden(dest)
    """
    raise NotImplementedError("Wire to the uipath SDK buckets.download at deploy time.")


# Load at import so GOLDEN / CATEGORY_CONFIG are ready for the Maestro step.
load_golden()


# ---------------------------------------------------------------------------
# 3. LEVEL-2 — match the live query to the closest golden question in its set.
#    difflib is a baseline; for production swap `_similarity` for an embedding
#    cosine (better recall on paraphrased questions).
# ---------------------------------------------------------------------------
def _similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a.lower().strip(), b.lower().strip()).ratio()


def match_entry(query: str, entries: list[dict[str, Any]]) -> tuple[Optional[dict], float]:
    best, best_score = None, 0.0
    for e in entries:
        s = _similarity(query, e["q"])
        if s > best_score:
            best, best_score = e, s
    return best, best_score


# ---------------------------------------------------------------------------
# 4. Build the evaluator for a category.
# ---------------------------------------------------------------------------
def _build_evaluator(cfg: dict[str, Any]):
    # The evaluator classes are pydantic models; they need id + the three type
    # fields + the config (passed via its alias `evaluatorConfig`).
    if cfg["evaluator"] == "json":
        return JsonSimilarityEvaluator(
            id="json-similarity",
            evaluatorConfig=JsonSimilarityEvaluatorConfig(
                target_output_key=cfg.get("target_key", "*")
            ),
            config_type=JsonSimilarityEvaluatorConfig,
            evaluation_criteria_type=OutputEvaluationCriteria,
            justification_type=JsonSimilarityJustification,
        )
    return LLMJudgeOutputEvaluator(
        id="llm-judge-output",
        evaluatorConfig=LLMJudgeOutputEvaluatorConfig(
            temperature=0.0, target_output_key=cfg.get("target_key", "*")
        ),
        config_type=LLMJudgeOutputEvaluatorConfig,
        evaluation_criteria_type=OutputEvaluationCriteria,
        justification_type=LLMJudgeJustification,
    )


# ---------------------------------------------------------------------------
# 5. Run one evaluator: (live output, golden expected) -> score in 0..100.
# ---------------------------------------------------------------------------
async def _score(evaluator, query: str, actual: Any, expected: Any) -> tuple[Optional[float], str]:
    workload = WorkloadExecution(
        agent_input={"user_query": query},
        workload_output=actual,  # str or dict
        workload_trace=[],       # not needed for output comparison
    )
    criteria = OutputEvaluationCriteria(expected_output=expected)
    result = await evaluator.validate_and_evaluate_criteria(workload, criteria)

    if result.score_type == ScoreType.ERROR:
        return None, f"evaluator-error: {result.details}"
    if result.score_type == ScoreType.BOOLEAN:
        return (1.0 if result.score else 0.0), "boolean"
    score = float(result.score)
    if score > 1.0:  # guard: normalise if a future SDK returns 0..100
        score /= 100.0
    return score, "numeric"  # 0..1


# ---------------------------------------------------------------------------
# 5b. GEMINI semantic evaluator — meaning-based score (0..1) via Google Gemini.
#     Use this for prose categories (e.g. retrieval) where JsonSimilarity's
#     character-level diff is too literal and punishes correct paraphrases.
#
#     Runs ON the MCP server itself: it reuses the server's existing Gemini
#     setup (the same GOOGLE_API_KEY the server already uses for embeddings), so
#     it needs NO UiPath LLM gateway / Orchestrator token — unlike the "llm"
#     (LLMJudgeOutput) evaluator, which cannot reach the gateway from here.
#
#     Config name is "llmjudge" (Gemini is the backend, but the eval is named
#     for what it does — an LLM judge — not the provider):
#         { "evaluator": "llmjudge", "threshold": 0.75 }   (no target_key)
#     Env:     GEMINI_API_KEY or GOOGLE_API_KEY  (key, already in the server .env)
#              GEMINI_MODEL                       (default: models/gemini-2.5-flash;
#                                                   override per environment)
#     A Gemini outage here fails CLOSED (outputOk=False), not to the fallback.
# ---------------------------------------------------------------------------
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "models/gemini-2.5-flash")

_GEMINI_PROMPT = (
    "You are grading whether an AI agent's ANSWER matches the EXPECTED (golden) "
    "answer in MEANING.\n"
    "Return ONLY a JSON object: "
    '{{"score": <integer 0-100>, "reason": "<one short sentence>"}}.\n'
    "100 = same meaning / same key facts (API names, status codes, values). "
    "0 = unrelated or contradictory.\n"
    "Tolerate differences in wording, length, order and synonyms; judge whether "
    "the key facts match (the API name, the status code, the value), not the "
    "phrasing.\n\n"
    "QUESTION:\n{query}\n\n"
    "EXPECTED (golden):\n{expected}\n\n"
    "AGENT ANSWER:\n{actual}\n"
)


def _as_text(v: Any) -> str:
    """Flatten str/dict/other into text for the prompt."""
    return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)


def _gemini_call(prompt: str) -> str:
    """Blocking Gemini generate call — run inside a thread from the async path.
    Works with whichever Gemini SDK the MCP server ships: the new unified
    google-genai first, else the older google-generativeai."""
    try:
        from google import genai  # new unified SDK (google-genai)

        client = genai.Client(api_key=GEMINI_API_KEY)
        resp = client.models.generate_content(model=GEMINI_MODEL, contents=prompt)
        return getattr(resp, "text", "") or ""
    except ImportError:
        import google.generativeai as genai  # legacy SDK (google-generativeai)

        genai.configure(api_key=GEMINI_API_KEY)
        model = genai.GenerativeModel(GEMINI_MODEL)
        resp = model.generate_content(prompt)
        return getattr(resp, "text", "") or ""


async def _gemini_score(query: str, actual: Any, expected: Any) -> tuple[float, str]:
    """Ask Gemini for a 0..1 semantic-similarity score. Raises on any failure so
    validate() falls back to the deterministic check (fail-safe)."""
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY / GOOGLE_API_KEY not set on this server")
    prompt = _GEMINI_PROMPT.format(
        query=query, expected=_as_text(expected), actual=_as_text(actual)
    )
    raw = await asyncio.to_thread(_gemini_call, prompt)
    m = re.search(r"\{.*\}", raw, re.S)  # tolerate ```json fences / stray text
    if not m:
        raise ValueError(f"Gemini returned no JSON object: {raw[:200]!r}")
    data = json.loads(m.group(0))
    score = float(data.get("score", 0))
    if score > 1.0:  # model returns 0..100 -> normalise to 0..1
        score /= 100.0
    return max(0.0, min(1.0, score)), "numeric"  # 0..1


# ---------------------------------------------------------------------------
# 6. FALLBACK — deterministic check used when there is no golden entry to
#    compare against (unknown category, or no close question match).
# ---------------------------------------------------------------------------
_BAD = re.compile(
    r"out of scope|not available|unavailable|couldn.?t|could not|cannot|can.?t|"
    r"no tool|not able to|do(n'?t| not) have access|no relevant|error occurred|"
    r"something went wrong|not sure|what would you like|how can i (help|assist)|"
    r"here to (help|assist)|message came through|didn.?t receive|no question|empty message",
    re.I,
)


def fallback_validate(output: Any) -> bool:
    text = output if isinstance(output, str) else str(output)
    return bool(text) and len(text.strip()) >= 25 and not _BAD.search(text)


# ---------------------------------------------------------------------------
# 7. MAIN — route -> match -> evaluate -> threshold -> outputOk.
#    Returns a dict so the Maestro step can set outputOk and log the rest.
# ---------------------------------------------------------------------------
async def validate(query: str, agent_output: Any, category: str) -> dict[str, Any]:
    entries = GOLDEN.get(category)

    # Level-1 miss: unknown / undeclared category -> fallback
    if not entries:
        return {
            "outputOk": fallback_validate(agent_output),
            "method": "fallback:no-category",
            "category": category,
            "score": None,
            "matched_question": None,
        }

    # Level-2: match the query to a golden entry
    entry, match_score = match_entry(query, entries)
    if entry is None or match_score < MATCH_MIN:
        return {
            "outputOk": fallback_validate(agent_output),
            "method": "fallback:no-match",
            "category": category,
            "score": None,
            "matched_question": None,
            "match_score": round(match_score, 3),
        }

    # Golden comparison via the configured evaluator
    cfg = CATEGORY_CONFIG.get(category, DEFAULT_CONFIG)
    try:
        if cfg.get("evaluator") == "llmjudge":
            # semantic LLM judge, runs on this server via Gemini (no UiPath gateway)
            score, kind = await _gemini_score(query, agent_output, entry["expected"])
        else:
            # "json" (deterministic) or "llm" (UiPath LLM judge)
            evaluator = _build_evaluator(cfg)
            score, kind = await _score(evaluator, query, agent_output, entry["expected"])
    except Exception as e:  # evaluator failure
        # llmjudge categories FAIL CLOSED: a judge outage must not let an
        # unverified answer through, so outputOk is forced False (not fallback).
        if cfg.get("evaluator") == "llmjudge":
            return {
                "outputOk": False,
                "method": f"fail-closed:llmjudge-unavailable:{e}",
                "category": category,
                "score": None,
                "matched_question": entry["q"],
            }
        # json / llm: fail safe to the deterministic fallback (unchanged).
        return {
            "outputOk": fallback_validate(agent_output),
            "method": f"fallback:evaluator-exception:{e}",
            "category": category,
            "score": None,
            "matched_question": entry["q"],
        }

    if score is None:  # evaluator returned an ERROR result
        return {
            "outputOk": fallback_validate(agent_output),
            "method": "fallback:evaluator-error",
            "category": category,
            "score": None,
            "matched_question": entry["q"],
        }

    return {
        "outputOk": score >= cfg["threshold"],
        "method": f"{cfg['evaluator']}:{kind}",
        "category": category,
        "score": round(score, 3),
        "threshold": cfg["threshold"],
        "matched_question": entry["q"],
        "match_score": round(match_score, 3),
    }


def validate_sync(query: str, agent_output: Any, category: str) -> dict[str, Any]:
    """Synchronous wrapper for the Maestro coded step."""
    return asyncio.run(validate(query, agent_output, category))


# ---------------------------------------------------------------------------
# Demo — JsonSimilarity ("json") runs offline; "llmjudge" needs GOOGLE_API_KEY
# on this server; "llm" needs the UiPath LLM gateway (unavailable here).
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print("PASS case:",
          validate_sync("What is the numeric status code for Shipped?",
                        "The status code for Shipped is 3700.", "status"))
    print("FAIL case:",
          validate_sync("What is the numeric status code for Shipped?",
                        "I'm not sure, please contact support.", "status"))
    print("NO-CATEGORY -> fallback:",
          validate_sync("Random question", "A reasonably long substantive answer about OMS.", "unknown_cat"))
