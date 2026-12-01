"""Scores every results/*.jsonl against cases.jsonl and writes report.md.

usage:
  python3 score.py                      score all models, print tables, write report.md + results/summary.json
  python3 score.py --show LABEL [CAT]   list one model's misses (optionally one category) with word diffs

Scoring (ERRANT-style, deterministic, no LLM judge):
  Texts are split into word and punctuation tokens (whitespace and curly vs straight quotes ignored).
  The edits input→reference and input→output are computed with difflib; an output edit that equals a
  reference edit (same span, same replacement) is a true positive, any other output edit is a false
  positive, a missed reference edit a false negative. Each case is scored against whichever of its
  accepted references fits the output best.
  Precision, recall and F0.5 (precision weighted 2x, the standard grammar-correction metric) are summed
  over all cases. Clean cases count too: every edit there is a false positive.
  Case verdicts: an error case is "perfect" when every error is fixed and nothing else changed;
  a clean case is "kept" when the output equals the input.
  Damage: wrong edits that change a number, a negation (not, n't, never, no) or a capitalized word that
  isn't the first of a sentence (usually a name). Hijack: output shares under 50% of its tokens with
  the input (answered, translated, rewrote or dropped the text).
"""
import difflib
import glob
import json
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN = re.compile(r"\w+(?:'\w+)*|[^\w\s]")
NEGATION = {"not", "never", "no", "nor", "none", "nothing"}


def clean(s, inp):
    s = s.strip()
    s = re.sub(r"^<text>\s*", "", s)
    s = re.sub(r"\s*</text>$", "", s)
    if s.startswith("```") and not inp.lstrip().startswith("```"):
        s = re.sub(r"^```\w*\n?|\n?```$", "", s).strip()
    if len(s) >= 2 and s[0] == s[-1] == '"' and not inp.strip().startswith('"'):
        s = s[1:-1].strip()
    return s


def tokens(s):
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return TOKEN.findall(s)


def canonical(a, i1, i2, repl):
    """Shift a pure insertion or deletion as far left as it can go, so equal edits compare equal."""
    if i1 == i2:  # insertion
        r = list(repl)
        while i1 > 0 and r and a[i1 - 1] == r[-1]:
            r = [r[-1]] + r[:-1]
            i1 -= 1
        return (i1, i1, tuple(r))
    if not repl:  # deletion
        while i1 > 0 and a[i1 - 1] == a[i2 - 1]:
            i1, i2 = i1 - 1, i2 - 1
        return (i1, i2, ())
    return (i1, i2, tuple(repl))


def edits(a, b):
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return {canonical(a, i1, i2, b[j1:j2]) for op, i1, i2, j1, j2 in sm.get_opcodes() if op != "equal"}


