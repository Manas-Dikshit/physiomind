"""Single-compartment respiratory mechanics: P = E*V + R*Vdot + P0 (ordinary least squares).

Valid only for airway-opening pressure during PASSIVE ventilation (no respiratory-muscle activity). That cannot be
verified from the file, so results carry the assumption. Intervals are analytic OLS intervals inflated for residual
autocorrelation. R and E are separable only if V and Vdot are not collinear.
"""
from __future__ import annotations

import numpy as np

from .signals import cumtrapz, flow_noise_sd

COUPLING_MAX = 0.9      # PROVISIONAL: |corr(V, Vdot)| above which R and E are treated as not separable
R2_MIN = 0.8            # PROVISIONAL: minimum fit quality for the linear model to be reported


def fit_mechanics(flow, vol, pres, fs):
    """flow in L/s, vol in L (or None -> integrated), pres in cmH2O. Returns a dict or {'fail': reason}."""
    n = len(flow)
    integrated = vol is None
    V0 = cumtrapz(flow - np.mean(flow), fs) if integrated else np.asarray(vol, float)
    V0 = V0 - np.mean(V0)
    t = (np.arange(n) / fs - n / (2 * fs))
    best = None
    for s in (+1, -1):                           # flow sign convention is not assumed: choose the physical one
        cols = [s * V0, s * flow, np.ones(n)] + ([t] if integrated else [])
        X = np.column_stack(cols)
        beta, *_ = np.linalg.lstsq(X, pres, rcond=None)
        if beta[0] > 0 and beta[1] > 0:
            res = pres - X @ beta
            r2 = 1 - float(np.sum(res ** 2) / np.sum((pres - pres.mean()) ** 2))
            if best is None or r2 > best[0]:
                best = (r2, s, X, beta, res)
    if best is None:
        return {"fail": "no sign convention gives positive resistance and elastance (model does not describe the pressure)"}
    r2, s, X, beta, res = best
    p = X.shape[1]
    rho1 = float(np.corrcoef(res[:-1], res[1:])[0, 1]) if n > 3 else 0.0
    n_eff = n * (1 - rho1) / (1 + rho1) if rho1 > 0 else n
    sigma2 = float(np.sum(res ** 2) / (n - p))
    se = np.sqrt(np.diag(sigma2 * np.linalg.inv(X.T @ X))) * np.sqrt(n / max(n_eff, p + 1))
    coupling = float(np.corrcoef(X[:, 0], X[:, 1])[0, 1])
    E, R = beta[0], beta[1]
    out = dict(r2=r2, sign=s, coupling=coupling, n_eff=float(n_eff), integrated=integrated,
               E=(float(E), float(E - 1.96 * se[0]), float(E + 1.96 * se[0])),
               R=(float(R), float(R - 1.96 * se[1]), float(R + 1.96 * se[1])),
               peep=float(beta[2]))
    # Errors-in-variables: noise in the flow regressor (shared with the integrated volume when volume is not measured)
    # biases R and E, which the analytic interval ignores. First order (nsr) if volume is integrated from the same noisy
    # flow, second order (nsr^2) if volume is measured separately. Widen by that fraction.
    nsr = flow_noise_sd(flow) / max(float(np.std(flow)), 1e-12)
    frac = nsr if integrated else nsr ** 2
    out["eiv_fraction"] = float(frac)
    for k in ("E", "R"):
        v, lo, hi = out[k]
        out[k] = (v, lo - frac * abs(v), hi + frac * abs(v))
    if out["E"][1] > 0:
        out["C"] = (float(1 / E), float(1 / out["E"][2]), float(1 / out["E"][1]))
    return out
