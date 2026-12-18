import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from compliance import check_compliance  # noqa: E402
from evaluate import per_gap_metrics, wilson  # noqa: E402
from generate_data import GAPS, generate  # noqa: E402
from outcome import RuleDetector, verify_evidence  # noqa: E402


def test_generator_is_deterministic_and_covers_every_gap():
    a, b = generate(800, seed=1), generate(800, seed=1)
    assert a == b
    assert {c["outcome_gap"] for c in a} == set(GAPS) | {"none"}


def test_compliance_and_outcome_are_nearly_independent():
    convs = generate(3000, seed=2)
    passing = [c for c in convs if c["compliance_pass"]]
    gap_rate_pass = sum(c["outcome_gap"] != "none" for c in passing) / len(passing)
    assert gap_rate_pass > 0.2  # passing the script does not mean the problem was solved


def test_compliance_checks_match_the_gold_labels():
    convs = generate(1500, seed=3)
    agree = sum(check_compliance(c)["pass"] == c["compliance_pass"] for c in convs) / len(convs)
    assert agree > 0.99


def test_rule_detector_is_useful_but_not_perfect():
    convs = generate(2000, seed=4)
    det = RuleDetector()
    gold = [c["outcome_gap"] for c in convs]
    pred = [det.detect(c)["gap"] for c in convs]
    m = per_gap_metrics(gold, pred).set_index("gap")
    assert m["recall"].max() > 0.5            # it finds a good part of some gaps
    assert m["recall"].min() < 0.5            # and misses many paraphrased ones
    assert m.loc["ignored_second", "precision"] > 0.9


def test_paraphrased_gaps_are_missed_more_often_than_literal_ones():
    convs = [c for c in generate(3000, seed=5) if c["outcome_gap"] != "none"]
    det = RuleDetector()
    hit = lambda cs: sum(det.detect(c)["gap"] == c["outcome_gap"] for c in cs) / len(cs)  # noqa: E731
    assert hit([c for c in convs if not c["paraphrased"]]) > hit([c for c in convs if c["paraphrased"]])


def test_evidence_must_be_quoted_from_the_conversation():
    transcript = "agent: Entendi. Vou encaminhar para o setor responsavel.\ncustomer: Ta bom."
    assert verify_evidence(transcript, "Vou encaminhar para o setor responsavel")
    assert not verify_evidence(transcript, "Prometeu devolver o dinheiro em dois dias")
    assert not verify_evidence(transcript, "")


def test_wilson_interval_brackets_the_estimate():
    lo, hi = wilson(30, 60)
    assert lo < 0.5 < hi


def test_file_judge_applies_the_evidence_check(tmp_path):
    import json

    from generate_data import generate
    from outcome import FileJudge

    conv = generate(3, seed=2)[0]
    text = next(t["text"] for t in conv["transcript"] if t["speaker"] == "agent" and len(t["text"]) > 15)
    p = tmp_path / "v.jsonl"
    p.write_text("\n".join(json.dumps(d) for d in [
        {"conversation_id": conv["conversation_id"], "gap": "unresolved", "evidence": text[:20]},
    ]))
    assert FileJudge(p).detect(conv)["gap"] == "unresolved"
    p.write_text(json.dumps({"conversation_id": conv["conversation_id"], "gap": "unresolved", "evidence": "frase inventada que nao existe"}))
    assert FileJudge(p).detect(conv)["gap"] == "none"
    assert FileJudge(p).detect({**conv, "conversation_id": "other"})["gap"] == "none"
