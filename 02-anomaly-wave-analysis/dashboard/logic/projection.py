"""全体モデルから表示用の座標だけを作る。分類・フィルターには使用しない。"""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.manifold import smacof
from sklearn.metrics import pairwise_distances

from ..data_logic import ITEM

SEED = 42
METHODS = ("PCA", "MDS", "UMAP")


@dataclass
class Projection:
    points: pd.DataFrame
    ratios: pd.DataFrame | None = None
    loadings: pd.DataFrame | None = None
    stress: float | None = None

    def visible(self, items):
        return items.merge(
            self.points.reset_index(), on=ITEM, how="left", validate="1:1"
        )


def project(model, method):
    z = model.scaled
    if z.empty or not model.manhattan.any():
        raise ValueError("全体で異なる特徴量を持つ集約が2件以上必要です。")
    ratios = loadings = stress = None
    if method == "PCA":
        pca = PCA(svd_solver="full")
        scores = pca.fit_transform(z)
        xy = np.zeros((len(z), 2))
        xy[:, : min(2, scores.shape[1])] = scores[:, :2]
        names = [f"PC{i + 1}" for i in range(scores.shape[1])]
        ratios = pd.DataFrame(
            {
                "寄与率": pca.explained_variance_ratio_,
                "累積寄与率": pca.explained_variance_ratio_.cumsum(),
            },
            index=names,
        )
        # 各入力列と主成分得点の相関。定数やゼロ分散の軸には値を付けない。
        loadings = pd.DataFrame(index=z.columns)
        for j, name in enumerate(names[:2]):
            if pca.explained_variance_[j] > pca.explained_variance_[0] * 1e-14:
                loadings[name] = z.corrwith(pd.Series(scores[:, j], index=z.index))
    elif method == "MDS":
        xy, _ = smacof(
            model.manhattan,
            metric=True,
            n_components=2,
            n_init=2,
            random_state=SEED,
            n_jobs=1,
            max_iter=300,
            eps=1e-6,
        )
        # Kruskal Stress-1。分母は投影後の点間距離の二乗和。
        projected = pairwise_distances(xy)
        stress = float(
            np.linalg.norm(model.manhattan - projected) / np.linalg.norm(projected)
        )
    elif method == "UMAP":
        if len(z) < 4 or len(z.drop_duplicates()) < 3:
            raise ValueError(
                "UMAPには全体で4集約以上、異なる特徴量が3種類以上必要です。"
            )
        from umap import UMAP

        xy = UMAP(
            compatibility_layout=True,
            metric="precomputed",
            n_neighbors=min(15, len(z) - 1),
            min_dist=0.1,
            random_state=SEED,
            n_jobs=1,
            init="random",
        ).fit_transform(model.manhattan.copy())
    else:
        raise ValueError("未対応の投影方法です。")
    if not np.isfinite(xy).all():
        raise ValueError("座標を算出できませんでした。別の手法を選択してください。")
    points = pd.DataFrame(xy, index=z.index, columns=["x", "y"]).join(
        z.add_prefix("scaled_")
    )
    return Projection(points, ratios, loadings, stress)
