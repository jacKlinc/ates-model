"""GBM that predicts for a neutral mapper: bias features missing at
prediction (as in ates_model.external) are filled with 0."""
import numpy as np

from ates_model.models import GBM

BIAS = ("bias_ge2", "bias_ge3")


class NeutralGBM(GBM):
    def predict_proba(self, X):
        n = len(next(iter(X.values())))
        X = {**{b: np.zeros(n, np.float32) for b in BIAS}, **X}
        return super().predict_proba(X)
