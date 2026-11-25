"""Dev-split comparison of the paper-extraction model (D-007's "did a bigger model help").

    python tools/compare_extraction_model.py --model claude-sonnet-5-5 --run-id release/compare-sonnet-dev

Runs the normal dev evaluation with one change: the extractor uses the given model. Narratives are off so the run
measures extraction only. Pipeline code is untouched; the model is swapped for this process alone and recorded in
the run manifest and in every usage row. Dev split only: the holdout is never run here.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--run-id", required=True)
    a = ap.parse_args()

    from r2c import config
    from r2c.evaluation import evaluate
    from r2c.extract import paper
    from r2c.extract.spend import SpendLedger

    config.load_dotenv()
    config.MODELS["extraction"] = a.model  # recorded in the manifest for this run

    def extractor() -> paper.PaperExtractor:
        return paper.PaperExtractor(
            paper.AnthropicCaller(a.model, config.EXTRACTION_EFFORT, config.EXTRACTION_MAX_TOKENS),
            a.model,
            SpendLedger(config.SPEND_LEDGER, config.SPEND_CAP_USD),
            config.EXTRACTION_MAX_TOKENS,
            config.EXTRACTION_EFFORT,
        )

    paper.default_extractor = extractor  # type: ignore[assignment]
    sc = evaluate(ROOT / "golden" / "v1", "dev", a.run_id, narrate=lambda out: ([], []))
    gs, f = sc["gate_summary"], sc["fields"]["overall"]
    print(
        f"run {a.run_id} ({a.model}): gates {gs['PASS']}/{gs['FAIL']}/{gs['SKIPPED']}, "
        f"fields {f['n']}/{f['d']}, cost ${sc['cost_latency']['cost_usd']:.4f}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
