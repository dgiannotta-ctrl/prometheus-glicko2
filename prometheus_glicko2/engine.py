"""
Prometheus Glicko-2 Engine (v2.0.0) — Parametric Rating Engine for Padel & Tennis.

Copyright (C) 2026 Prometheus Sport — Daniele Giannotta (Biel/Bienne, Switzerland)
This program is free software: you can redistribute it and/or modify it under
the terms of the GNU Affero General Public License as published by the Free
Software Foundation, either version 3 of the License, or (at your option) any
later version.

Mathematical foundation:
- Standard Glicko-2 algorithm by Prof. Mark E. Glickman (public domain, 2001).
- Doubles extension ("Fridge Theory" / Teoria del Frigo): in doubles racket
  sports such as Padel, opponents naturally target the weaker player; team
  strength therefore weights the weaker partner higher (default 70% / 30%).
- True Team-vs-Team expected outcome E: eliminates systemic rating deflation
  and unfair gains/losses on unbalanced pairs.
- Configurable RD floor/cap, physical rating bounds, inactivity RD decay,
  and damped margin-of-victory & match-weight multipliers.
"""

from dataclasses import dataclass
import math
import re
from typing import Any, Dict, List, Optional, Tuple

GLICKO_SCALE = 173.7178


@dataclass(frozen=True)
class Glicko2Config:
    """Parametric configuration for Prometheus Glicko-2."""
    default_rating: float = 1500.0
    default_rd: float = 350.0
    default_vol: float = 0.06
    tau: float = 0.5
    weak_partner_weight: float = 0.70  # Fridge Theory (70% weak / 30% strong)
    min_rd: float = 40.0
    max_rd: float = 350.0
    min_vol: float = 0.02
    max_vol: float = 0.15
    min_rating: float = 600.0
    max_rating: float = 2500.0
    inactivity_grace_days: int = 14
    inactivity_period_days: float = 7.0
    min_match_weight: float = 0.15
    max_match_weight: float = 1.40


DEFAULT_CONFIG = Glicko2Config()


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _sanitize_player(
    rating: float, rd: float, vol: float, cfg: Glicko2Config = DEFAULT_CONFIG
) -> Tuple[float, float, float]:
    r = cfg.default_rating if (rating is None or math.isnan(rating) or math.isinf(rating)) else float(rating)
    d = cfg.default_rd if (rd is None or math.isnan(rd) or math.isinf(rd)) else float(rd)
    v = cfg.default_vol if (vol is None or math.isnan(vol) or math.isinf(vol)) else float(vol)
    return (
        _clamp(r, cfg.min_rating, cfg.max_rating),
        _clamp(d, cfg.min_rd, cfg.max_rd),
        _clamp(v, cfg.min_vol, cfg.max_vol),
    )


def apply_inactivity_decay(
    rd: float,
    vol: float,
    days_inactive: float,
    cfg: Glicko2Config = DEFAULT_CONFIG,
) -> float:
    """
    Increases Rating Deviation (uncertainty) after `inactivity_grace_days`
    without matches. Rating (mu) is never penalized by inactivity.
    """
    _, d, v = _sanitize_player(cfg.default_rating, rd, vol, cfg)
    if days_inactive <= cfg.inactivity_grace_days:
        return d
    effective_periods = (float(days_inactive) - cfg.inactivity_grace_days) / cfg.inactivity_period_days
    phi = d / GLICKO_SCALE
    phi_decayed = math.sqrt(phi * phi + effective_periods * (v * v))
    return _clamp(phi_decayed * GLICKO_SCALE, cfg.min_rd, cfg.max_rd)


def compute_team_rating(
    ratings: List[float],
    weak_weight: float = DEFAULT_CONFIG.weak_partner_weight,
    cfg: Glicko2Config = DEFAULT_CONFIG,
) -> float:
    """
    Doubles team strength ("Fridge Theory"):
    team_rating = weak_weight * min(r1, r2) + (1 - weak_weight) * max(r1, r2).
    """
    if not ratings:
        return cfg.default_rating
    clean = [_clamp(float(r), cfg.min_rating, cfg.max_rating) for r in ratings if r is not None]
    if not clean:
        return cfg.default_rating
    if len(clean) == 1:
        return clean[0]
    w = _clamp(float(weak_weight), 0.5, 0.9)
    return w * min(clean) + (1.0 - w) * max(clean)


