"""The remittance-to-cash pipeline entry point: one bundle (an inputs/ folder) in, one RunOutput out.

Phase 2 builds the deterministic core (835 parser, remit and cash reconciliation, rules); Phase 3 adds paper
remit extraction. Until then this raises, and the harness records every case as not produced.
"""

from __future__ import annotations

from pathlib import Path

from r2c.schema import RunOutput


def run_bundle(inputs_dir: Path) -> RunOutput:
    raise NotImplementedError("pipeline is built in Phase 2 (deterministic core) and Phase 3 (paper extraction)")
