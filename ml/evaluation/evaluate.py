"""
Translation model evaluation with MLflow logging.

Computes corpus BLEU on a test set, prints a report, saves a JSON artifact,
and logs everything (params, metrics, artifact) to an MLflow experiment run.

Usage:
    python -m ml.evaluation.evaluate               # en->es default
    python -m ml.evaluation.evaluate --src en --tgt fr

MLflow UI: http://localhost:5001 (when running via Docker Compose)
"""

import json
import os
import argparse
from datetime import datetime, timezone
from typing import List, Tuple

import mlflow
import sacrebleu

from backend.services.translation_service import translation_service

MLFLOW_URI = os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5001")


def evaluate_model(
    test_pairs: List[Tuple[str, str]],
    source_lang: str = "en",
    target_lang: str = "es",
) -> dict:
    """
    Translate each sentence in test_pairs, compute corpus BLEU,
    and log the run to MLflow.

    Returns dict with bleu_score, avg_latency_ms, p95_latency_ms, test_set_size.
    """
    lang_pair = f"{source_lang}-{target_lang}"
    model_info = translation_service.model_versions.get(lang_pair, {})

    print(f"\nEvaluating {len(test_pairs)} sentences  [{lang_pair}]")
    print(f"Model: {model_info.get('name', 'unknown')}\n")

    hypotheses: List[str] = []
    references: List[List[str]] = []
    latencies: List[float] = []

    for i, (source, reference) in enumerate(test_pairs, 1):
        result = translation_service.translate(source, source_lang, target_lang)
        hypotheses.append(result["translation"])
        references.append([reference])
        latencies.append(result["latency_ms"])
        print(f"  [{i}/{len(test_pairs)}]  {result['latency_ms']}ms  "
              f"{source!r} → {result['translation']!r}")

    bleu = sacrebleu.corpus_bleu(hypotheses, references)
    latencies_sorted = sorted(latencies)
    avg_latency = sum(latencies) / len(latencies)
    p95_latency = latencies_sorted[int(len(latencies) * 0.95)]

    results = {
        "bleu_score": round(bleu.score, 2),
        "test_set_size": len(test_pairs),
        "avg_latency_ms": round(avg_latency, 1),
        "p95_latency_ms": p95_latency,
        "language_pair": lang_pair,
        "model": model_info.get("name", "unknown"),
        "model_version": model_info.get("version", "unknown"),
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
    }

    print("\n" + "=" * 52)
    print("EVALUATION RESULTS")
    print("=" * 52)
    print(f"  BLEU Score      : {results['bleu_score']}")
    print(f"  Test Set Size   : {results['test_set_size']}")
    print(f"  Avg Latency     : {results['avg_latency_ms']} ms")
    print(f"  P95 Latency     : {results['p95_latency_ms']} ms")
    print(f"  Model           : {results['model']}")
    print("=" * 52 + "\n")

    # ── Save artifact ──────────────────────────────────────────────────────────
    artifact_path = f"evaluation_results_{source_lang}_{target_lang}.json"
    with open(artifact_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    # ── Log to MLflow ──────────────────────────────────────────────────────────
    mlflow.set_tracking_uri(MLFLOW_URI)
    mlflow.set_experiment(f"translation-evaluation-{lang_pair}")

    run_name = f"eval-{lang_pair}-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M')}"
    with mlflow.start_run(run_name=run_name):
        mlflow.log_param("source_lang", source_lang)
        mlflow.log_param("target_lang", target_lang)
        mlflow.log_param("model_name", results["model"])
        mlflow.log_param("model_version", results["model_version"])
        mlflow.log_param("test_set_size", results["test_set_size"])

        mlflow.log_metric("bleu_score", results["bleu_score"])
        mlflow.log_metric("avg_latency_ms", results["avg_latency_ms"])
        mlflow.log_metric("p95_latency_ms", results["p95_latency_ms"])

        mlflow.log_artifact(artifact_path)

    print(f"Run logged → MLflow UI: {MLFLOW_URI}")
    print(f"Artifact saved: {artifact_path}\n")
    return results


def load_test_set(filepath: str) -> List[Tuple[str, str]]:
    """Load a test set from a JSON file with [{source, target}, ...] objects."""
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    return [(item["source"], item["target"]) for item in data]


BUILTIN_TEST_SETS = {
    "en-es": [
        ("Hello world", "Hola mundo"),
        ("Good morning", "Buenos días"),
        ("How are you?", "¿Cómo estás?"),
        ("Thank you very much", "Muchas gracias"),
        ("I love learning languages", "Me encanta aprender idiomas"),
        ("The weather is beautiful today", "El clima está hermoso hoy"),
        ("Can you help me?", "¿Puedes ayudarme?"),
        ("Where is the library?", "¿Dónde está la biblioteca?"),
        ("I would like a cup of coffee", "Me gustaría una taza de café"),
        ("See you tomorrow", "Hasta mañana"),
    ],
    "en-fr": [
        ("Hello world", "Bonjour le monde"),
        ("Good morning", "Bonjour"),
        ("How are you?", "Comment allez-vous ?"),
        ("Thank you very much", "Merci beaucoup"),
        ("Where is the library?", "Où est la bibliothèque ?"),
        ("I would like a cup of coffee", "Je voudrais une tasse de café"),
        ("See you tomorrow", "À demain"),
    ],
    "en-de": [
        ("Hello world", "Hallo Welt"),
        ("Good morning", "Guten Morgen"),
        ("How are you?", "Wie geht es Ihnen?"),
        ("Thank you very much", "Vielen Dank"),
        ("Where is the library?", "Wo ist die Bibliothek?"),
        ("I would like a cup of coffee", "Ich hätte gerne eine Tasse Kaffee"),
        ("See you tomorrow", "Bis morgen"),
    ],
}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate translation model quality")
    parser.add_argument("--src", default="en", help="Source language (default: en)")
    parser.add_argument("--tgt", default="es", help="Target language (default: es)")
    parser.add_argument("--data", default=None, help="Path to JSON test set file")
    args = parser.parse_args()

    lang_pair = f"{args.src}-{args.tgt}"
    if args.data:
        test_pairs = load_test_set(args.data)
    elif lang_pair in BUILTIN_TEST_SETS:
        test_pairs = BUILTIN_TEST_SETS[lang_pair]
    else:
        raise SystemExit(
            f"No built-in test set for {lang_pair}. "
            f"Supply one with --data path/to/file.json "
            f"or add it to BUILTIN_TEST_SETS."
        )

    evaluate_model(test_pairs, args.src, args.tgt)
