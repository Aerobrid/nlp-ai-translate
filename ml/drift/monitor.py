"""
Translation quality drift monitor.

Computes BLEU scores on a fixed reference set and logs results to MLflow.
Exits with code 1 if any language pair falls below the BLEU threshold,
making it easy to wire into CI or alerting.

Usage (from translation-system/ directory):
    python -m ml.drift.monitor
    python -m ml.drift.monitor --lang-pair en-fr --threshold 28.0
    python -m ml.drift.monitor --all-pairs

Schedule this as a nightly cron or GitHub Actions scheduled workflow
to catch model quality regressions before users do.
"""

import argparse
import logging
import os
import sys
from datetime import datetime, timezone
from typing import Dict, List, Tuple

import mlflow
import sacrebleu

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# ── Reference sets ─────────────────────────────────────────────────────────────
# These are stable, human-curated sentence pairs used as a fixed benchmark.
# In production you'd version these alongside your models (e.g., DVC or S3).
REFERENCE_SETS: Dict[str, List[Tuple[str, str]]] = {
    "en-es": [
        ("Hello, how are you?", "Hola, ¿cómo estás?"),
        ("The weather is nice today.", "El clima está agradable hoy."),
        ("I would like a cup of coffee.", "Me gustaría una taza de café."),
        ("Where is the nearest hospital?", "¿Dónde está el hospital más cercano?"),
        ("Thank you very much for your help.", "Muchas gracias por su ayuda."),
        ("The train departs at six o'clock.", "El tren parte a las seis en punto."),
        ("She is reading a book in the garden.", "Ella está leyendo un libro en el jardín."),
        ("The meeting has been postponed until Friday.", "La reunión ha sido aplazada hasta el viernes."),
    ],
    "en-fr": [
        ("Hello, how are you?", "Bonjour, comment allez-vous ?"),
        ("The weather is nice today.", "Le temps est agréable aujourd'hui."),
        ("I would like a cup of coffee.", "Je voudrais une tasse de café."),
        ("Where is the nearest hospital?", "Où est l'hôpital le plus proche ?"),
        ("Thank you very much for your help.", "Merci beaucoup pour votre aide."),
        ("The train departs at six o'clock.", "Le train part à six heures."),
        ("She is reading a book in the garden.", "Elle lit un livre dans le jardin."),
        ("The meeting has been postponed until Friday.", "La réunion a été reportée à vendredi."),
    ],
    "en-de": [
        ("Hello, how are you?", "Hallo, wie geht es Ihnen?"),
        ("The weather is nice today.", "Das Wetter ist heute schön."),
        ("I would like a cup of coffee.", "Ich hätte gerne eine Tasse Kaffee."),
        ("Where is the nearest hospital?", "Wo ist das nächste Krankenhaus?"),
        ("Thank you very much for your help.", "Vielen Dank für Ihre Hilfe."),
        ("The train departs at six o'clock.", "Der Zug fährt um sechs Uhr ab."),
        ("She is reading a book in the garden.", "Sie liest ein Buch im Garten."),
        ("The meeting has been postponed until Friday.", "Das Meeting wurde auf Freitag verschoben."),
    ],
}

MLFLOW_URI = os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5001")
EXPERIMENT_NAME = "translation-quality-drift"


def compute_bleu(lang_pair: str) -> Dict:
    """Translate each sentence in the reference set and compute corpus BLEU."""
    from backend.services.translation_service import translation_service

    ref_set = REFERENCE_SETS.get(lang_pair)
    if not ref_set:
        raise ValueError(
            f"No reference set for '{lang_pair}'. "
            f"Add one to REFERENCE_SETS in ml/drift/monitor.py."
        )

    src_lang, tgt_lang = lang_pair.split("-")
    hypotheses: List[str] = []
    references: List[List[str]] = []
    latencies: List[float] = []

    logger.info(f"[{lang_pair}] Translating {len(ref_set)} reference sentences…")
    for source, reference in ref_set:
        result = translation_service.translate(source, src_lang, tgt_lang)
        hypotheses.append(result["translation"])
        references.append([reference])
        latencies.append(result["latency_ms"])

    bleu = sacrebleu.corpus_bleu(hypotheses, references)
    model_info = translation_service.model_versions[lang_pair]

    return {
        "lang_pair": lang_pair,
        "bleu": round(bleu.score, 2),
        "avg_latency_ms": round(sum(latencies) / len(latencies), 1),
        "p95_latency_ms": sorted(latencies)[int(len(latencies) * 0.95)],
        "n_sentences": len(ref_set),
        "model": model_info["name"],
        "model_version": model_info["version"],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def run_drift_check(lang_pair: str, bleu_threshold: float = 25.0) -> bool:
    """
    Run one drift check and log every metric to MLflow.
    Returns True if quality is healthy (BLEU ≥ threshold).
    """
    mlflow.set_tracking_uri(MLFLOW_URI)
    mlflow.set_experiment(EXPERIMENT_NAME)

    metrics = compute_bleu(lang_pair)
    is_healthy = metrics["bleu"] >= bleu_threshold
    quality_status = "PASS" if is_healthy else "FAIL"

    run_name = f"drift-{lang_pair}-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M')}"
    with mlflow.start_run(run_name=run_name):
        # Tags — searchable in MLflow UI
        mlflow.set_tag("lang_pair", lang_pair)
        mlflow.set_tag("model", metrics["model"])
        mlflow.set_tag("model_version", metrics["model_version"])
        mlflow.set_tag("quality_status", quality_status)

        # Parameters — the settings used for this check
        mlflow.log_param("bleu_threshold", bleu_threshold)
        mlflow.log_param("n_reference_sentences", metrics["n_sentences"])

        # Metrics — the numbers that trend over time
        mlflow.log_metric("bleu_score", metrics["bleu"])
        mlflow.log_metric("avg_latency_ms", metrics["avg_latency_ms"])
        mlflow.log_metric("p95_latency_ms", metrics["p95_latency_ms"])

    status_str = f"BLEU={metrics['bleu']:.2f} (threshold={bleu_threshold}) → {quality_status}"

    if is_healthy:
        logger.info(f"[{lang_pair}] {status_str}")
    else:
        logger.warning(
            f"[{lang_pair}] DRIFT ALERT: {status_str}\n"
            f"  Model: {metrics['model']}\n"
            f"  Action: check recent model or data changes, compare with previous MLflow runs"
        )

    return is_healthy


def main():
    parser = argparse.ArgumentParser(
        description="Translation quality drift monitor — logs BLEU to MLflow"
    )
    parser.add_argument(
        "--lang-pair",
        default="en-es",
        help="Language pair to check, e.g. en-es (default: en-es)",
    )
    parser.add_argument(
        "--all-pairs",
        action="store_true",
        help="Run drift check on all pairs that have a reference set",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=25.0,
        help="BLEU score below which a DRIFT ALERT fires (default: 25.0)",
    )
    args = parser.parse_args()

    pairs = list(REFERENCE_SETS.keys()) if args.all_pairs else [args.lang_pair]

    all_pass = True
    for pair in pairs:
        if not run_drift_check(pair, args.threshold):
            all_pass = False

    logger.info(f"Results logged to MLflow: {MLFLOW_URI} → experiment '{EXPERIMENT_NAME}'")
    sys.exit(0 if all_pass else 1)


if __name__ == "__main__":
    main()
