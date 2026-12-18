"""Compare what a compliance scorecard sees with what customers experienced, and plan a phased rollout of AI review.

1. Scorecard vs outcome: how many chats that pass the script still leave the customer without what they were owed?
2. Detector quality per gap type, against the gold labels.
3. Capacity: how many real gaps does an analyst find per day when reviewing at random, versus reviewing what a
   detector flagged?
4. Rollout gates: which gap types are ready to hand to a detector, using a double-labelled sample, the way you would
   in shadow mode.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from compliance import check_compliance
from generate_data import GAPS
from outcome import RuleDetector

# --- Operation assumptions (illustrative, replace with your own) ---------------------------------
CONVERSATIONS_PER_DAY = 4000
ANALYSTS = 5
REVIEWS_PER_ANALYST_DAY = 20
COST_PER_HUMAN_REVIEW = 6.0     # R$ per conversation reviewed by a person
COST_PER_AI_SCAN = 0.05         # R$ per conversation scanned by a model (a rule engine costs about nothing)
GATE_PRECISION, GATE_RECALL = 0.80, 0.60
SHADOW_SAMPLE = 200
GREEN, RED, GREY, BLUE = "#1e8449", "#c0392b", "#aab7b8", "#2e86c1"


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def per_gap_metrics(gold: list[str], pred: list[str]) -> pd.DataFrame:
    rows = []
    for g in GAPS:
        tp = sum(a == g and b == g for a, b in zip(gold, pred))
        fp = sum(a != g and b == g for a, b in zip(gold, pred))
        fn = sum(a == g and b != g for a, b in zip(gold, pred))
        rows.append({"gap": g, "support": tp + fn, "precision": tp / max(tp + fp, 1), "recall": tp / max(tp + fn, 1), "tp": tp, "fp": fp, "fn": fn})
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=Path("data/conversations.jsonl"))
    ap.add_argument("--out", type=Path, default=Path("results"))
    ap.add_argument("--judge", choices=["rules", "llm", "file"], default="rules")
    ap.add_argument("--predictions", type=Path, default=Path("data/llm_judge_predictions.jsonl"), help="verdicts to score with --judge file")
    ap.add_argument("--sample", type=int, default=None, help="score only this many conversations, chosen the same way as for the LLM runs")
    ap.add_argument("--llm-sample", type=int, default=200)
    a = ap.parse_args()
    a.out.mkdir(exist_ok=True)
    convs = load(a.data)

    if a.judge in ("llm", "file") or a.sample:
        size = a.sample or a.llm_sample
        rng0 = np.random.default_rng(1)
        convs = [convs[i] for i in rng0.choice(len(convs), min(size, len(convs)), replace=False)]
    if a.judge == "llm":
        from outcome import LLMJudge

        detector = LLMJudge()
    elif a.judge == "file":
        from outcome import FileJudge

        detector = FileJudge(a.predictions)
    else:
        detector = RuleDetector()

    comp = [check_compliance(c) for c in convs]
    pred = [detector.detect(c)["gap"] for c in convs]
    gold = [c["outcome_gap"] for c in convs]
    has_gap = np.array([g != "none" for g in gold])
    flagged = np.array([p != "none" for p in pred])
    comp_pass = np.array([c["pass"] for c in comp])
    n = len(convs)

    # 1. scorecard vs outcome
    both_ok = (comp_pass & ~has_gap).mean()
    pass_but_gap = (comp_pass & has_gap).mean()
    fail = (~comp_pass).mean()
    gap_among_pass = has_gap[comp_pass].mean()

    # 2. detector quality
    metrics = per_gap_metrics(gold, pred)
    any_tp, any_fp, any_fn = (flagged & has_gap).sum(), (flagged & ~has_gap).sum(), (~flagged & has_gap).sum()
    any_precision, any_recall = any_tp / max(any_tp + any_fp, 1), any_tp / max(any_tp + any_fn, 1)

    # 3. capacity per day
    capacity = ANALYSTS * REVIEWS_PER_ANALYST_DAY
    gap_rate = has_gap.mean()
    comp_fail_rate = (~comp_pass).mean()
    gaps_per_day = gap_rate * CONVERSATIONS_PER_DAY
    flagged_per_day = flagged.mean() * CONVERSATIONS_PER_DAY
    reviewed = min(capacity, flagged_per_day)
    found_random = capacity * gap_rate
    found_flagged = reviewed * any_precision
    scan_cost = CONVERSATIONS_PER_DAY * (COST_PER_AI_SCAN if a.judge in ("llm", "file") else 0.0)
    cap = pd.DataFrame([
        {"method": "Compliance scorecard (script and disclosure only)", "reviews_per_day": capacity, "outcome_gaps_found_per_day": 0.0,
         "share_of_all_gaps": 0.0, "cost_per_gap_found": np.nan},
        {"method": "Random sample, reviewer judges the outcome", "reviews_per_day": capacity, "outcome_gaps_found_per_day": found_random,
         "share_of_all_gaps": found_random / gaps_per_day, "cost_per_gap_found": capacity * COST_PER_HUMAN_REVIEW / max(found_random, 1e-9)},
        {"method": f"Detector scans everything, people review the flagged ({detector.name})", "reviews_per_day": reviewed,
         "outcome_gaps_found_per_day": found_flagged, "share_of_all_gaps": found_flagged / gaps_per_day,
         "cost_per_gap_found": (reviewed * COST_PER_HUMAN_REVIEW + scan_cost) / max(found_flagged, 1e-9)},
    ])
    cap.to_csv(a.out / "capacity.csv", index=False)

    # 4. rollout gates on a double-labelled shadow sample
    rng = np.random.default_rng(7)
    idx = rng.choice(n, min(SHADOW_SAMPLE, n), replace=False)
    g_s, p_s = [gold[i] for i in idx], [pred[i] for i in idx]
    gate = per_gap_metrics(g_s, p_s)
    gate["precision_ci_low"] = [wilson(int(r.tp), int(r.tp + r.fp))[0] for r in gate.itertuples()]
    gate["recall_ci_low"] = [wilson(int(r.tp), int(r.tp + r.fn))[0] for r in gate.itertuples()]
    gate["ready"] = (gate["precision"] >= GATE_PRECISION) & (gate["recall"] >= GATE_RECALL)
    gate["phase"] = np.where(gate["ready"], "Phase 2: flag for review", "Phase 1: shadow only")
    gate.to_csv(a.out / "rollout_gates.csv", index=False)
    p_miss = any_fn / max(n - flagged.sum(), 1)  # share of unflagged chats that still hide a gap
    miss_sample = int(np.ceil((1.96 ** 2) * p_miss * (1 - p_miss) / 0.03 ** 2))

    # --- charts ---------------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(9, 2.9))
    parts = [(both_ok, GREEN, "Script followed and problem solved"), (pass_but_gap, RED, "Script followed, but a gap remains"), (fail, GREY, "Script not followed")]
    left = 0
    for v, c, lab in parts:
        ax.barh([0], [v * 100], left=left, color=c, label=lab)
        ax.text(left + v * 50, 0, f"{v:.0%}", ha="center", va="center", color="white" if c != GREY else "black", fontsize=11, weight="bold")
        left += v * 100
    ax.set_xlim(0, 100)
    ax.set_yticks([])
    ax.set_xlabel("% of conversations")
    ax.set_title(f"The scorecard says {comp_pass.mean():.0%} pass. {gap_among_pass:.0%} of those still left a gap.", loc="left", fontsize=11)
    ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.4), frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(a.out / "scorecard_vs_outcome.png", dpi=130)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8.5, 3.8))
    labels = ["Compliance\nscorecard", "Random sample,\noutcome judged", f"Detector flags,\npeople review"]
    vals = cap["outcome_gaps_found_per_day"].to_numpy()
    bars = ax.bar(labels, vals, color=[GREY, BLUE, GREEN])
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.5, f"{v:.0f}", ha="center", fontsize=11)
    ax.set_ylabel("real gaps found per day")
    ax.set_title(f"Same {capacity} reviews a day, very different yield", loc="left", fontsize=11)
    ax.grid(alpha=0.25, axis="y")
    fig.tight_layout()
    fig.savefig(a.out / "gaps_found_per_day.png", dpi=130)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8.5, 4))
    x = np.arange(len(gate))
    ax.bar(x - 0.2, gate["precision"] * 100, 0.4, color=BLUE, label="precision")
    ax.bar(x + 0.2, gate["recall"] * 100, 0.4, color=GREEN, label="recall")
    ax.axhline(GATE_PRECISION * 100, color=BLUE, ls="--", lw=1)
    ax.axhline(GATE_RECALL * 100, color=GREEN, ls="--", lw=1)
    ax.set_xticks(x)
    ax.set_xticklabels(gate["gap"].str.replace("_", "\n"), fontsize=9)
    ax.set_ylim(0, 105)
    ax.set_ylabel("%")
    ax.set_title(f"Rollout gates on a {len(idx)}-chat shadow sample ({detector.name})", loc="left", fontsize=11)
    ax.legend(frameon=False, loc="upper right")
    ax.grid(alpha=0.25, axis="y")
    fig.tight_layout()
    fig.savefig(a.out / "rollout_gates.png", dpi=130)
    plt.close(fig)

    # --- report ---------------------------------------------------------------------------
    pct = lambda v: f"{v:.0%}"  # noqa: E731
    lines = [
        f"# QA scorecard report (synthetic data, detector: {detector.name})",
        "",
        f"{n:,} conversations.",
        "",
        "## 1. What the scorecard sees and what the customer got",
        "",
        f"- Script and disclosure followed: **{pct(comp_pass.mean())}**.",
        f"- Of the conversations that pass the scorecard, **{pct(gap_among_pass)}** still had an outcome gap.",
        f"- Overall, {pct(has_gap.mean())} of conversations had a real gap and only {pct(both_ok)} were both compliant and solved.",
        "",
        "![Scorecard vs outcome](scorecard_vs_outcome.png)",
        "",
        "## 2. How well the detector finds each gap",
        "",
        metrics.assign(precision=lambda x: x["precision"].map(pct), recall=lambda x: x["recall"].map(pct))[["gap", "support", "precision", "recall"]].to_markdown(index=False),
        "",
        f"Any gap: precision {pct(any_precision)}, recall {pct(any_recall)}.",
        "",
        "## 3. Capacity",
        "",
        f"Assumptions: {CONVERSATIONS_PER_DAY:,} conversations a day, {ANALYSTS} analysts reviewing {REVIEWS_PER_ANALYST_DAY} each a day, R$ {COST_PER_HUMAN_REVIEW:.0f} per human review.",
        "",
        cap.assign(outcome_gaps_found_per_day=lambda x: x["outcome_gaps_found_per_day"].round(1), share_of_all_gaps=lambda x: x["share_of_all_gaps"].map(pct),
                   cost_per_gap_found=lambda x: x["cost_per_gap_found"].round(1)).to_markdown(index=False),
        "",
        "![Gaps found per day](gaps_found_per_day.png)",
        "",
        "## 4. Rollout gates",
        "",
        f"A gap type moves from shadow mode to flagging only if precision >= {GATE_PRECISION:.0%} and recall >= {GATE_RECALL:.0%} on a double-labelled sample of {len(idx)}.",
        "",
        gate.assign(precision=lambda x: x["precision"].map(pct), recall=lambda x: x["recall"].map(pct),
                    precision_ci_low=lambda x: x["precision_ci_low"].map(pct), recall_ci_low=lambda x: x["recall_ci_low"].map(pct))
        [["gap", "support", "precision", "precision_ci_low", "recall", "recall_ci_low", "phase"]].to_markdown(index=False),
        "",
        f"With {len(idx)} chats there are only {int(gate['support'].min())} to {int(gate['support'].max())} examples per gap type, so the lower bounds are wide. "
        "A real gate should use a sample stratified by gap type, with about 60 examples of each.",
        "",
        f"Once a type is live, sample unflagged chats to estimate what is being missed: about {miss_sample} of them give a miss rate within 3 points "
        f"(roughly {pct(p_miss)} of unflagged chats still hide a gap here).",
        "",
        "![Rollout gates](rollout_gates.png)",
        "",
    ]
    (a.out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