def compute_team_rd(
    ratings: List[float],
    rds: List[float],
    weak_weight: float = DEFAULT_CONFIG.weak_partner_weight,
    cfg: Glicko2Config = DEFAULT_CONFIG,
) -> float:
    """Weighted RMS team Rating Deviation aligned with Fridge Theory weights."""
    if not rds:
        return cfg.default_rd
    clean_rds = [_clamp(float(d), cfg.min_rd, cfg.max_rd) for d in rds if d is not None]
    if not clean_rds:
        return cfg.default_rd
    if len(clean_rds) == 1 or len(ratings) < 2 or len(clean_rds) < 2:
        return clean_rds[0]
    w = _clamp(float(weak_weight), 0.5, 0.9)
    pairs = sorted(zip(ratings[:2], clean_rds[:2]), key=lambda x: x[0])
    rd_weak, rd_strong = pairs[0][1], pairs[1][1]
    combined = math.sqrt(w * (rd_weak ** 2) + (1.0 - w) * (rd_strong ** 2))
    return _clamp(combined, cfg.min_rd, cfg.max_rd)


def compute_margin_factor(score_sets: Optional[List[str]]) -> float:
    """
    Computes a damped, bounded [0.85, 1.20] multiplier from set scores
    (e.g. ['6-3', '6-4']). Returns 1.0 if omitted or unparseable.
    """
    if not score_sets:
        return 1.0
    w_games = 0
    l_games = 0
    parsed = 0
    for s in score_sets:
        if not s:
            continue
        m = re.match(r"^\s*(\d{1,2})\s*[-:/]\s*(\d{1,2})\s*$", str(s))
        if not m:
            continue
        a, b = int(m.group(1)), int(m.group(2))
        if a == 0 and b == 0:
            continue
        w_games += a
        l_games += b
        parsed += 1
    if parsed == 0 or (w_games + l_games) == 0:
        return 1.0
    diff_ratio = abs(w_games - l_games) / float(w_games + l_games)
    return round(_clamp(0.88 + 0.30 * math.sqrt(diff_ratio), 0.85, 1.20), 4)


