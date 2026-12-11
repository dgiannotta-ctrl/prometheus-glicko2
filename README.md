# Prometheus Glicko-2 (`prometheus-glicko2`)

[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-emerald.svg)](./LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)]()

**Open-source, auditable, zero-black-box Glicko-2 rating engine for Padel & Tennis (Singles and Doubles)** — built by [Prometheus Sport](https://tpsuisse.prometheus-sport.com) (Biel/Bienne, Switzerland) for the **TP Suisse** ecosystem.

> **Why Open Source under GNU AGPL-3.0?**
> Players, coaches, and clubs deserve a **fair, transparent, and mathematically verifiable ranking** — not an opaque commercial black box.
> Under **GNU AGPL-3.0**, anyone can inspect, audit, use, and improve this engine, **and any networked/SaaS platform that runs modified versions must share its improvements under the same license**. No lock-in, no closed speculation.

---

## Key Mathematical Properties

1. **Standard Glicko-2 Foundation**: Implements Prof. Mark E. Glickman's Glicko-2 algorithm (2001) and reproduces the original paper's benchmark within `< 0.01` rating points.
2. **Doubles "Fridge Theory" (*Teoria del Frigo*, 70/30)**:
   - In doubles racket sports (especially Padel), opponents naturally target the weaker player.
   - Effective team strength weights the weaker partner at **70%** and the stronger partner at **30%** (configurable via `weak_partner_weight`), with a matching 70/30 weighted-RMS team Rating Deviation (`compute_team_rd`).
3. **True Team-vs-Team Expected Outcome ($E$)**:
   - Win probability $E$ is computed on **Team A vs Team B** rather than comparing an individual's rating against the opposing team's rating.
   - Eliminates systemic rating deflation (`-174 pts` in naive per-player implementations) and ensures fair gains/losses on unbalanced pairs.
4. **Damped Margin-of-Victory & Parametric Weights**:
   - Bounded margin multiplier (`[0.85, 1.20]`) from set scores (`6-0 6-0` > `6-4 6-4` > `7-6 6-7 7-6`), never inverting a win into a loss.
   - Parametric `match_weight` for adapting to friendly vs tournament/league contexts.
5. **RD Floor / Cap & Inactivity Decay**:
   - `min_rd = 40.0` prevents veteran players from becoming permanently frozen; `max_rd = 350.0` caps uncertainty.
   - Inactivity increases only uncertainty (`RD`), never penalizing a player's skill rating ($\mu$).

---

## Certified Benchmarks (`tests/test_certification.py`)

Run `python3 tests/test_certification.py` to reproduce every number:

| Benchmark | Result |
| :--- | :--- |
| **Mark Glickman 2001 Paper (1v1)** | `1464.05` (paper: `1464.06`), `RD = 151.52`, `vol = 0.06000` |
| **Unbalanced Doubles (`2000+1000` vs `1400+1400`)** | Fridge `1300 vs 1400` (`E = 36.4%`) → both winners gain `+22.06` |
| **Exact Symmetry (Equal Pairs)** | `+25.7712` / `-25.7712` · Draw `Δ = 0.000000` |
| **Monte Carlo — 10,000 Doubles Matches (200 players)** | **Pearson $r = 0.9443$**, `MAE = 64.7 pts`, `mean = 1506.6` (zero deflation) |
| **Monte Carlo — 3,000 Singles Matches (200 players)** | **Pearson $r = 0.9305$**, `MAE = 70.6 pts`, `mean = 1500.7` |
| **Extreme / Malformed Inputs** | Zero `NaN`, zero `Inf`, zero exceptions |

---

## Quick Start

```python
from prometheus_glicko2 import Glicko2Engine

engine = Glicko2Engine()

result = engine.update_match(
    team_a=[
        {"rating": 1850.0, "rd": 75.0, "vol": 0.06},
        {"rating": 1350.0, "rd": 90.0, "vol": 0.06},
    ],
    team_b=[
        {"rating": 1550.0, "rd": 80.0, "vol": 0.06},
        {"rating": 1500.0, "rd": 85.0, "vol": 0.06},
    ],
    outcome_a=1.0,              # Team A wins
    match_weight=1.0,           # Parametric context weight
    score_sets=["6-4", "6-3"],  # Optional damped margin-of-victory
)

print(result["team_a"])
print(result["meta"])
```

---

## Trasparenza / Transparence / Transparenz

- **IT**: Questo repository contiene il motore matematico pubblico di calcolo del Ranking Prometheus (licenza **GNU AGPL-3.0**). La piattaforma SaaS multi-tenant TP Suisse, i filtri anti-abuso/anti-farming e i profili di calibrazione ufficiali certificati TPS rimangono gestiti privatamente per garantire l'integrità delle competizioni.
- **FR**: Ce dépôt contient le moteur mathématique public du Classement Prometheus (licence **GNU AGPL-3.0**). La plateforme SaaS TP Suisse, les filtres anti-abus et les profils de calibration certifiés restent privés afin de protéger l'intégrité des compétitions.
- **DE**: Dieses Repository enthält die öffentliche mathematische Engine des Prometheus-Rankings (**GNU AGPL-3.0**). Die TP Suisse SaaS-Plattform, Anti-Missbrauchs-Filter und zertifizierte Kalibrierungsprofile bleiben privat, um die Integrität der Wettbewerbe zu schützen.

---

## License

Copyright © 2026 **Prometheus Sport — Daniele Giannotta**, Biel/Bienne, Switzerland.
Licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0)** — see [LICENSE](./LICENSE).
