# ai-qa-scorecard

**A chat can follow the script, give every disclosure and still leave the customer without what they were owed. How do you find those, and how do you roll out AI to find them at scale?**

> Anonymized and modified conversations based on real operations I have worked with. Identifiers and sensitive details have been removed or changed; outcome-gap examples are constructed for evaluation. No identifiable company, customer or employee data is included.

## In one minute

| | |
|---|---|
| **Question** | A QA scorecard checks script and disclosure. Does a "pass" mean the customer's problem was solved? And how would a team hand part of the review to AI safely? |
| **What I built** | 1,500 anonymized and modified chat examples with a compliance layer (script, disclosure) and a separate outcome layer (4 kinds of gap constructed in the conversations for evaluation). A deterministic compliance checker, a transparent rule-based outcome detector, a ready-to-run LLM judge, and a phased rollout plan with gates and capacity maths. |
| **Result** | **87% of chats pass the scorecard, yet 26% of those still had an outcome gap.** Only 65% were both compliant and solved. With the same 100 reviews a day, reviewing what a detector flagged finds about **65 real gaps a day against 26 for a random sample**, at R$ 9 per gap found instead of R$ 23. |
| **The LLM judge** | On the same 200 conversations, a language model reading each chat against the policy finds **96% of the gaps with 81% precision**, against 59% and 69% for the rules. Three of the four gap types pass the rollout gate with the judge; with the rules only one does. |
| **The catch** | The conversations are anonymized, modified and partly templated, with constructed gap examples, so reading them is easier than reading a live chat queue: take the judge's numbers as a ceiling. The judge was run in a chat session, not through the API code (details below). Its one weak spot, vague promises, is a policy-wording question rather than a model failure. |

![The scorecard says 87% pass. 26% of those still left a gap.](results/scorecard_vs_outcome.png)

![Same 100 reviews a day, very different yield](results/gaps_found_per_day.png)

## Two kinds of quality

| | Compliance | Outcome |
|---|---|---|
| Asks | Did the agent follow the script and give the disclosures? | Did the customer get what they came for? |
| Checked by | Rules: cheap, explainable, automatable | Reading the conversation against the policy |
| Blind spot | Says nothing about whether the problem was solved | Needs judgement, so it is harder to automate |

The four outcome gaps I planted:

- **Unresolved**: the problem is still open, even when the customer sounds resigned or polite.
- **Missed entitlement**: the customer qualified for compensation (a delivery more than 60 minutes late, a missing item) and was never offered it. The customer often says "ok, thanks".
- **Ignored second issue**: the customer raised two problems and only the first was handled.
- **Vague promise**: "we will check and get back to you" with no owner, protocol or time.

About a third of the gaps are phrased in ways keyword rules will not catch, and some good chats contain words that trip them. That is what makes the baseline imperfect, as it would be in real life.

## How well the rule detector does

| Gap | Precision | Recall |
|---|---|---|
| Unresolved | 54% | 52% |
| Missed entitlement | 56% | 65% |
| Ignored second issue | 100% | 73% |
| Vague promise | 59% | 29% |
| Any gap | 65% | 51% |

Rules are good at gaps with a clear signature (a second issue that is never mentioned) and weak where the signal is subtle (a promise phrased differently, a resigned customer).

## How I would roll it out

| Phase | What the AI does | Gate to move on |
|---|---|---|
| 1. Shadow | Scores every chat, humans score a sample, nobody acts on it | Per gap type, on a double-labelled sample: precision at least 80% and recall at least 60% |
| 2. Flag | Flags chats for analysts to review, ranked by confidence | Analysts agree with the flag often enough, and a sample of unflagged chats shows what is being missed |
| 3. Act | Feeds coaching and corrective actions for the gap types that passed | Ongoing sampling of unflagged chats (about 600 chats would estimate the miss rate within 3 points here) |

On a 200-chat sample there are only 8 to 18 examples per gap type, so the confidence intervals are wide (the report shows lower bounds). A real gate needs a sample stratified by gap type, with about 60 examples of each.

The judge in `src/outcome.py` asks for the gap type, the exact words that show it and a confidence, and **a flag only counts if the quoted words really are in the conversation**. That stops a model from inventing evidence, and it is covered by a test.

## The LLM judge, measured

How it was run: I exported 200 conversations as plain transcripts with no label of any kind (`src/export_blind_sample.py`), read each one against the policy in `prompts/judge.md`, and wrote one verdict with a quoted piece of evidence per conversation (`data/llm_judge_predictions.jsonl`). Only then did I score the file against the labels (`python src/evaluate.py --judge file`). The verdicts were not edited after scoring. The model was Claude, working in a chat session, so this is a measurement of a language-model judge on this sample, not of the API code in `LLMJudge` (which uses the same prompt and the same evidence check).

Same 200 conversations, both detectors:

