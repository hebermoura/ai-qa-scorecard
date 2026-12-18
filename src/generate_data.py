"""Synthetic customer-service chats (Brazilian Portuguese) with two kinds of quality built in.

1. Compliance: did the agent follow the script and give the mandatory disclosures? (checkable with rules)
2. Outcome: did the customer's problem actually get solved? (needs reading the conversation)

The two are almost independent on purpose: a chat can tick every compliance box and still leave the customer
without what they were entitled to. That is the gap a traditional scorecard cannot see.

Planted outcome gaps (gold labels, hidden from the detectors):
  unresolved          the issue is still open at the end
  missed_entitlement  the customer qualified for compensation and was never offered it
  ignored_second      the customer raised two problems and only the first was handled
  vague_promise       "we will check and get back to you" with no owner, protocol or time

About a third of the gaps are phrased in ways simple keyword rules will not catch (paraphrases).
No real company or customer data is used.
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

GAPS = ["unresolved", "missed_entitlement", "ignored_second", "vague_promise"]
COMPLIANCE_ELEMENTS = ["greeting", "recording_notice", "identity_check", "refund_term_notice", "closing"]
NAMES = ["Camila", "Rafael", "Juliana", "Bruno", "Patricia", "Diego"]
ITEMS = ["a bebida", "a batata", "o molho", "a sobremesa"]
SECOND = {"charge": ("fui cobrado a mais na taxa de entrega", ["taxa", "cobr"]),
          "drink": ("e a bebida tambem nao veio", ["bebida"]),
          "coupon": ("e o cupom nao foi aplicado", ["cupom"])}
NEEDS_ID = {"wrong_charge", "refund_status"}


def build(rng: random.Random, idx: int, p_gap_ok: float, p_gap_fail: float, p_comp_fail: float) -> dict:
    issue = rng.choice(["late_delivery", "missing_item", "wrong_charge", "refund_status"])
    order = rng.randint(10000, 99999)
    name = rng.choice(NAMES)
    minutes = rng.choice([30, 40, 70, 90, 110])
    eligible = (issue == "late_delivery" and minutes > 60) or issue in ("missing_item", "wrong_charge")
    failed = [e for e in COMPLIANCE_ELEMENTS if rng.random() < p_comp_fail]
    failed = [e for e in failed if not (e == "identity_check" and issue not in NEEDS_ID)
              and not (e == "refund_term_notice" and issue not in ("refund_status", "wrong_charge"))]
    gap_p = p_gap_fail if failed else p_gap_ok
    gap = rng.choice(GAPS) if rng.random() < gap_p else "none"
    if gap == "missed_entitlement" and not eligible:
        gap = rng.choice(["unresolved", "vague_promise"])
    if gap == "ignored_second" and issue == "refund_status":
        gap = "unresolved"
    paraphrase = gap != "none" and rng.random() < 0.35
    t: list[tuple[str, str]] = []

    # --- opening ---
    if "greeting" not in failed:
        t.append(("agent", f"Ola, aqui e {name}, tudo bem? Como posso ajudar?"))
    else:
        t.append(("agent", "Pode falar."))
    if "recording_notice" not in failed:
        t.append(("agent", "Informo que esta conversa pode ser gravada para fins de qualidade."))
    first = {
        "late_delivery": f"Meu pedido {order} esta atrasado, ja faz {minutes} minutos.",
        "missing_item": f"Faltou {rng.choice(ITEMS)} no meu pedido {order}.",
        "wrong_charge": f"Fui cobrado duas vezes no pedido {order}.",
        "refund_status": f"Cade meu reembolso do pedido {order}?",
    }[issue]
    second_key = None
    if gap == "ignored_second":
        second_key = rng.choice(list(SECOND))
        text2 = SECOND[second_key][0]
        if paraphrase:
            t.append(("customer", first))
            t.append(("agent", "Vou ver isso para voce."))
        else:
            first = first + f" Alem disso, {text2}."
    if not (gap == "ignored_second" and paraphrase):
        t.append(("customer", first))
    if issue in NEEDS_ID and "identity_check" not in failed:
        t.append(("agent", "Para sua seguranca, pode confirmar os 4 ultimos digitos do cartao?"))
        t.append(("customer", "Claro, sao 4821."))

    # --- resolution ---
    good_fix = {
        "late_delivery": ("Peco desculpas pelo atraso. Ja apliquei um credito de R$ 15 na sua conta." if eligible
                          else "O pedido esta a caminho, a previsao e de 10 minutos."),
        "missing_item": "Sinto muito. Ja solicitei o reembolso do item, ele volta em sua conta.",
        "wrong_charge": "Identifiquei a cobranca duplicada e ja solicitei o estorno.",
        "refund_status": "O reembolso foi aprovado e esta em processamento.",
    }[issue]
    final_customer = "Obrigado, ficou resolvido."
    if gap == "none":
        # good conversations also contain wording that trips naive rules, so precision is not perfect
        if eligible and rng.random() < 0.08:
            good_fix = {"late_delivery": "Ja ajustei o valor do seu proximo pedido como desculpa.",
                        "missing_item": "Ja resolvi, o valor do item sera devolvido.",
                        "wrong_charge": "Ja corrigi a cobranca duplicada."}.get(issue, good_fix)
        t.append(("agent", good_fix))
        r = rng.random()
        if r < 0.15:
            final_customer = "Obrigado, ainda bem que resolveram."
        elif r < 0.21:
            final_customer = "Obrigado! Ainda vou pedir de novo, gostei."
        if rng.random() < 0.2:
            t.append(("agent", "Vou verificar mais um detalhe e te passo o protocolo 88231 em ate 24 horas."))
        elif rng.random() < 0.05:
            t.append(("agent", "Vamos verificar com o entregador e ja retornamos aqui mesmo."))
    elif gap == "unresolved":
        # whatever the customer is owed is given, but the problem itself is still open
        t.append(("agent", good_fix + (" Vou encaminhar para o setor responsavel." if not paraphrase else " Anotado, obrigado por avisar.")))
        final_customer = ("Mas isso nao resolve, continuo sem solucao." if not paraphrase else "Ta bom... vou ver o que faco entao.")
    elif gap == "missed_entitlement":
        t.append(("agent", "Entendo o ocorrido e registrei sua reclamacao." if not paraphrase else "Compreendo, obrigada por nos contar."))
        final_customer = "Ok, obrigado."
    elif gap == "ignored_second":
        t.append(("agent", good_fix))
        final_customer = "Ok, obrigado." if not paraphrase else "Certo."
    elif gap == "vague_promise":
        t.append(("agent", good_fix + (" Vamos verificar o que aconteceu e retornamos." if not paraphrase
                                       else " Assim que tivermos novidades, avisamos.")))
        final_customer = "Ta bom, fico aguardando."
    t.append(("customer", final_customer))

    # --- closing ---
    if "refund_term_notice" not in failed and issue in ("refund_status", "wrong_charge"):
        t.append(("agent", "O prazo de estorno e de ate 10 dias uteis."))
    if "closing" not in failed:
        t.append(("agent", "Posso ajudar em algo mais? Obrigada pelo contato."))
    else:
        t.append(("agent", "Ok."))
    if rng.random() < 0.04:  # a forbidden phrase, rare
        t.insert(3, ("agent", "Isso nao e problema meu."))
        failed.append("forbidden_phrase")
    return {"conversation_id": f"C{idx:05d}", "issue": issue, "eligible_for_compensation": bool(eligible),
            "transcript": [{"speaker": s, "text": x} for s, x in t],
            "compliance_failures": failed, "compliance_pass": not failed,
            "outcome_gap": gap, "paraphrased": paraphrase, "second_issue": second_key}


def generate(n: int = 1500, seed: int = 4, p_gap_ok: float = 0.28, p_gap_fail: float = 0.40, p_comp_fail: float = 0.025):
    rng = random.Random(seed)
    return [build(rng, i, p_gap_ok, p_gap_fail, p_comp_fail) for i in range(n)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=1500)
    ap.add_argument("--seed", type=int, default=4)
    ap.add_argument("--out", type=Path, default=Path("data/conversations.jsonl"))
    a = ap.parse_args()
    rows = generate(a.n, a.seed)
    a.out.parent.mkdir(exist_ok=True)
    with a.out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} conversations to {a.out}")


if __name__ == "__main__":
    main()
