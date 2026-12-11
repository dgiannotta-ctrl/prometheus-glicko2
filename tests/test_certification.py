"""
Certification Test Suite for prometheus-glicko2 (v2.0.0).
Run with: python3 tests/test_certification.py
"""

import math
import random
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from prometheus_glicko2 import (
    Glicko2Config,
    Glicko2Engine,
    apply_inactivity_decay,
    compute_margin_factor,
    compute_team_rating,
)

cfg = Glicko2Config()
engine = Glicko2Engine(cfg)
PASSED = 0
FAILED = 0


def check(name: str, cond: bool, detail: str = ""):
    global PASSED, FAILED
    if cond:
        PASSED += 1
        print(f"  [PASS] {name}" + (f" — {detail}" if detail else ""))
    else:
        FAILED += 1
        print(f"  [FAIL] {name}" + (f" — {detail}" if detail else ""))


print("=== 1. MARK GLICKMAN (2001) PAPER BENCHMARK ===")
res_g = engine.update_rating(
    1500.0, 200.0, 0.06,
    [
        {"rating": 1400.0, "rd": 30.0, "outcome": 1.0},
        {"rating": 1550.0, "rd": 100.0, "outcome": 0.0},
        {"rating": 1700.0, "rd": 300.0, "outcome": 0.0},
    ],
    enforce_bounds=False,
)
check("Glickman 2001 rating", abs(res_g["rating"] - 1464.06) < 0.08, f"{res_g['rating']:.2f}")
check("Glickman 2001 RD", abs(res_g["rd"] - 151.52) < 0.08, f"{res_g['rd']:.2f}")
check("Glickman 2001 volatility", abs(res_g["vol"] - 0.05999) < 0.0005, f"{res_g['vol']:.5f}")


print("\n=== 2. FRIDGE THEORY (70/30) & UNBALANCED DOUBLES ===")
check("Team rating 70/30 (2000 + 1000 = 1300)", abs(compute_team_rating([2000.0, 1000.0]) - 1300.0) < 1e-6)
m_unbal = engine.update_match(
    [{"rating": 2000.0, "rd": 80.0, "vol": 0.06}, {"rating": 1000.0, "rd": 80.0, "vol": 0.06}],
    [{"rating": 1400.0, "rd": 80.0, "vol": 0.06}, {"rating": 1400.0, "rd": 80.0, "vol": 0.06}],
    outcome_a=1.0,
)
g_strong = m_unbal["team_a"][0]["rating"] - 2000.0
g_weak = m_unbal["team_a"][1]["rating"] - 1000.0
check("Fair equal gain on underdog upset (1300 vs 1400)", g_strong > 12.0 and abs(g_strong - g_weak) < 0.5, f"+{g_strong:.2f} / +{g_weak:.2f}")


print("\n=== 3. SYMMETRY & MONOTONICITY ===")
m_sym = engine.update_match(
    [{"rating": 1500.0, "rd": 100.0, "vol": 0.06}, {"rating": 1500.0, "rd": 100.0, "vol": 0.06}],
    [{"rating": 1500.0, "rd": 100.0, "vol": 0.06}, {"rating": 1500.0, "rd": 100.0, "vol": 0.06}],
    outcome_a=1.0,
)
dw = m_sym["team_a"][0]["rating"] - 1500.0
dl = 1500.0 - m_sym["team_b"][0]["rating"]
check("Exact win/loss symmetry", abs(dw - dl) < 1e-6 and dw > 0, f"+{dw:.4f} vs -{dl:.4f}")

g1200 = engine.update_match([{"rating": 1500.0, "rd": 100.0, "vol": 0.06}], [{"rating": 1200.0, "rd": 100.0, "vol": 0.06}], 1.0)["team_a"][0]["rating"] - 1500.0
g1500 = engine.update_match([{"rating": 1500.0, "rd": 100.0, "vol": 0.06}], [{"rating": 1500.0, "rd": 100.0, "vol": 0.06}], 1.0)["team_a"][0]["rating"] - 1500.0
g1800 = engine.update_match([{"rating": 1500.0, "rd": 100.0, "vol": 0.06}], [{"rating": 1800.0, "rd": 100.0, "vol": 0.06}], 1.0)["team_a"][0]["rating"] - 1500.0
check("Monotonicity (1200 < 1500 < 1800)", 0 < g1200 < g1500 < g1800, f"+{g1200:.2f} < +{g1500:.2f} < +{g1800:.2f}")


