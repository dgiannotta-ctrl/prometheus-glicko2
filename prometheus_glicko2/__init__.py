"""
Prometheus Glicko-2 — Open-Source Rating Engine for Doubles & Singles Racket Sports.

Copyright (C) 2026 Prometheus Sport — Daniele Giannotta (Biel/Bienne, Switzerland)
Licensed under the GNU Affero General Public License v3.0 (AGPL-3.0).
See LICENSE file for full license text.
"""

from .engine import (
    Glicko2Config,
    Glicko2Engine,
    apply_inactivity_decay,
    compute_margin_factor,
    compute_team_rating,
    compute_team_rd,
)

__version__ = "2.0.0"
__all__ = [
    "Glicko2Config",
    "Glicko2Engine",
    "apply_inactivity_decay",
    "compute_margin_factor",
    "compute_team_rating",
    "compute_team_rd",
]
