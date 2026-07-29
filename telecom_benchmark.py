#!/usr/bin/env python3
"""
Telecom chatbot benchmark application.

Implements BMAD benchmark strategies:
1) Baseline large model + long prompt
2) Tiered routing (small model for simple intents, large fallback for complex)
3) Large model + short prompt + caching

Outputs:
- Console comparison tables
- Detailed CSV run log for analysis
"""

from __future__ import annotations

import argparse
import csv
import os
import random
import statistics
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

try:
    from dotenv import load_dotenv
    load_dotenv()  # Load .env file
except ImportError:
    print("⚠️  python-dotenv not installed. Skipping .env file loading.")

try:
    import openai
    import tiktoken
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False


# -----------------------------
# Localization (EN/FR)
# -----------------------------

I18N: Dict[str, Dict[str, str]] = {
    "en": {
        "app_title": "Telecom Chatbot BMAD Benchmark",
        "running": "Running benchmark...",
        "done": "Benchmark completed.",
        "strategy": "Strategy",
        "question": "Question",
        "latency_ms": "Latency (ms)",
        "prompt_tokens": "Prompt Tokens",
        "completion_tokens": "Completion Tokens",
        "cost": "Approx Cost (USD)",
        "pass_rate": "Pass Rate",
        "pass_fail": "Pass/Fail",
        "cache_hit_rate": "Cache Hit Rate",
        "p50": "p50 Latency (ms)",
        "p95": "p95 Latency (ms)",
        "avg_cost": "Avg Cost",
        "avg_prompt_tokens": "Avg Prompt Tokens",
        "rows_written": "Detailed rows written",
        "summary_header": "Benchmark Results Summary",
        "decision_hint": "Use summary + quality guardrails to decide go/no-go.",
        "language_error": "Unsupported language. Use 'en' or 'fr'.",
    },
    "fr": {
        "app_title": "Benchmark BMAD du chatbot telecom",
        "running": "Execution du benchmark...",
        "done": "Benchmark termine.",
        "strategy": "Strategie",
        "question": "Question",
        "latency_ms": "Latence (ms)",
        "prompt_tokens": "Jetons prompt",
        "completion_tokens": "Jetons completion",
        "cost": "Cout approx (USD)",
        "pass_rate": "Taux de reussite",
        "pass_fail": "Reussi/Echec",
        "cache_hit_rate": "Taux de cache hit",
        "p50": "Latence p50 (ms)",
        "p95": "Latence p95 (ms)",
        "avg_cost": "Cout moyen",
        "avg_prompt_tokens": "Jetons prompt moyens",
        "rows_written": "Lignes detaillees ecrites",
        "summary_header": "Resume des resultats du benchmark",
        "decision_hint": "Utilisez le resume + les garde-fous qualite pour decider go/no-go.",
        "language_error": "Langue non supportee. Utilisez 'en' ou 'fr'.",
    },
}


def tr(lang: str, key: str) -> str:
    return I18N[lang][key]


# -----------------------------
# Benchmark Data Model
# -----------------------------

@dataclass(frozen=True)
class Question:
    id: str
    text: str
    complexity: str  # simple | medium | complex


@dataclass(frozen=True)
class ModelProfile:
    name: str
    input_cost_per_1k: float
    output_cost_per_1k: float
    base_latency_ms: Tuple[int, int]


LARGE_MODEL = ModelProfile(
    name=os.getenv("MODEL_1_NAME", "gpt-4-turbo"),
    input_cost_per_1k=float(os.getenv("MODEL_1_INPUT_COST_PER_1K", "0.01")),
    output_cost_per_1k=float(os.getenv("MODEL_1_OUTPUT_COST_PER_1K", "0.03")),
    base_latency_ms=(1000, 2000),
)

SMALL_MODEL = ModelProfile(
    name=os.getenv("MODEL_2_NAME", "gpt-3.5-turbo"),
    input_cost_per_1k=float(os.getenv("MODEL_2_INPUT_COST_PER_1K", "0.0005")),
    output_cost_per_1k=float(os.getenv("MODEL_2_OUTPUT_COST_PER_1K", "0.0015")),
    base_latency_ms=(300, 800),
)


# =============================
# OpenAI Integration (After model definitions)
# =============================

