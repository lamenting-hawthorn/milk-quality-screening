"""Multivariate residual anomaly scorers (model b).

They score a farmer-day vector of standardised residuals (fat, SNF, CLR, volume),
fitted only on earlier days, and report the result as a normal-equivalent z so
it can be compared with the explainable rule score. scikit-learn is optional:
without it, Mahalanobis falls back to a winsorised numpy covariance and the
Isolation Forest backend is unavailable.
"""

from __future__ import annotations

from statistics import NormalDist

import numpy as np

try:  # optional extra: pip install "milk-quality-screening[ml]"
    from sklearn.covariance import MinCovDet
    from sklearn.ensemble import IsolationForest

    HAVE_SKLEARN = True
except ImportError:  # pragma: no cover - exercised only when sklearn is absent
    HAVE_SKLEARN = False

_ND = NormalDist()


def chi2_to_z(d2: np.ndarray, k: int) -> np.ndarray:
    """Wilson-Hilferty normal approximation of a chi-square(k) upper tail."""
    d2 = np.maximum(d2, 1e-12)
    return ((d2 / k) ** (1 / 3) - (1 - 2 / (9 * k))) / np.sqrt(2 / (9 * k))


class RobustMahalanobis:
    name = "mahalanobis"

    def __init__(self, seed: int = 0):
        self.seed = seed
        self.loc = None
        self.prec = None
        self.k = 0

    def fit(self, X: np.ndarray) -> None:
        X = np.clip(X, -6, 6)
        self.k = X.shape[1]
        if HAVE_SKLEARN and len(X) > 20 * self.k:
            mcd = MinCovDet(support_fraction=0.8, random_state=self.seed).fit(X)
            self.loc, cov = mcd.location_, mcd.covariance_
        else:
            self.loc = np.median(X, axis=0)
            cov = np.cov(np.clip(X, self.loc - 3, self.loc + 3), rowvar=False)
        cov = 0.9 * cov + 0.1 * np.diag(np.diag(cov))  # shrink toward diagonal for stability
        self.prec = np.linalg.pinv(cov)

    def score(self, X: np.ndarray) -> np.ndarray:
        if self.prec is None:
            return np.zeros(len(X))
        diff = np.clip(X, -10, 10) - self.loc
        d2 = np.einsum("ij,jk,ik->i", diff, self.prec, diff)
        return chi2_to_z(d2, self.k)


class IsolationForestScorer:
    name = "iforest"

    def __init__(self, seed: int = 0):
        if not HAVE_SKLEARN:
            raise RuntimeError("the iforest backend needs scikit-learn: pip install 'milk-quality-screening[ml]'")
        self.seed = seed
        self.model = None
        self.train_scores = None

    def fit(self, X: np.ndarray) -> None:
        self.model = IsolationForest(n_estimators=100, max_samples=min(4096, len(X)), random_state=self.seed, n_jobs=1)
        self.model.fit(np.clip(X, -8, 8))
        self.train_scores = np.sort(-self.model.score_samples(np.clip(X, -8, 8)))

    def score(self, X: np.ndarray) -> np.ndarray:
        if self.model is None:
            return np.zeros(len(X))
        raw = -self.model.score_samples(np.clip(X, -8, 8))
        # empirical upper-tail probability under the training scores -> normal-equivalent z
        p = (len(self.train_scores) - np.searchsorted(self.train_scores, raw, side="left") + 1) / (
            len(self.train_scores) + 2
        )
        return np.array([_ND.inv_cdf(1 - min(max(v, 1e-9), 0.5)) for v in p])


def make_scorer(backend: str, seed: int = 0):
    if backend == "none":
        return None
    if backend == "mahalanobis":
        return RobustMahalanobis(seed)
    if backend == "iforest":
        return IsolationForestScorer(seed)
    raise ValueError(f"unknown multivariate backend {backend!r}; use none, mahalanobis or iforest")