print("\n=== 4. MARGIN OF VICTORY, INACTIVITY & NUMERICAL STABILITY ===")
f_close = compute_margin_factor(["7-6", "6-7", "7-6"])
f_std = compute_margin_factor(["6-4", "6-4"])
f_dom = compute_margin_factor(["6-0", "6-0"])
check("Damped margin ordering", 0.85 <= f_close < f_std < f_dom <= 1.20, f"{f_close} < {f_std} < {f_dom}")
check("Inactivity decay & cap", apply_inactivity_decay(60.0, 0.06, 10) == 60.0 and apply_inactivity_decay(60.0, 0.06, 90) > 65.0 and apply_inactivity_decay(60.0, 0.06, 9999) == cfg.max_rd)

rr = engine.update_match([{"rating": float("nan"), "rd": float("inf"), "vol": -1.0}], [{"rating": 1500.0, "rd": 0.0, "vol": 99.0}], 1.0)
check("Extreme/NaN inputs remain finite", all(math.isfinite(p[k]) for p in rr["team_a"] + rr["team_b"] for k in ("rating", "rd", "vol")))


print("\n=== 5. MONTE CARLO CONVERGENCE (10,000 DOUBLES + 3,000 SINGLES) ===")
def run_mc(n_players, n_matches, singles=False):
    rng = random.Random(42)
    true_skills = [max(850.0, min(2150.0, rng.gauss(1500.0, 240.0))) for _ in range(n_players)]
    est = [{"rating": 1500.0, "rd": 350.0, "vol": 0.06} for _ in range(n_players)]
    for _ in range(n_matches):
        if singles:
            a, b = rng.sample(range(n_players), 2)
            pa = 1.0 / (1.0 + math.exp(-(true_skills[a] - true_skills[b]) / 173.7178))
            res = engine.update_match([est[a]], [est[b]], 1.0 if rng.random() < pa else 0.0)
            est[a], est[b] = res["team_a"][0], res["team_b"][0]
        else:
            a1, a2, b1, b2 = rng.sample(range(n_players), 4)
            ta = compute_team_rating([true_skills[a1], true_skills[a2]])
            tb = compute_team_rating([true_skills[b1], true_skills[b2]])
            pa = 1.0 / (1.0 + math.exp(-(ta - tb) / 173.7178))
            res = engine.update_match([est[a1], est[a2]], [est[b1], est[b2]], 1.0 if rng.random() < pa else 0.0)
            est[a1], est[a2] = res["team_a"][0], res["team_a"][1]
            est[b1], est[b2] = res["team_b"][0], res["team_b"][1]
    er = [p["rating"] for p in est]
    mx, my = statistics.mean(true_skills), statistics.mean(er)
    cov = sum((x - mx) * (y - my) for x, y in zip(true_skills, er))
    r = cov / (math.sqrt(sum((x - mx)**2 for x in true_skills)) * math.sqrt(sum((y - my)**2 for y in er)))
    mae = statistics.mean(abs(x - y) for x, y in zip(true_skills, er))
    return r, mae, my

r_d, mae_d, mean_d = run_mc(200, 10000, singles=False)
check("Doubles 10k Monte Carlo (r > 0.93, zero deflation)", r_d > 0.93 and abs(mean_d - 1500.0) < 30.0, f"r={r_d:.4f}, MAE={mae_d:.1f}, mean={mean_d:.1f}")
r_s, mae_s, mean_s = run_mc(200, 3000, singles=True)
check("Singles 3k Monte Carlo (r > 0.92, zero deflation)", r_s > 0.92 and abs(mean_s - 1500.0) < 30.0, f"r={r_s:.4f}, MAE={mae_s:.1f}, mean={mean_s:.1f}")

print(f"\nCERTIFICATION RESULT: {PASSED} PASS / {FAILED} FAIL")
sys.exit(0 if FAILED == 0 else 1)
