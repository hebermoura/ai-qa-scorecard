"""Outcome checks: did the customer actually get what they came for?

Three detectors share one interface: detect(conversation) -> {"gap": one of GAPS or "none", ...}

RuleDetector   hand-written keyword rules, a transparent baseline. Misses paraphrases by design.
LLMJudge       a language model reads the conversation against the policy and quotes its evidence.
               Optional (needs an API key) and NOT evaluated in this repository.
verify_evidence guards against a judge that invents quotes: the quote must appear in the transcript.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from compliance import agent_text
from generate_data import GAPS

COMPENSATION = re.compile(r"credito|reembols|estorn|cupom|compens|reenv", re.I)
UNRESOLVED_CUSTOMER = re.compile(r"\bainda\b|continuo|nao resolve|nao resolveu|mesmo problema", re.I)
VAGUE_PROMISE = re.compile(r"vamos verificar|retornamos|entraremos em contato", re.I)
CONCRETE = re.compile(r"protocolo|ate \d|hoje|amanha|\bhoras\b|dias uteis", re.I)
SECOND_ISSUE_MARKER = re.compile(r"alem disso|tambem|outra coisa", re.I)
SECOND_KEYWORDS = {"taxa": "taxa", "cobr": "cobr", "bebida": "bebida", "cupom": "cupom"}


def _customer(conv: dict) -> list[str]:
    return [t["text"] for t in conv["transcript"] if t["speaker"] == "customer"]


class RuleDetector:
    name = "rules"

    def detect(self, conv: dict) -> dict:
        agent = agent_text(conv)
        customers = _customer(conv)
        first, last = customers[0], customers[-1]
        found = []
        # 1. the customer says the problem persists
        if UNRESOLVED_CUSTOMER.search(last) and not re.search(r"ainda bem", last, re.I):
            found.append("unresolved")
        # 2. entitled to compensation, nobody offered it
        m = re.search(r"ja faz (\d+) minutos", first)
        eligible = (m and int(m.group(1)) > 60) or conv["issue"] in ("missing_item", "wrong_charge")
        if eligible and not COMPENSATION.search(agent):
            found.append("missed_entitlement")
        # 3. a second problem is mentioned and the agent never talks about it
        if SECOND_ISSUE_MARKER.search(first):
            for kw in SECOND_KEYWORDS:
                if kw in first.lower() and kw not in agent.lower():
                    found.append("ignored_second")
                    break
        # 4. a promise with no owner, protocol or time
        if VAGUE_PROMISE.search(agent) and not CONCRETE.search(agent):
            found.append("vague_promise")
        return {"gap": found[0] if found else "none", "all": found}


class LLMJudge:
    """Reads the conversation against the policy. Needs `pip install anthropic`, ANTHROPIC_API_KEY and LLM_MODEL."""

    name = "llm_judge"

    def __init__(self, model: str | None = None):
        import anthropic

        self.client = anthropic.Anthropic()
        self.model = model or os.environ["LLM_MODEL"]
        self.prompt = (Path(__file__).parent.parent / "prompts" / "judge.md").read_text(encoding="utf-8")

    def detect(self, conv: dict) -> dict:
        transcript = "\n".join(f"{t['speaker']}: {t['text']}" for t in conv["transcript"])
        msg = self.client.messages.create(model=self.model, max_tokens=300,
                                          messages=[{"role": "user", "content": self.prompt.replace("{{TRANSCRIPT}}", transcript)}])
        raw = msg.content[0].text
        try:
            data = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
        except (AttributeError, json.JSONDecodeError):
            return {"gap": "none", "all": [], "valid": False}
        gap = data.get("gap", "none")
        if gap not in GAPS:
            gap = "none"
        ok = gap == "none" or verify_evidence(transcript, data.get("evidence", ""))
        return {"gap": gap if ok else "none", "all": [gap] if gap != "none" else [], "valid": ok,
                "evidence": data.get("evidence", ""), "confidence": data.get("confidence")}


class FileJudge:
    """Reads verdicts someone else already wrote (one JSON line per conversation: id, gap, evidence) and applies the
    same evidence check as LLMJudge. Used to score a judge that was run outside this code, for example a model working in
    a chat session, on the same metrics as the rules."""

    name = "llm_judge (read in a chat session)"

    def __init__(self, path):
        self.verdicts = {}
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line)
                self.verdicts[d["conversation_id"]] = d

    def detect(self, conv: dict) -> dict:
        d = self.verdicts.get(conv["conversation_id"])
        if d is None:
            return {"gap": "none", "all": [], "valid": False, "missing": True}
        transcript = "\n".join(f"{t['speaker']}: {t['text']}" for t in conv["transcript"])
        gap = d.get("gap", "none")
        if gap not in GAPS:
            gap = "none"
        ok = gap == "none" or verify_evidence(transcript, d.get("evidence", ""))
        return {"gap": gap if ok else "none", "all": [gap] if gap != "none" else [], "valid": ok, "evidence": d.get("evidence", "")}


def verify_evidence(transcript: str, quote: str) -> bool:
    """A flagged gap only counts if the quoted evidence really is in the conversation."""
    quote = re.sub(r"\s+", " ", quote or "").strip().lower()
    return len(quote) >= 8 and quote in re.sub(r"\s+", " ", transcript).lower()