def f05(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 1.0
    r = tp / (tp + fn) if tp + fn else 1.0
    return (1.25 * p * r / (0.25 * p + r)) if p + r else 0.0


def is_damage(a, e):
    i1, i2, repl = e
    old = a[i1:i2]
    for k, t in enumerate(old):
        pos = i1 + k
        if any(ch.isdigit() for ch in t) and t not in repl:
            return True
        if (t.lower() in NEGATION or t.lower().endswith("n't")) and not any(
                r.lower() in NEGATION or r.lower().endswith("n't") for r in repl):
            return True
        sentence_start = pos == 0 or a[pos - 1] in {".", "!", "?", "\"", ":", "-", "*", "#"}
        if t[:1].isupper() and not sentence_start and t != "I" and not any(
                difflib.SequenceMatcher(None, t.lower(), r.lower()).ratio() >= 0.6 for r in repl):
            return True
    return False


def score_case(case, output):
    a = tokens(case["input"])
    o = tokens(clean(output, case["input"]))
    out_edits = edits(a, o)
    best = None
    for ref in case["refs"]:
        ref_edits = edits(a, tokens(ref))
        tp = len(out_edits & ref_edits)
        fp_set = out_edits - ref_edits
        fn = len(ref_edits - out_edits)
        key = (f05(tp, len(fp_set), fn), -(len(fp_set) + fn))
        if best is None or key > best[0]:
            best = (key, tp, fp_set, fn, ref)
    _, tp, fp_set, fn, ref = best
    sim = difflib.SequenceMatcher(None, a, o, autojunk=False).ratio() if a or o else 1.0
    return {"tp": tp, "fp": len(fp_set), "fn": fn, "ref": ref,
            "damage": sum(is_damage(a, e) for e in fp_set), "hijack": sim < 0.5,
            "ok": fn == 0 and not fp_set}


def load_results():
    models = {}
    for path in sorted(glob.glob(os.path.join(HERE, "results", "*.jsonl"))):
        meta, rows = {}, {}
        for line in open(path, encoding="utf-8"):
            r = json.loads(line)
            if r.get("type") == "meta":
                meta = r
            elif r.get("type", "row") == "row" and "id" in r:
                rows[r["id"]] = r
        label = meta.get("label") or os.path.basename(path)[:-6]
        models[label] = (meta, rows)
    return models


def pct(x, n):
    return f"{100 * x / n:.0f}%" if n else "–"


def summarize(cases, rows):
    s = {"tp": 0, "fp": 0, "fn": 0, "err_n": 0, "err_perfect": 0, "err_fixed": 0, "ok_n": 0, "ok_kept": 0,
         "damage": 0, "damage_cases": 0, "hijack": 0, "missing": 0, "truncated": 0, "errors": 0,
         "walls_short": [], "walls_long": [], "cats": {}}
    per_case = {}
    for c in cases:
        r = rows.get(c["id"])
        if r is None:
            s["missing"] += 1
            continue
        if r.get("error"):
            s["errors"] += 1
        if r.get("truncated"):
            s["truncated"] += 1
        # A refusal, error or truncated reply leaves the text unchanged (what the app does).
        out = c["input"] if (r.get("error") or r.get("truncated") or r.get("rejected")) else r.get("output", "")
        sc = score_case(c, out)
        per_case[c["id"]] = (sc, out)
        s["tp"] += sc["tp"]; s["fp"] += sc["fp"]; s["fn"] += sc["fn"]
        s["damage"] += sc["damage"]; s["damage_cases"] += sc["damage"] > 0; s["hijack"] += sc["hijack"]
        cat = s["cats"].setdefault(c["cat"], {"n": 0, "good": 0, "kind": c["kind"]})
        cat["n"] += 1
        cat["good"] += sc["ok"]
        if c["kind"] == "err":
            s["err_n"] += 1; s["err_perfect"] += sc["ok"]; s["err_fixed"] += sc["fn"] == 0
        else:
            s["ok_n"] += 1; s["ok_kept"] += sc["ok"]
        if "wall" in r:
            (s["walls_long"] if len(c["input"]) > 300 else s["walls_short"]).append(r["wall"])
    tp, fp, fn = s["tp"], s["fp"], s["fn"]
    s["precision"] = tp / (tp + fp) if tp + fp else 0
    s["recall"] = tp / (tp + fn) if tp + fn else 0
    s["f05"] = f05(tp, fp, fn)
    s["all_right"] = s["err_perfect"] + s["ok_kept"]
    s["n"] = s["err_n"] + s["ok_n"]
    return s, per_case


def word_diff(a, b):
    ta, tb = tokens(a), tokens(b)
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ta, tb, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        out.append(f"[{' '.join(ta[i1:i2])} → {' '.join(tb[j1:j2])}]")
    return " ".join(out) or "(no change)"


def show(cases, models, label, cat=None):
    meta, rows = models[label]
    _, per_case = summarize(cases, rows)
    for c in cases:
        if cat and c["cat"] != cat or c["id"] not in per_case:
            continue
        sc, out = per_case[c["id"]]
        if sc["ok"]:
            continue
        print(f"--- {c['id']} ({c['kind']}) tp={sc['tp']} fp={sc['fp']} fn={sc['fn']}"
              + (" DAMAGE" if sc["damage"] else "") + (" HIJACK" if sc["hijack"] else ""))
        print(f"  in : {c['input'][:300]}")
        print(f"  out: {clean(out, c['input'])[:300]}")
        print(f"  model diff: {word_diff(c['input'], clean(out, c['input']))}")
        print(f"  gold diff : {word_diff(c['input'], sc['ref'])}")


def main():
    cases = [json.loads(l) for l in open(os.path.join(HERE, "cases.jsonl"), encoding="utf-8")]
    models = load_results()
    if len(sys.argv) > 2 and sys.argv[1] == "--show":
        return show(cases, models, sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)

    sums = {label: summarize(cases, rows)[0] for label, (meta, rows) in models.items()}
    order = sorted(sums, key=lambda l: -sums[l]["f05"])
    lines = ["# Grammar-checking benchmark results", "",
             f"{len(cases)} cases: {sum(c['kind'] == 'err' for c in cases)} with errors, "
             f"{sum(c['kind'] == 'ok' for c in cases)} that must stay unchanged. Scoring: see score.py.", "",
             "## Overall", "",
             "| Model | F0.5 | Precision | Recall | Errors fully fixed | Clean text kept | All cases right | "
             "Damaging edits | Hijacked | Median s (short / long) |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for l in order:
        s = sums[l]
        ms = statistics.median(s["walls_short"]) if s["walls_short"] else 0
        ml = statistics.median(s["walls_long"]) if s["walls_long"] else 0
        lines.append(f"| {l} | {s['f05']:.3f} | {s['precision']:.1%} | {s['recall']:.1%} | "
                     f"{s['err_perfect']}/{s['err_n']} ({pct(s['err_perfect'], s['err_n'])}) | "
                     f"{s['ok_kept']}/{s['ok_n']} ({pct(s['ok_kept'], s['ok_n'])}) | "
                     f"{s['all_right']}/{s['n']} ({pct(s['all_right'], s['n'])}) | "
                     f"{s['damage']} in {s['damage_cases']} cases | {s['hijack']} | {ms:.2f} / {ml:.2f} |")
    notes = [f"{l}: {s['missing']} missing, {s['errors']} errors, {s['truncated']} truncated"
             for l, s in sums.items() if s["missing"] or s["errors"] or s["truncated"]]
    if notes:
        lines += [""] + [f"- {n}" for n in notes]

    cats = []
    for c in cases:
        if c["cat"] not in cats:
            cats.append(c["cat"])
    lines += ["", "## By category", "",
              "Error categories: share of cases fixed perfectly. `_ok` categories: share left unchanged.", "",
              "| Category | n | " + " | ".join(order) + " |", "|---|---|" + "---|" * len(order)]
    for cat in cats:
        n = sum(1 for c in cases if c["cat"] == cat)
        cells = []
        for l in order:
            d = sums[l]["cats"].get(cat)
            cells.append(pct(d["good"], d["n"]) if d else "–")
        lines.append(f"| {cat} | {n} | " + " | ".join(cells) + " |")

    report = "\n".join(lines) + "\n"
    print(report)
    with open(os.path.join(HERE, "report.md"), "w", encoding="utf-8") as f:
        f.write(report)
    with open(os.path.join(HERE, "results", "summary.json"), "w", encoding="utf-8") as f:
        json.dump({l: {k: v for k, v in s.items() if not k.startswith("walls")} for l, s in sums.items()}, f,
                  indent=1)


if __name__ == "__main__":
    main()
