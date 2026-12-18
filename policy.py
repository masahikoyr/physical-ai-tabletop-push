"""Portable NumPy inference for the fitted neural network."""
from pathlib import Path
import numpy as np

OUT = Path(__file__).resolve().parent / "results"


class Policy:
    def __init__(self, path=OUT/'policy.npz'):
        with np.load(path) as data:
            self.p = dict(data)

    def __call__(self, obs):
        p = self.p
        x = (obs-p['mean'])/p['scale']
        for layer in range(2):
            x = np.tanh(x @ p[f'w{layer}'] + p[f'b{layer}'])
        return (x @ p['w2'] + p['b2']) * 0.04


