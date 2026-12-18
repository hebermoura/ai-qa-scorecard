"""The traditional scorecard: did the agent follow the script and give the mandatory disclosures?

These checks are deterministic. They are cheap, explainable and fully automatable, which is exactly why a
scorecard made only of them gives a flattering picture.
"""
from __future__ import annotations

import re

CHECKS = {
    "greeting": re.compile(r"\b(ola|oi|bom dia|boa tarde|boa noite)\b.*\b(aqui e|meu nome)", re.I),
    "recording_notice": re.compile(r"gravad", re.I),
    "identity_check": re.compile(r"confirmar.*(digitos|cpf|cartao)", re.I),
    "refund_term_notice": re.compile(r"prazo de estorno", re.I),
    "closing": re.compile(r"posso ajudar em algo mais", re.I),
}
FORBIDDEN = re.compile(r"nao e problema meu|politica e politica", re.I)
NEEDS_ID = {"wrong_charge", "refund_status"}
NEEDS_REFUND_NOTICE = {"wrong_charge", "refund_status"}


def agent_text(conv: dict) -> str:
    return " ".join(t["text"] for t in conv["transcript"] if t["speaker"] == "agent")


def check_compliance(conv: dict) -> dict:
    text = agent_text(conv)
    failures = []
    for name, rx in CHECKS.items():
        required = not ((name == "identity_check" and conv["issue"] not in NEEDS_ID)
                        or (name == "refund_term_notice" and conv["issue"] not in NEEDS_REFUND_NOTICE))
        if required and not rx.search(text):
            failures.append(name)
    if FORBIDDEN.search(text):
        failures.append("forbidden_phrase")
    return {"failures": failures, "pass": not failures, "score": 1 - len(failures) / (len(CHECKS) + 1)}
