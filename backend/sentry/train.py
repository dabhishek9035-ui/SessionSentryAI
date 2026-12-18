"""Train exclusively on synthetic normal windows. This is not accuracy evidence."""

import argparse
import os
import pickle
from pathlib import Path
from random import Random

from .risk import FEATURES, VERSION, signature


def normal(rng):
    n = rng.randint(1, 13)
    return dict(
        actions=n,
        categories=rng.randint(1, min(n, 4)),
        error_ratio=0,
        elapsed=rng.randint(n, 3600),
        changes=int(rng.random() < 0.05),
        new_browser=int(rng.random() < 0.08),
        new_export=int(rng.random() < 0.05),
        direct_export=int(rng.random() < 0.03),
    )


def train(path, key):
    from sklearn.ensemble import IsolationForest

    rng = Random(42)

    def matrix(size):
        return [[row[k] for k in FEATURES] for row in (normal(rng) for _ in range(size))]

    forest = IsolationForest(n_estimators=100, random_state=42).fit(matrix(1500))
    reference = sorted(map(float, -forest.score_samples(matrix(500))))
    artifact = dict(features=FEATURES, version=VERSION, model=forest, reference=reference)
    payload = pickle.dumps(artifact, protocol=5)
    Path(path).write_bytes(signature(key, payload) + payload)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output")
    train(parser.parse_args().output, os.environ["SESSION_HMAC_KEY"])