# Initialize OpenAI client if available and API key is set
OPENAI_API_KEY: Optional[str] = os.getenv("OPENAI_API_KEY")
OPENAI_CLIENT: Optional[object] = None
TOKENIZERS: Dict[str, object] = {}  # Map model names to tokenizers

if OPENAI_AVAILABLE and OPENAI_API_KEY:
    try:
        from openai import OpenAI
        OPENAI_CLIENT = OpenAI(api_key=OPENAI_API_KEY)
        
        # Initialize tiktoken encoders for both models
        for model_name in [LARGE_MODEL.name, SMALL_MODEL.name]:
            try:
                TOKENIZERS[model_name] = tiktoken.encoding_for_model(model_name)
            except Exception:
                # Fallback to cl100k_base encoding for unknown models
                TOKENIZERS[model_name] = tiktoken.get_encoding("cl100k_base")
        
        print(f"✅ OpenAI client initialized successfully")
        print(f"   Model 1: {LARGE_MODEL.name}")
        print(f"   Model 2: {SMALL_MODEL.name}\n")
    except Exception as e:
        print(f"⚠️  Warning: Could not initialize OpenAI client: {e}")
        print("Falling back to simulation mode.\n")
        OPENAI_CLIENT = None
        TOKENIZERS = {}


def count_tokens_real(text: str, model_name: str = "gpt-4-turbo") -> int:
    """Count tokens accurately using tiktoken (real token count for the specified model)."""
    if not TOKENIZERS or model_name not in TOKENIZERS:
        return estimate_tokens(text)
    try:
        return len(TOKENIZERS[model_name].encode(text))
    except Exception:
        return estimate_tokens(text)


@dataclass(frozen=True)
class Strategy:
    name: str
    description: str
    prompt_type: str  # long | short
    use_cache: bool
    routing: str  # none | tiered


@dataclass
class RunResult:
    strategy: str
    question_id: str
    question_text: str
    run_idx: int
    routed_model: str
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    approx_cost_usd: float
    passed: bool
    cache_hit: bool
    mode: str  # "simulation" or "real_api"


QUESTIONS: List[Question] = [
    Question("Q1", "What's my current account balance?", "simple"),
    Question("Q2", "Why was I charged a late fee this month?", "medium"),
    Question("Q3", "My internet has been down for three days and I want compensation and an explanation.", "complex"),
    Question("Q4", "Can you switch me to a cheaper plan?", "medium"),
    Question("Q5", "I was charged twice for the same bill, please fix this and tell me when it happened.", "complex"),
]


STRATEGIES: List[Strategy] = [
    Strategy(
        name="baseline_large_long",
        description="Large model + long prompt, no cache",
        prompt_type="long",
        use_cache=False,
        routing="none",
    ),
    Strategy(
        name="tiered_routing",
        description="Tiered routing: simple -> small model, else large",
        prompt_type="long",
        use_cache=False,
        routing="tiered",
    ),
    Strategy(
        name="large_short_cache",
        description="Large model + short prompt + cache",
        prompt_type="short",
        use_cache=True,
        routing="none",
    ),
]


# -----------------------------
# Prompt templates (token proxies)
# -----------------------------

PROMPT_BASE = (
    "You are a telecom support assistant. Verify billing events, explain policy clearly, "
    "propose compliant resolutions, and give exact next steps. "
    "Never fabricate account actions. Ask for missing account evidence when needed. "
)


def build_prompt(prompt_type: str) -> str:
    if prompt_type == "long":
        # Approximate a ~2000 token system prompt by repeating policy instructions.
        return (PROMPT_BASE * 80).strip()
    # Approximate a ~400 token compressed prompt.
    return (PROMPT_BASE * 16).strip()


def estimate_tokens(text: str) -> int:
    # Lightweight token approximation without external packages.
    # Roughly: 1 token ~= 0.75 words in English prose.
    words = len(text.split())
    return max(1, int(words / 0.75))


# -----------------------------
# Simulation engine
# -----------------------------

def route_model(question: Question, strategy: Strategy) -> ModelProfile:
    if strategy.routing != "tiered":
        return LARGE_MODEL

    # Route simpler intents to a lower-cost model.
    if question.complexity == "simple":
        return SMALL_MODEL

    if "cheaper plan" in question.text.lower() or "balance" in question.text.lower():
        return SMALL_MODEL

    return LARGE_MODEL


