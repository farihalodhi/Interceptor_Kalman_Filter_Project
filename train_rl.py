"""Train and choose the firing policies: python train_rl.py

Training uses random flights from TRAIN_SEEDS. Every setting (threshold, miss
penalty, discount, probability) is chosen on the game's paths with TUNE_SEEDS, by one
rule for all methods: the highest hit rate among settings that keep at least
90% of the hits of a turret that always fires.
"""
import csv
import json
from itertools import product

import numpy as np
import torch
from sklearn.linear_model import LogisticRegression
from torch import nn

from core import config as c
from core import firing as f
from core.entities import PATTERNS
from core.episodes import cooldown_frames, play, record
from core.flights import RandomDrone
from experiments3d import NOISE_LEVELS

FLIGHTS = 1500
KEEP = 0.90                      # share of always-fire hits to keep
GAMMAS = (0.97, 0.99)            # discount per frame
PENALTIES = (0.05, 0.1, 0.15, 0.25, 0.4, 0.6)     # cost of a miss; a hit earns 1
TIMES = (0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.35, 1.5, 1.75, 2.0)
MINIMUMS = (0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.5)


def training_data():
    seeds = list(c.TRAIN_SEEDS)[:FLIGHTS]
    episodes = []
    for i, seed in enumerate(seeds):
        noise = np.random.default_rng(seed).uniform(5, 110)
        episodes.append(record(noise, seed, drone=RandomDrone(seed)))
        if (i + 1) % 250 == 0:
            print(f"recorded {i + 1}/{len(seeds)} training flights", flush=True)
    return episodes


def flatten(episodes):
    """All frames in one table, with the index where each flight ends."""
    rows = np.vstack([e.rows for e in episodes])
    hits = np.concatenate([e.hits for e in episodes])
    ends = np.cumsum([len(e.rows) for e in episodes])
    end_of = np.repeat(ends, [len(e.rows) for e in episodes])
    return rows, hits, ends, end_of


def q_learning(data, penalty, gamma, episodes=40000, alpha=0.05, seed=0):
    rows, hits, ends, _ = data
    states = f.QTable.states(rows).tolist()
    hits = hits.tolist()
    starts = [0] + ends[:-1].tolist()
    q = np.zeros((int(np.prod(f.QTable.SHAPE)), 2)).tolist()
    rng = np.random.default_rng(seed)
    cooldown = cooldown_frames()
    later = gamma ** cooldown
    for n in range(episodes):
        epsilon = max(0.05, 1 - n / (episodes * 0.5))
        rate = alpha if n < episodes / 2 else alpha / 5
        k = int(rng.integers(len(ends)))
        i, end = starts[k], int(ends[k])
        random = rng.random((end - i, 2)).tolist()
        first = i
        while i < end:
            s = states[i]
            explore, coin = random[i - first]
            fire = coin < 0.5 if explore < epsilon else q[s][1] > q[s][0]
            if fire:
                nxt, discount = i + cooldown, later
                reward = 1.0 if hits[i] else -penalty
            else:
                nxt, discount, reward = i + 1, gamma, 0.0
            future = max(q[states[nxt]]) if nxt < end else 0.0
            q[s][fire] += rate * (reward + discount * future - q[s][fire])
            i = nxt
    return np.array(q)


def network():
    return nn.Sequential(nn.Linear(len(f.FEATURES), 64), nn.ReLU(),
                         nn.Linear(64, 64), nn.ReLU(), nn.Linear(64, 2))


def dqn(data, penalty, gamma, steps=15000, batch=256, seed=0):
    """Double DQN. Every sampled frame trains both actions, hold and fire."""
    rows, hits, _, end_of = data
    torch.manual_seed(seed)
    x = torch.tensor(rows, dtype=torch.float32)
    hit = torch.tensor(hits)
    end_of = torch.tensor(end_of)
    online, target = network(), network()
    target.load_state_dict(online.state_dict())
    optimiser = torch.optim.Adam(online.parameters(), lr=2e-3)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimiser, steps)
    cooldown = cooldown_frames()
    discount = torch.tensor([gamma, gamma ** cooldown])     # hold, fire
    for step in range(steps):
        i = torch.randint(len(x), (batch,))
        nxt = torch.stack([i + 1, i + cooldown], 1)
        alive = nxt < end_of[i, None]
        nxt = torch.where(alive, nxt, i[:, None])
        reward = torch.stack([torch.zeros(batch),
                              torch.where(hit[i], 1.0, -penalty)], 1)
        with torch.no_grad():
            best = online(x[nxt]).argmax(2, keepdim=True)
            future = target(x[nxt]).gather(2, best)[:, :, 0]
            goal = reward + discount * future * alive
        loss = nn.functional.mse_loss(online(x[i]), goal)
        optimiser.zero_grad()
        loss.backward()
        optimiser.step()
        schedule.step()
        if step % 200 == 0:
            target.load_state_dict(online.state_dict())
    return [(m.weight.detach().numpy().tolist(),
             m.bias.detach().numpy().tolist())
            for m in online if isinstance(m, nn.Linear)]


