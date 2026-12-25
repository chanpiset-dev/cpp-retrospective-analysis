"""固定距離行列上の交互更新型 K-medoids と初期値感度。"""

from itertools import combinations

import numpy as np
from sklearn.metrics import adjusted_rand_score, silhouette_score


def _fit(distance, k, rng):
    # 距離に比例して異なる座標を選ぶ。重複する品番の重みは維持。
    centers = [rng.integers(len(distance))]
    while len(centers) < k:
        nearest = distance[:, centers].min(axis=1)
        centers.append(rng.choice(len(distance), p=nearest / nearest.sum()))
    centers = np.sort(centers)
    for _ in range(200):
        labels = distance[:, centers].argmin(axis=1)
        updated = centers.copy()
        for j, old in enumerate(centers):
            members = np.flatnonzero(labels == j)
            costs = distance[np.ix_(members, members)].sum(axis=1)
            best = costs.argmin()
            if costs[best] < costs[members == old].item():
                updated[j] = members[best]
        if np.array_equal(updated, centers):
            return centers, labels, distance[:, centers].min(axis=1).sum()
        centers = np.sort(updated)
    raise RuntimeError("K-medoids が200回で収束しませんでした")


def evaluate(distance, k, seed, restarts):
    runs = [
        _fit(distance, k, np.random.default_rng([seed, k, i])) for i in range(restarts)
    ]
    centers, labels, cost = min(runs, key=lambda run: run[2])
    stability = np.mean(
        [adjusted_rand_score(a[1], b[1]) for a, b in combinations(runs, 2)]
    )
    return (
        centers,
        labels,
        {
            "k": k,
            "loss": cost,
            "min_items": np.bincount(labels).min(),
            "silhouette": silhouette_score(distance, labels, metric="precomputed"),
            "stability": stability,
        },
    )