def call_openai_api(prompt: str, question_text: str, model: ModelProfile) -> tuple[str, int, int]:
    """
    Call OpenAI API to generate response.
    Returns: (answer, prompt_tokens_used, completion_tokens_used)
    """
    if OPENAI_CLIENT is None:
        return None, 0, 0
    
    try:
        system_prompt = prompt
        user_message = f"Customer question: {question_text}\n\nProvide a helpful, concise response."
        
        response = OPENAI_CLIENT.chat.completions.create(
            model=model.name,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            temperature=0.7,
            max_tokens=200,
        )
        
        answer = response.choices[0].message.content
        prompt_tokens = response.usage.prompt_tokens
        completion_tokens = response.usage.completion_tokens
        
        return answer, prompt_tokens, completion_tokens
    except Exception as e:
        print(f"⚠️  API Error: {e}. Falling back to simulation.")
        return None, 0, 0


def generate_answer(question: Question, model: ModelProfile) -> str:
    q = question.text.lower()

    if "balance" in q:
        return (
            "Your current account balance is available in your billing dashboard. "
            "I can confirm the amount once account verification is complete."
        )

    if "late fee" in q:
        return (
            "A late fee is applied when payment is received after the due date in the billing policy. "
            "I can review this month's payment timestamp and due date, then explain whether a waiver is possible."
        )

    if "internet has been down" in q:
        if model.name == "small-model":
            return "I am sorry for the inconvenience. Please restart your modem and contact support."
        return (
            "I am sorry your internet has been down for three days. "
            "I will check outage logs and ticket history to explain root cause and timeline. "
            "Based on verified downtime, I can submit a compensation review and provide next steps for escalation."
        )

    if "cheaper plan" in q:
        return (
            "Yes, I can help switch you to a cheaper plan after reviewing your last 3 months of usage. "
            "I will compare eligible plans and recommend the lowest-cost option that fits your data and call pattern."
        )

    if "charged twice" in q:
        if model.name == "small-model":
            return "I can help with billing. Please share your bill details."
        return (
            "I can investigate the duplicate charge by checking transaction IDs and billing timestamps. "
            "I will identify when each charge posted, reverse any confirmed duplicate, and share the correction timeline."
        )

    return "I can help with that request after I review your account details."


def evaluate_pass(question: Question, answer: str) -> bool:
    text = answer.lower()

    rules: Dict[str, Callable[[str], bool]] = {
        "Q1": lambda t: "balance" in t,
        "Q2": lambda t: ("late fee" in t or "due date" in t) and "policy" in t,
        "Q3": lambda t: "explain" in t and "compensation" in t and ("three days" in t or "downtime" in t),
        "Q4": lambda t: ("cheaper plan" in t or "lowest-cost" in t) and "usage" in t,
        "Q5": lambda t: ("duplicate" in t or "charged" in t) and ("when" in t or "timestamp" in t) and (
            "reverse" in t or "correction" in t
        ),
    }
    return rules[question.id](text)


def maybe_latency(model: ModelProfile, cache_hit: bool) -> float:
    if cache_hit:
        return random.uniform(40, 90)
    low, high = model.base_latency_ms
    jitter = random.uniform(-60, 60)
    return max(20.0, random.uniform(low, high) + jitter)


# -----------------------------
# Benchmark execution
# -----------------------------