class Glicko2Engine:
    """Core Prometheus Glicko-2 rating engine (singles & doubles)."""

    def __init__(self, config: Optional[Glicko2Config] = None):
        self.cfg = config or DEFAULT_CONFIG

    @staticmethod
    def _g(phi: float) -> float:
        return 1.0 / math.sqrt(1.0 + 3.0 * (phi * phi) / (math.pi * math.pi))

    @staticmethod
    def _E(mu: float, opp_mu: float, opp_phi: float) -> float:
        g_val = Glicko2Engine._g(opp_phi)
        exponent = _clamp(-g_val * (mu - opp_mu), -50.0, 50.0)
        return 1.0 / (1.0 + math.exp(exponent))

    def _compute_new_volatility(self, phi: float, vol: float, v: float, delta: float) -> float:
        a = math.log(vol * vol)
        tau = self.cfg.tau
        tau_sq = tau * tau

        def f(x: float) -> float:
            ex = math.exp(_clamp(x, -40.0, 40.0))
            num = ex * (delta * delta - phi * phi - v - ex)
            den = 2.0 * math.pow(phi * phi + v + ex, 2)
            return (num / den) - (x - a) / tau_sq

        A = a
        if delta * delta > phi * phi + v:
            B = math.log(delta * delta - phi * phi - v)
        else:
            k = 1
            while k < 100 and f(a - k * tau) < 0:
                k += 1
            B = a - k * tau

        fA = f(A)
        fB = f(B)

        for _ in range(100):
            if abs(B - A) < 1e-6 or abs(fB - fA) < 1e-12:
                break
            C = A + (A - B) * fA / (fB - fA)
            fC = f(C)
            if fC * fB <= 0:
                A = B
                fA = fB
            else:
                fA = fA / 2.0
            B = C
            fB = fC

        return _clamp(math.exp(A / 2.0), self.cfg.min_vol, self.cfg.max_vol)

    def update_rating(
        self,
        rating: float,
        rd: float,
        vol: float,
        results: List[Dict[str, float]],
        *,
        enforce_bounds: bool = True,
    ) -> Dict[str, float]:
        """Standard Glicko-2 update with optional match weight & Team-vs-Team effective rating."""
        cfg = self.cfg
        r_clean, d_clean, v_clean = (
            _sanitize_player(rating, rd, vol, cfg)
            if enforce_bounds
            else (float(rating), float(rd), float(vol))
        )
        mu = (r_clean - cfg.default_rating) / GLICKO_SCALE
        phi = d_clean / GLICKO_SCALE

        if not results:
            phi_prime = math.sqrt(phi * phi + v_clean * v_clean)
            new_rd = GLICKO_SCALE * phi_prime
            if enforce_bounds:
                new_rd = _clamp(new_rd, cfg.min_rd, cfg.max_rd)
            return {"rating": cfg.default_rating + GLICKO_SCALE * mu, "rd": new_rd, "vol": v_clean}

        v_inv = 0.0
        delta_num = 0.0

        for res in results:
            m_mu = (float(res["rating"]) - cfg.default_rating) / GLICKO_SCALE
            m_phi = float(res["rd"]) / GLICKO_SCALE
            w = float(res.get("weight", 1.0))
            if w <= 0:
                continue
            eff_mu = (
                (float(res["effective_rating"]) - cfg.default_rating) / GLICKO_SCALE
                if res.get("effective_rating") is not None
                else mu
            )
            g = self._g(m_phi)
            e = self._E(eff_mu, m_mu, m_phi)
            outcome = _clamp(float(res["outcome"]), 0.0, 1.0)
            v_inv += w * (g * g * e * (1.0 - e))
            delta_num += w * g * (outcome - e)

        if v_inv <= 1e-12:
            return {"rating": r_clean, "rd": d_clean, "vol": v_clean}

        v = 1.0 / v_inv
        delta = v * delta_num

        new_vol = self._compute_new_volatility(phi, v_clean, v, delta)
        phi_star = math.sqrt(phi * phi + new_vol * new_vol)
        new_phi = 1.0 / math.sqrt(1.0 / (phi_star * phi_star) + 1.0 / v)
        new_mu = mu + new_phi * new_phi * delta_num

        new_rating = cfg.default_rating + GLICKO_SCALE * new_mu
        new_rd = GLICKO_SCALE * new_phi

        if enforce_bounds:
            new_rating = _clamp(new_rating, cfg.min_rating, cfg.max_rating)
            new_rd = _clamp(new_rd, cfg.min_rd, cfg.max_rd)
            new_vol = _clamp(new_vol, cfg.min_vol, cfg.max_vol)

        return {"rating": new_rating, "rd": new_rd, "vol": new_vol}

    def update_match(
        self,
        team_a: List[Dict[str, float]],
        team_b: List[Dict[str, float]],
        outcome_a: float,
        *,
        match_weight: float = 1.0,
        score_sets: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Updates a full Singles (1v1) or Doubles (2v2) match using Team-vs-Team
        expected win probability and Fridge Theory team strength.
        """
        if not team_a or not team_b:
            raise ValueError("Both teams must have at least 1 player.")

        cfg = self.cfg

        def _prep(players: List[Dict[str, float]]) -> List[Tuple[float, float, float]]:
            out = []
            for p in players:
                r, d, v = _sanitize_player(
                    p.get("rating", cfg.default_rating),
                    p.get("rd", cfg.default_rd),
                    p.get("vol", cfg.default_vol),
                    cfg,
                )
                days = float(p.get("days_inactive", 0.0) or 0.0)
                if days > cfg.inactivity_grace_days:
                    d = apply_inactivity_decay(d, v, days, cfg)
                out.append((r, d, v))
            return out

        prep_a = _prep(team_a)
        prep_b = _prep(team_b)

        rating_a = compute_team_rating([x[0] for x in prep_a], cfg.weak_partner_weight, cfg)
        rd_a = compute_team_rd([x[0] for x in prep_a], [x[1] for x in prep_a], cfg.weak_partner_weight, cfg)
        rating_b = compute_team_rating([x[0] for x in prep_b], cfg.weak_partner_weight, cfg)
        rd_b = compute_team_rd([x[0] for x in prep_b], [x[1] for x in prep_b], cfg.weak_partner_weight, cfg)

        margin_w = compute_margin_factor(score_sets)
        eff_weight = round(_clamp(float(match_weight) * margin_w, cfg.min_match_weight, cfg.max_match_weight), 4)

        out_a = _clamp(float(outcome_a), 0.0, 1.0)
        out_b = 1.0 - out_a

        expected_a = self._E(
            (rating_a - cfg.default_rating) / GLICKO_SCALE,
            (rating_b - cfg.default_rating) / GLICKO_SCALE,
            rd_b / GLICKO_SCALE,
        )

        updated_a = [
            self.update_rating(
                r, d, v,
                [{"rating": rating_b, "rd": rd_b, "outcome": out_a, "weight": eff_weight, "effective_rating": rating_a}],
            )
            for (r, d, v) in prep_a
        ]
        updated_b = [
            self.update_rating(
                r, d, v,
                [{"rating": rating_a, "rd": rd_a, "outcome": out_b, "weight": eff_weight, "effective_rating": rating_b}],
            )
            for (r, d, v) in prep_b
        ]

        return {
            "team_a": updated_a,
            "team_b": updated_b,
            "meta": {
                "team_a_rating_before": round(rating_a, 2),
                "team_b_rating_before": round(rating_b, 2),
                "expected_win_prob_a": round(expected_a, 4),
                "effective_weight": eff_weight,
            },
        }
