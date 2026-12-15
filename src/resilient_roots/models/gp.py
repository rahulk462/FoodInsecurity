"""Phase 5: genomic prediction models and cross-validation.

Data: one yield per hybrid x environment (Phase 2), SNP dosages (Phase 3) and
portable environmental covariates (Phase 4). Models (D-501..D-503):

* ``env_mean``    environment mean only (new env: grand mean of training)
* ``hybrid_mean`` environment mean + the hybrid's average deviation in training
* ``A_gblup``     environment mean + ridge on all SNPs (marker form of GBLUP)
* ``B_gblup_ec``  A, with the environment mean of a *new* environment predicted
                  from its covariates (identical to A in known environments)
* ``C_reaction``  B + genomic x environment reaction norm: SNP principal
                  components x covariates, so each hybrid gets its own slope on
                  heat, drought and season length (Jarquin et al. 2014, feature form)

Ridge is solved by normal equations with block penalties. The SNP block is
built at hybrid level (Z' diag(n) Z) so ~100k rows cost no more than ~6k.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from resilient_roots.config import Crop

EC_FEATURES = ["heat_days_flower", "tmax_flower_c", "water_deficit_mm", "gdd_season", "precip_flower_mm"]
N_PC = 50
CV_SCHEMES = {"CV1": "new hybrids, known environments",
              "CV0": "known hybrids, new environments (held-out years)",
              "CV00": "new hybrids in new environments"}
MODELS = ["env_mean", "hybrid_mean", "A_gblup", "B_gblup_ec", "C_reaction"]


# ------------------------------------------------------------------ data
def load(crop: Crop):
    d = crop.processed_dir
    he = pd.read_parquet(d / "hybrid_env.parquet")
    st = pd.read_parquet(d / "env_stress.parquet")
    he = he[he["env"].isin(st.loc[st["stress_index"].notna(), "env"])]
    dos = pd.read_parquet(d / "genomics" / "dosage.parquet")
    hyb = pd.Index(sorted(set(he["hybrid"]) & set(dos.index)))
    he = he[he["hybrid"].isin(hyb)].reset_index(drop=True)
    X = dos.loc[hyb].to_numpy(np.float64, copy=True)
    X -= X.mean(0)
    # Scale so that a unit penalty means the same thing whatever the SNP count.
    X /= np.sqrt(X.shape[1])
    U, S, _ = np.linalg.svd(X, full_matrices=False)
    P = U[:, :N_PC] * S[:N_PC]
    P /= P.std(0)
    P /= np.sqrt(N_PC)
    envs = st.set_index("env").loc[sorted(he["env"].unique())]
    W = envs[EC_FEATURES]
    w_mu, w_sd = W.mean(), W.std()
    Wz = ((W - w_mu) / w_sd).to_numpy()
    hi = pd.Series(np.arange(len(hyb)), index=hyb)
    ei = pd.Series(np.arange(len(envs)), index=envs.index)
    data = {
        "y": he["yield_mg_ha"].to_numpy(), "h": hi[he["hybrid"]].to_numpy(), "e": ei[he["env"]].to_numpy(),
        "year": he["year"].to_numpy(), "X": X, "P": P, "W": Wz, "hybrids": hyb, "envs": envs.index,
        "ec_scaling": {"mean": w_mu.to_dict(), "sd": w_sd.to_dict()},
    }
    return data


# ------------------------------------------------------------------ fitting
def env_means(y, e, n_env):
    s = np.bincount(e, y, minlength=n_env)
    c = np.bincount(e, minlength=n_env)
    with np.errstate(invalid="ignore"):
        return s / c, c


def fit_env_ec(mu_env, W, mask, lam=1.0):
    """Ridge of environment means on covariates (environments in ``mask`` only)."""
    Wm = W[mask]
    ym = mu_env[mask]
    b0 = ym.mean()
    A = Wm.T @ Wm + lam * np.eye(W.shape[1])
    b = np.linalg.solve(A, Wm.T @ (ym - b0))
    return b0, b


def _blocks(d, idx, r, with_ge: bool):
    """X'X and X'r for rows idx with residual r (deviation from env mean)."""
    h, e = d["h"][idx], d["e"][idx]
    nh = len(d["hybrids"])
    n = np.bincount(h, minlength=nh).astype(float)
    Xs = d["X"]
    XtX = (Xs * n[:, None]).T @ Xs
    Xtr = Xs.T @ np.bincount(h, r, minlength=nh)
    if not with_ge:
        return XtX, Xtr
    Q = (d["P"][h][:, :, None] * d["W"][e][:, None, :]).reshape(len(idx), -1)
    QtQ = Q.T @ Q
    Qtr = Q.T @ r
    # cross block: sum over rows of x_h q_row' = X' (per-hybrid sum of q)
    Qsum = np.zeros((nh, Q.shape[1]))
    np.add.at(Qsum, h, Q)
    XtQ = Xs.T @ Qsum
    top = np.hstack([XtX, XtQ])
    bot = np.hstack([XtQ.T, QtQ])
    return np.vstack([top, bot]), np.concatenate([Xtr, Qtr])


def solve(XtX, Xtr, lam_vec):
    A = XtX.copy()
    A[np.diag_indices_from(A)] += lam_vec
    return np.linalg.solve(A, Xtr)


def predict_dev(d, beta, h, e, with_ge: bool):
    p = d["X"][h] @ beta[: d["X"].shape[1]]
    if with_ge:
        g = beta[d["X"].shape[1]:].reshape(N_PC, -1)  # (pc, ec)
        p += np.einsum("ij,jk,ik->i", d["P"][h], g, d["W"][e])
    return p


def within_env_r(y, p, e, min_n=20):
    out = []
    for k in np.unique(e):
        m = e == k
        if m.sum() >= min_n and np.std(p[m]) > 0 and np.std(y[m]) > 0:
            out.append(np.corrcoef(y[m], p[m])[0, 1])
    return float(np.mean(out)) if out else np.nan, len(out)


LAM_G_GRID = [0.3, 1, 3, 10, 30]
LAM_GE_GRID = [3, 10, 30, 100, 300]


def _tune(d, tr, n_env, rng):
    """Pick penalties on an inner split of the training rows (by hybrid)."""
    hyb = np.unique(d["h"][tr])
    val_h = rng.choice(hyb, size=len(hyb) // 5, replace=False)
    inner_va = tr[np.isin(d["h"][tr], val_h)]
    inner_tr = tr[~np.isin(d["h"][tr], val_h)]
    mu, _ = env_means(d["y"][inner_tr], d["e"][inner_tr], n_env)
    r = d["y"][inner_tr] - mu[d["e"][inner_tr]]
    yv = d["y"][inner_va] - mu[d["e"][inner_va]]
    XtX, Xtr = _blocks(d, inner_tr, r, True)
    p = d["X"].shape[1]
    best_g, best = None, -np.inf
    for lg in LAM_G_GRID:
        b = solve(XtX[:p, :p], Xtr[:p], np.full(p, lg))
        s = within_env_r(yv, predict_dev(d, b, d["h"][inner_va], d["e"][inner_va], False), d["e"][inner_va])[0]
        if s > best:
            best, best_g = s, lg
    best_ge, best_c = None, -np.inf
    for lge in LAM_GE_GRID:
        lam = np.concatenate([np.full(p, best_g), np.full(XtX.shape[0] - p, lge)])
        b = solve(XtX, Xtr, lam)
        s = within_env_r(yv, predict_dev(d, b, d["h"][inner_va], d["e"][inner_va], True), d["e"][inner_va])[0]
        if s > best_c:
            best_c, best_ge = s, lge
    return best_g, best_ge


def fit_predict(d, tr, te, lam_g, lam_ge):
    n_env = len(d["envs"])
    y, h, e = d["y"], d["h"], d["e"]
    mu, cnt = env_means(y[tr], e[tr], n_env)
    known_env = cnt > 0
    grand = y[tr].mean()
    b0, bec = fit_env_ec(mu, d["W"], known_env)
    mu_ec = b0 + d["W"] @ bec
    mu_known = np.where(known_env, mu, grand)
    mu_b = np.where(known_env, mu, mu_ec)
    r = y[tr] - mu[e[tr]]
    # hybrid-mean baseline
    nh = len(d["hybrids"])
    hs = np.bincount(h[tr], r, minlength=nh)
    hc = np.bincount(h[tr], minlength=nh)
    hdev = np.divide(hs, hc, out=np.zeros(nh), where=hc > 0)
    p = d["X"].shape[1]
    XtX, Xtr = _blocks(d, tr, r, True)
    bA = solve(XtX[:p, :p], Xtr[:p], np.full(p, lam_g))
    bC = solve(XtX, Xtr, np.concatenate([np.full(p, lam_g), np.full(XtX.shape[0] - p, lam_ge)]))
    ht, et = h[te], e[te]
    return {
        "env_mean": mu_known[et],
        "hybrid_mean": mu_known[et] + hdev[ht],
        "A_gblup": mu_known[et] + predict_dev(d, bA, ht, et, False),
        "B_gblup_ec": mu_b[et] + predict_dev(d, bA, ht, et, False),
        "C_reaction": mu_b[et] + predict_dev(d, bC, ht, et, True),
    }, (bA, bC, b0, bec)


def folds(d, scheme: str, k: int, rng):
    h, yr = d["h"], d["year"]
    hyb_fold = rng.permutation(len(d["hybrids"])) % k
    years = np.unique(yr)
    yfold_map = dict(zip(rng.permutation(years), np.arange(len(years)) % k))
    yr_fold = np.vectorize(yfold_map.get)(yr)
    hf = hyb_fold[h]
    for f in range(k):
        if scheme == "CV1":
            te = hf == f
            tr = ~te
        elif scheme == "CV0":
            te = yr_fold == f
            tr = ~te
        else:  # CV00
            te = (yr_fold == f) & (hf == f)
            tr = (yr_fold != f) & (hf != f)
        yield np.flatnonzero(tr), np.flatnonzero(te)


def cross_validate(crop: Crop, k: int = 5, seed: int = 2026, write: bool = True) -> dict:
    d = load(crop)
    rng = np.random.default_rng(seed)
    rows, tuned = [], {}
    for scheme in CV_SCHEMES:
        for f, (tr, te) in enumerate(folds(d, scheme, k, rng)):
            if scheme not in tuned:
                tuned[scheme] = _tune(d, tr, len(d["envs"]), rng)
            lg, lge = tuned[scheme]
            preds, _ = fit_predict(d, tr, te, lg, lge)
            yt, et = d["y"][te], d["e"][te]
            for m, p in preds.items():
                r, n_env = within_env_r(yt, p, et)
                rows.append({"scheme": scheme, "fold": f, "model": m, "r_within_env": r,
                             "rmse": float(np.sqrt(np.mean((yt - p) ** 2))),
                             "n_test": len(te), "n_test_envs": n_env})
            print(f"  {scheme} fold {f}: " + ", ".join(
                f"{x['model']} r={x['r_within_env']:.3f}" for x in rows[-len(preds):]))
    res = pd.DataFrame(rows)
    table = (res.groupby(["scheme", "model"], sort=False)
                .agg(r_within_env=("r_within_env", "mean"), r_sd=("r_within_env", "std"),
                     rmse=("rmse", "mean"))
                .reset_index())
    table["model"] = pd.Categorical(table["model"], MODELS, ordered=True)
    table = table.sort_values(["scheme", "model"])
    report = {"penalties": {s: {"lambda_g": v[0], "lambda_ge": v[1]} for s, v in tuned.items()},
              "n_rows": len(d["y"]), "n_hybrids": len(d["hybrids"]), "n_envs": len(d["envs"]),
              "ec_features": EC_FEATURES, "n_snp_pcs_for_gxe": N_PC}
    if write:
        out = crop.processed_dir / "models"
        out.mkdir(parents=True, exist_ok=True)
        res.to_csv(out / "cv_folds.csv", index=False)
        table.to_csv(out / "cv_results.csv", index=False)
        (out / "cv_report.json").write_text(json.dumps(report, indent=2))
    return {"report": report, "table": table, "folds": res}


def fit_final(crop: Crop, lam_g: float | None = None, lam_ge: float | None = None, write: bool = True) -> dict:
    """Fit Model C on every row; save what Phases 6-7 need to predict any hybrid anywhere."""
    d = load(crop)
    if lam_g is None:
        rep = json.loads((crop.processed_dir / "models" / "cv_report.json").read_text())
        lam_g, lam_ge = rep["penalties"]["CV1"]["lambda_g"], rep["penalties"]["CV1"]["lambda_ge"]
    allr = np.arange(len(d["y"]))
    _, (bA, bC, b0, bec) = fit_predict(d, allr, allr, lam_g, lam_ge)
    p = d["X"].shape[1]
    g_main = d["X"] @ bC[:p]
    gamma = bC[p:].reshape(N_PC, -1)
    slopes = d["P"] @ gamma  # hybrid x EC: yield change per +1 SD of each covariate
    hyb = pd.DataFrame(slopes, columns=[f"slope_{c}" for c in EC_FEATURES], index=d["hybrids"])
    hyb.insert(0, "g_main", g_main)
    hyb.insert(1, "g_main_A", d["X"] @ bA)
    resid = d["y"] - (b0 + d["W"] @ bec)[d["e"]]
    mu, _ = env_means(d["y"], d["e"], len(d["envs"]))
    fitted = mu[d["e"]] + predict_dev(d, bC, d["h"], d["e"], True)
    model = {"env_intercept": float(b0), "env_coef": dict(zip(EC_FEATURES, bec.tolist())),
             "ec_scaling": d["ec_scaling"], "lambda_g": lam_g, "lambda_ge": lam_ge,
             "env_mean_resid_sd": float(np.std(mu - (b0 + d["W"] @ bec))),
             "within_env_resid_sd": float(np.std(d["y"] - fitted)),
             "env_mean_r2": float(np.corrcoef(mu, b0 + d["W"] @ bec)[0, 1] ** 2)}
    if write:
        out = crop.processed_dir / "models"
        out.mkdir(parents=True, exist_ok=True)
        hyb.reset_index(names="hybrid").to_parquet(out / "hybrid_effects.parquet", index=False)
        dos = pd.read_parquet(crop.processed_dir / "genomics" / "dosage.parquet").columns
        pd.DataFrame({"snp": dos, "effect_main": bC[:p] / np.sqrt(p), "effect_A": bA / np.sqrt(p)}) \
            .to_parquet(out / "marker_effects.parquet", index=False)
        (out / "final_model.json").write_text(json.dumps(model, indent=2))
    return {"report": model, "hybrids": hyb, "resid_sd_rows": float(np.std(resid))}


def run(crop: Crop) -> dict:
    cv = cross_validate(crop)
    fin = fit_final(crop)
    print(cv["table"].to_string(index=False))
    return {"report": {**cv["report"], "final": fin["report"]}}
