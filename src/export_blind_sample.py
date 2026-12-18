"""Write the 200 conversations used for the LLM judge as plain transcripts, without any label.

This is how the judge was run in a chat session: a model reads this file, writes one verdict per conversation to
data/llm_judge_predictions.jsonl, and only then is that file scored with `python src/evaluate.py --judge file`.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent


def main(out: Path = ROOT / "data" / "blind_sample.txt", size: int = 200) -> None:
    convs = [json.loads(line) for line in (ROOT / "data" / "conversations.jsonl").read_text(encoding="utf-8").splitlines()]
    idx = np.random.default_rng(1).choice(len(convs), min(size, len(convs)), replace=False)
    with out.open("w", encoding="utf-8") as f:
        for i in idx:
            c = convs[i]
            f.write(f"## {c['conversation_id']}\n")
            for t in c["transcript"]:
                f.write(("A: " if t["speaker"] == "agent" else "C: ") + t["text"] + "\n")
    print(f"wrote {len(idx)} transcripts (no labels) to {out}")


if __name__ == "__main__":
    main()