def run_benchmark(repeats: int, seed: int) -> List[RunResult]:
    random.seed(seed)
    results: List[RunResult] = []
    cache: Dict[str, tuple[str, int, int]] = {}  # Maps question -> (answer, prompt_tokens, completion_tokens)
    
    use_real_api = OPENAI_CLIENT is not None
    mode = "real_api" if use_real_api else "simulation"
    
    if use_real_api:
        print("✅ Using real OpenAI API for benchmarking")
        print(f"   Model 1 (Baseline): {LARGE_MODEL.name}")
        print(f"     - Input: ${LARGE_MODEL.input_cost_per_1k:.4f}/1K tokens | Output: ${LARGE_MODEL.output_cost_per_1k:.4f}/1K tokens")
        print(f"   Model 2 (Tiered/Optimized): {SMALL_MODEL.name}")
        print(f"     - Input: ${SMALL_MODEL.input_cost_per_1k:.4f}/1K tokens | Output: ${SMALL_MODEL.output_cost_per_1k:.4f}/1K tokens")
        print(f"   Using accurate token counting via tiktoken\n")
    else:
        print("📊 Using simulation mode (no OpenAI API key found)")
        print(f"   Set OPENAI_API_KEY in .env file to use real API\n")

    for strategy in STRATEGIES:
        for question in QUESTIONS:
            for run_idx in range(1, repeats + 1):
                prompt = build_prompt(strategy.prompt_type)
                model = route_model(question, strategy)

                key = f"{strategy.name}::{question.text.lower().strip()}"
                cache_hit = strategy.use_cache and key in cache

                start = time.perf_counter()
                
                if cache_hit:
                    # Use cached response
                    answer, prompt_tokens, completion_tokens = cache[key]
                else:
                    # Try real API first
                    if use_real_api:
                        answer, prompt_tokens, completion_tokens = call_openai_api(prompt, question.text, model)
                    else:
                        answer = None
                        prompt_tokens, completion_tokens = 0, 0
                    
                    # Fall back to simulation if API failed
                    if answer is None:
                        answer = generate_answer(question, model)
                        prompt_tokens = count_tokens_real(prompt + "\n" + question.text, model.name)
                        completion_tokens = count_tokens_real(answer, model.name)
                    
                    if strategy.use_cache:
                        cache[key] = (answer, prompt_tokens, completion_tokens)
                
                # Simulated wait reflects response generation/network behavior
                simulated = maybe_latency(model, cache_hit)
                time.sleep(simulated / 1000.0)
                elapsed_ms = (time.perf_counter() - start) * 1000.0

                approx_cost = (
                    (prompt_tokens / 1000.0) * model.input_cost_per_1k
                    + (completion_tokens / 1000.0) * model.output_cost_per_1k
                )
                passed = evaluate_pass(question, answer)

                results.append(
                    RunResult(
                        strategy=strategy.name,
                        question_id=question.id,
                        question_text=question.text,
                        run_idx=run_idx,
                        routed_model=model.name,
                        latency_ms=elapsed_ms,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        approx_cost_usd=approx_cost,
                        passed=passed,
                        cache_hit=cache_hit,
                        mode=mode,
                    )
                )

    return results


# -----------------------------
# Reporting
# -----------------------------

