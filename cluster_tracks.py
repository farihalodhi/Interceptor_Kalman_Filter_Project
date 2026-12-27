"""Cluster flight tracks: python cluster_tracks.py

Fits K-Means on TRAIN_SEEDS flights, chooses k by silhouette score, and checks
the clusters against the hidden behaviour labels on unseen TEST_SEEDS flights.
"""
import csv
import json
from itertools import product

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.mixture import GaussianMixture

from core import config as c
from core.tracks import (BEHAVIOURS, FEATURE_NAMES, MODEL_PATH,
                         TrackClusterer, behaviour_flight, track_of)

K_VALUES = range(2, 9)


def dataset(seeds, noise=None):
    rows, labels = [], []
    for seed, kind in product(seeds, BEHAVIOURS):
        rng = np.random.default_rng([seed, list(BEHAVIOURS).index(kind)])
        level = rng.uniform(5, 40) if noise is None else noise
        rows.append(track_of(behaviour_flight(kind, seed), level, seed))
        labels.append(kind)
    return np.array(rows), np.array(labels)


def name_of(centre):
    """Name a cluster from its centre's features, not from the labels."""
    speed, mean_turn, _, _, climb = centre
    if climb > 0.3:
        return "climbing"
    if mean_turn > 0.25:
        return "weaving"
    return "sprinting" if speed > 160 else "cruising"


def main():
    x, labels = dataset(list(c.TRAIN_SEEDS)[:250])
    mean, scale = x.mean(0), x.std(0)
    z = (x - mean) / scale
    models = {k: KMeans(k, n_init=10, random_state=0).fit(z) for k in K_VALUES}
    scores = {k: silhouette_score(z, m.labels_) for k, m in models.items()}
    k = max(scores, key=scores.get)
    for n, s in scores.items():
        print(f"k={n}  silhouette {s:.3f}")
    print("chosen k =", k)

    others = {"K-Means": models[k].labels_,
              "Gaussian mixture": GaussianMixture(
                  k, n_init=5, random_state=0).fit_predict(z),
              "Agglomerative": AgglomerativeClustering(k).fit_predict(z)}
    centres = models[k].cluster_centers_
    with open(MODEL_PATH, "w") as f:
        json.dump({"features": FEATURE_NAMES, "mean": mean.tolist(),
                   "scale": scale.tolist(), "centres": centres.tolist(),
                   "names": [name_of(m) for m in centres * scale + mean]},
                  f, indent=1)

    model = TrackClusterer()
    with open("results/clustering.csv", "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["measure", "setting", "value"])
        out.writerows(("silhouette", f"k={n}", f"{s:.3f}")
                      for n, s in scores.items())
        for name, found in others.items():
            ari = adjusted_rand_score(labels, found)
            out.writerow(("ARI train", name, f"{ari:.3f}"))
            print(f"{name}: adjusted Rand index {ari:.3f}")
        for noise in (15, 40, 60, 80, 100):
            tx, tl = dataset(list(c.TEST_SEEDS), noise)
            ari = adjusted_rand_score(tl, [model.classify(r) for r in tx])
            out.writerow(("ARI test", f"noise={noise}", f"{ari:.3f}"))
            print(f"unseen flights, noise {noise}: ARI {ari:.3f}")

    flat = PCA(2).fit_transform(z)
    plt.figure(figsize=(9, 4))
    for i, (title, colour) in enumerate((("K-Means clusters", models[k].labels_),
                                         ("Hidden behaviour", np.unique(
                                             labels, return_inverse=True)[1]))):
        plt.subplot(1, 2, i + 1)
        plt.scatter(*flat.T, c=colour, s=8, cmap="tab10", vmin=0, vmax=9)
        plt.title(title)
        plt.xlabel("PCA 1")
        plt.ylabel("PCA 2")
    plt.tight_layout()
    plt.savefig("results/clusters.png", dpi=150)


if __name__ == "__main__":
    main()