def score(groups, policy):
    """Mean over conditions of (hit rate %, hits, shots)."""
    out = []
    for episodes in groups.values():
        results = [play(e, policy) for e in episodes]
        hits, shots = map(sum, zip(*results))
        out.append((100 * hits / max(shots, 1), hits, shots))
    return np.mean(out, axis=0)


def main():
    torch.set_num_threads(1)
    episodes = training_data()
    data = flatten(episodes)
    rows, hits = data[0], data[1]
    print(f"{len(rows)} frames, {100 * hits.mean():.1f}% of shots would hit")

    print("recording tuning flights...", flush=True)
    tune = {(p, n): [record(n, s, p) for s in c.TUNE_SEEDS]
            for p, n in product(PATTERNS, NOISE_LEVELS)}

    logistic = LogisticRegression(max_iter=3000).fit(f.expand(rows), hits)
    candidates = [("always", None, {})]
    candidates += [("rule", t, {"max_time": t}) for t in TIMES]
    candidates += [("classifier", p, {
        "weights": logistic.coef_[0].tolist(),
        "bias": float(logistic.intercept_[0]), "minimum": p})
        for p in MINIMUMS]
    for penalty, gamma in product(PENALTIES, GAMMAS):
        print(f"Q-learning and DQN, penalty {penalty}, gamma {gamma}...",
              flush=True)
        setting = f"penalty={penalty} gamma={gamma}"
        candidates.append(("qtable", setting, {
            "q": q_learning(data, penalty, gamma).tolist()}))
        candidates.append(("dqn", setting, {
            "layers": dqn(data, penalty, gamma)}))

    always = score(tune, f.AlwaysFire())
    chosen, table = {}, []
    for kind, setting, params in candidates:
        policy = f.AlwaysFire() if kind == "always" else f.KINDS[kind](**params)
        rate, got, shots = score(tune, policy)
        kept = got / always[1]
        table.append((kind, setting, f"{rate:.2f}", f"{got:.2f}",
                      f"{shots:.2f}", f"{kept:.3f}"))
        if kind != "always" and kept >= KEEP:
            if kind not in chosen or rate > chosen[kind][0]:
                chosen[kind] = (rate, setting, params)
    with open("results/rl_tuning.csv", "w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["policy", "setting", "hit_rate", "hits", "shots",
                         "hits_kept"])
        writer.writerows(table)
    for row in table:
        print(*row, sep="  ")
    missing = set(f.KINDS) - set(chosen)
    if missing:
        print("No setting kept enough hits for:", ", ".join(sorted(missing)))
    for kind, (rate, setting, _) in chosen.items():
        print(f"chosen {kind}: {setting} (hit rate {rate:.1f}%)")
    with open(f.MODEL_PATH, "w") as out:
        json.dump({kind: params for kind, (_, _, params) in chosen.items()},
                  out)
    seed_check(data, tune, chosen, always[1])


def seed_check(data, tune, chosen, always_hits):
    """How much does RL depend on the random seed? (tuning flights only)"""
    out_rows = []
    for penalty, gamma in product(PENALTIES, GAMMAS):
        setting = f"penalty={penalty} gamma={gamma}"
        for kind, train, make, key in (
                ("qtable", q_learning, f.QTable, "q"),
                ("dqn", dqn, f.DQN, "layers")):
            if kind not in chosen or chosen[kind][1] != setting:
                continue
            for seed in range(5):
                model = (chosen[kind][2][key] if seed == 0 else
                         train(data, penalty, gamma, seed=seed))
                rate, hits, shots = score(tune, make(model))
                out_rows.append((kind, seed, f"{rate:.2f}", f"{shots:.2f}",
                                 f"{hits / always_hits:.3f}"))
                print(*out_rows[-1], flush=True)
    with open("results/rl_seeds.csv", "w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["policy", "seed", "hit_rate", "shots", "hits_kept"])
        writer.writerows(out_rows)


if __name__ == "__main__":
    main()