| Gap | Rules: precision / recall | LLM judge: precision / recall |
|---|---|---|
| Unresolved | 67% / 53% | 100% / 100% |
| Missed entitlement | 71% / 83% | 100% / 100% |
| Ignored second issue | 100% / 75% | 100% / 75% |
| Vague promise | 55% / 46% | 57% / 100% |
| **Any gap** | **69% / 59%** | **81% / 96%** |

What explains the gap between the two:

- **Paraphrases.** The rules need the customer to say "continuo sem solucao". The judge also reads "Ta bom... vou ver o que faco entao" as a customer who gave up, and "Assim que tivermos novidades, avisamos" as a promise with no owner or time.
- **The vague-promise false positives are one phrase.** All ten came from "Vamos verificar com o entregador e ja retornamos aqui mesmo", where the agent says they will come back in the same chat. I read it as a promise with no owner, protocol or time. The labels treat it as fine, and arguably they are right: it names a place and "ja" is a time. The fix is a sentence in the policy, not a better model. I have not re-run after changing the prompt, because tuning it on these labels would make the number meaningless.
- **Two misses nobody could make.** In two conversations the labels say the customer raised a second problem, but the text never mentions it (a flaw in how I generate paraphrased second issues). No reader could find them.

With the judge, the shadow-sample gate gives:

| Gap | Judge precision (lower bound) | Judge recall (lower bound) | Phase |
|---|---|---|---|
| Unresolved | 100% (83%) | 100% (83%) | Flag for review |
| Missed entitlement | 100% (61%) | 100% (61%) | Flag for review |
| Ignored second issue | 100% (61%) | 75% (41%) | Flag for review |
| Vague promise | 57% (37%) | 100% (77%) | Shadow only |

With 6 to 19 examples per type the lower bounds are wide, which is why the gate asks for about 60 per type before anyone acts on it. On the capacity side, reviewing what the judge flagged finds about 81 real gaps a day against 23 for a random sample, at about R$ 10 per gap found instead of R$ 26.

Full output: `results/llm_judge/report.md` (judge) and `results/rules_same_200/report.md` (rules on the same 200).

## Capacity, in numbers

Assumptions (illustrative, in `src/evaluate.py`): 4,000 chats a day, 5 analysts reviewing 20 each, R$ 6 per human review.

| Method | Reviews a day | Real gaps found a day | Share of all gaps | Cost per gap found |
|---|---|---|---|---|
| Compliance scorecard only | 100 | 0 | 0% | n/a |
| Random sample, reviewer judges the outcome | 100 | 26 | 2% | R$ 23 |
| Detector scans everything, people review the flagged (rules) | 100 | 65 | 6% | R$ 9 |

Even the best human review reaches a few percent of all gaps. The larger lever is for a validated AI judge to score everything and feed coaching, with people reviewing the exceptions.

## Limitations

- **Anonymized and modified conversations, with constructed gaps.** Detecting the evaluation gaps shows the process works on these controlled examples; it does not prove performance on live chats.
- **The judge was measured in a chat session, on templated chats.** Real conversations are messier, longer and less repetitive, so expect lower numbers. 200 conversations is also a small sample, and I wrote both the generator and read the chats, which flatters the result. `--judge llm` runs the same prompt through the API with your own key.
- The rule detector and the data generator were written by the same person, so the baseline is easier than a real legacy system.
- Real policies are longer and more ambiguous than the four rules in the prompt.
- The capacity figures assume a human reviewer catches a gap when they look. In practice reviewers also miss things.

## Run it

```bash
pip install -r requirements.txt
python src/generate_data.py      # writes data/conversations.jsonl
python src/evaluate.py           # writes results/report.md, capacity.csv, rollout_gates.csv and three charts
python -m pytest -q              # 8 tests

# score the verdicts in data/llm_judge_predictions.jsonl (the 200-chat blind sample)
python src/export_blind_sample.py                # the same 200 chats, as transcripts with no labels
python src/evaluate.py --judge file --out results/llm_judge
python src/evaluate.py --sample 200 --out results/rules_same_200   # rules on the same 200

# optional: call a model through the API instead
pip install anthropic
export ANTHROPIC_API_KEY=...     # your own key
export LLM_MODEL=...             # a model name available to your account
python src/evaluate.py --judge llm
```

```
src/generate_data.py   anonymized and modified chats with constructed compliance failures and outcome gaps
src/compliance.py      the traditional scorecard: script and disclosure checks
src/outcome.py         rule detector, LLM judge, and the evidence check
src/evaluate.py        scorecard vs outcome, detector quality, capacity, rollout gates, charts
src/export_blind_sample.py   the 200 chats as unlabelled transcripts
prompts/judge.md       policy and instructions given to the LLM judge
tests/                 independence of the two layers, detector limits, evidence check
```

MIT license.
