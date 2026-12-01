"""Paired bootstrap over the cases: 95% intervals for every model's F0.5 and for every pairwise gap.

usage: python3 bootstrap.py        (reads cases.jsonl and results/*.jsonl, writes results/bootstrap.json)

10,000 resamples of the 401 cases with replacement, seed 1, the same resample for every model (paired), so
a gap's interval accounts for both models failing on the same hard cases.
"""
import itertools
import json
import os
import random

import score

HERE = os.path.dirname(os.path.abspath(__file__))
B, SEED = 10000, 1


def main():
    cases = [json.loads(l) for l in open(os.path.join(HERE, "cases.jsonl"), encoding="utf-8")]
    models = score.load_results()
    per = {}
    for label, (_, rows) in models.items():
        _, pc = score.summarize(cases, rows)
        per[label] = [(pc[c["id"]][0]["tp"], pc[c["id"]][0]["fp"], pc[c["id"]][0]["fn"]) for c in cases]
    order = sorted(per, key=lambda m: -score.f05(*(sum(x[k] for x in per[m]) for k in range(3))))

    n = len(cases)
    rng = random.Random(SEED)
    samples = {m: [] for m in order}
    for _ in range(B):
        idx = [rng.randrange(n) for _ in range(n)]
        for m in order:
            samples[m].append(score.f05(*(sum(per[m][i][k] for i in idx) for k in range(3))))

    def ci(v):
        v = sorted(v)
        return [round(v[int(0.025 * B)], 3), round(v[int(0.975 * B) - 1], 3)]

    out = {"resamples": B, "seed": SEED, "n": n, "f05": {}, "diff": {}}
    for m in order:
        out["f05"][m] = {"point": round(score.f05(*(sum(x[k] for x in per[m]) for k in range(3))), 3),
                         "ci95": ci(samples[m])}
    for a, b in itertools.combinations(order, 2):
        d = [x - y for x, y in zip(samples[a], samples[b])]
        out["diff"][f"{a} - {b}"] = {"ci95": ci(d), "share_a_higher": round(sum(x > 0 for x in d) / B, 3)}

    with open(os.path.join(HERE, "results", "bootstrap.json"), "w") as f:
        json.dump(out, f, indent=1)
    for m, v in out["f05"].items():
        print(f"{m:18} F0.5 {v['point']:.3f}  95% {v['ci95'][0]:.3f}–{v['ci95'][1]:.3f}")
    print()
    for k, v in out["diff"].items():
        lo, hi = v["ci95"]
        print(f"{k:36} {lo:+.3f} to {hi:+.3f}" + ("  (clear of zero)" if lo > 0 or hi < 0 else ""))


if __name__ == "__main__":
    main()