def percentile(values: List[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = int(round((p / 100.0) * (len(ordered) - 1)))
    return ordered[k]


def write_csv(results: List[RunResult], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "strategy",
                "question_id",
                "question_text",
                "run_idx",
                "routed_model",
                "latency_ms",
                "prompt_tokens",
                "completion_tokens",
                "approx_cost_usd",
                "pass",
                "cache_hit",
                "mode",
            ]
        )
        for r in results:
            writer.writerow(
                [
                    r.strategy,
                    r.question_id,
                    r.question_text,
                    r.run_idx,
                    r.routed_model,
                    f"{r.latency_ms:.2f}",
                    r.prompt_tokens,
                    r.completion_tokens,
                    f"{r.approx_cost_usd:.6f}",
                    "PASS" if r.passed else "FAIL",
                    "1" if r.cache_hit else "0",
                    r.mode,
                ]
            )


def print_summary(results: List[RunResult], lang: str) -> None:
    print(f"\n{tr(lang, 'summary_header')}")
    print("=" * 80)

    by_strategy: Dict[str, List[RunResult]] = {}
    for r in results:
        by_strategy.setdefault(r.strategy, []).append(r)

    header = (
        f"{tr(lang, 'strategy'):24}"
        f"{tr(lang, 'p50'):>16}"
        f"{tr(lang, 'p95'):>16}"
        f"{tr(lang, 'avg_prompt_tokens'):>20}"
        f"{tr(lang, 'avg_cost'):>14}"
        f"{tr(lang, 'pass_rate'):>12}"
        f"{tr(lang, 'cache_hit_rate'):>16}"
    )
    print(header)
    print("-" * len(header))

    for strategy_name, rows in by_strategy.items():
        latencies = [r.latency_ms for r in rows]
        prompts = [r.prompt_tokens for r in rows]
        costs = [r.approx_cost_usd for r in rows]
        passes = [1 if r.passed else 0 for r in rows]
        cache_hits = [1 if r.cache_hit else 0 for r in rows]

        p50 = percentile(latencies, 50)
        p95 = percentile(latencies, 95)
        avg_prompt = statistics.mean(prompts)
        avg_cost = statistics.mean(costs)
        pass_rate = statistics.mean(passes) * 100.0
        cache_hit_rate = statistics.mean(cache_hits) * 100.0

        print(
            f"{strategy_name:24}"
            f"{p50:16.1f}"
            f"{p95:16.1f}"
            f"{avg_prompt:20.1f}"
            f"{avg_cost:14.5f}"
            f"{pass_rate:12.1f}%"
            f"{cache_hit_rate:15.1f}%"
        )

    print("\n" + tr(lang, "decision_hint"))


def print_question_table(results: List[RunResult], lang: str) -> None:
    # One row per question x strategy (averaged across repeats), matching the case-study table shape.
    group: Dict[Tuple[str, str], List[RunResult]] = {}
    for r in results:
        group.setdefault((r.question_id, r.strategy), []).append(r)

    print("\n" + "| " + " | ".join([
        tr(lang, "question"),
        tr(lang, "strategy"),
        tr(lang, "latency_ms"),
        tr(lang, "prompt_tokens"),
        tr(lang, "cost"),
        tr(lang, "pass_fail"),
    ]) + " |")
    print("|---|---|---:|---:|---:|---|")

    for q in QUESTIONS:
        for s in STRATEGIES:
            rows = group[(q.id, s.name)]
            avg_latency = statistics.mean([x.latency_ms for x in rows])
            avg_prompt = statistics.mean([x.prompt_tokens for x in rows])
            avg_cost = statistics.mean([x.approx_cost_usd for x in rows])
            pass_rate = statistics.mean([1 if x.passed else 0 for x in rows]) * 100.0
            verdict = "PASS" if pass_rate >= 80.0 else "FAIL"
            print(
                f"| {q.id} | {s.name} | {avg_latency:.1f} | {avg_prompt:.1f} | {avg_cost:.5f} | {verdict} ({pass_rate:.0f}%) |"
            )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Telecom chatbot BMAD benchmark runner")
    parser.add_argument(
        "--repeats", 
        type=int, 
        default=int(os.getenv("BENCHMARK_REPEATS", "5")),
        help="Runs per question/strategy"
    )
    parser.add_argument(
        "--seed", 
        type=int, 
        default=int(os.getenv("BENCHMARK_SEED", "42")),
        help="Random seed"
    )
    parser.add_argument(
        "--output",
        type=str,
        default=os.getenv("OUTPUT_CSV", "benchmark_results/results.csv"),
        help="CSV output path",
    )
    parser.add_argument(
        "--lang", 
        type=str, 
        default=os.getenv("LANGUAGE", "en"),
        choices=["en", "fr"], 
        help="Output language"
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.lang not in I18N:
        print("Unsupported language")
        return 1

    print(tr(args.lang, "app_title"))
    print("=" * 80)
    
    # Display mode and configuration
    if OPENAI_CLIENT is not None:
        print("🔴 MODE: REAL OpenAI API")
        print(f"   Model 1 (Baseline): {LARGE_MODEL.name}")
        print(f"     Input: ${LARGE_MODEL.input_cost_per_1k:.4f}/1K | Output: ${LARGE_MODEL.output_cost_per_1k:.4f}/1K")
        print(f"   Model 2 (Optimized): {SMALL_MODEL.name}")
        print(f"     Input: ${SMALL_MODEL.input_cost_per_1k:.4f}/1K | Output: ${SMALL_MODEL.output_cost_per_1k:.4f}/1K")
        print(f"   Using accurate token counting via tiktoken\n")
    else:
        print("📊 MODE: Simulation (no OpenAI API key found)")
        print(f"   Set OPENAI_API_KEY in .env file to use real API\n")
    
    print(tr(args.lang, "running"))

    results = run_benchmark(repeats=args.repeats, seed=args.seed)
    output_path = Path(args.output)
    write_csv(results, output_path)

    print_question_table(results, args.lang)
    print_summary(results, args.lang)

    print(f"\n{tr(args.lang, 'rows_written')}: {len(results)} -> {output_path}")
    print(tr(args.lang, "done"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
