# QA scorecard report (synthetic data, detector: rules)

1,500 conversations.

## 1. What the scorecard sees and what the customer got

- Script and disclosure followed: **87%**.
- Of the conversations that pass the scorecard, **26%** still had an outcome gap.
- Overall, 26% of conversations had a real gap and only 65% were both compliant and solved.

![Scorecard vs outcome](scorecard_vs_outcome.png)

## 2. How well the detector finds each gap

| gap                |   support | precision   | recall   |
|:-------------------|----------:|:------------|:---------|
| unresolved         |       124 | 54%         | 52%      |
| missed_entitlement |        57 | 56%         | 65%      |
| ignored_second     |        86 | 100%        | 73%      |
| vague_promise      |       129 | 59%         | 29%      |

Any gap: precision 65%, recall 51%.

## 3. Capacity

Assumptions: 4,000 conversations a day, 5 analysts reviewing 20 each a day, R$ 6 per human review.

| method                                                       |   reviews_per_day |   outcome_gaps_found_per_day | share_of_all_gaps   |   cost_per_gap_found |
|:-------------------------------------------------------------|------------------:|-----------------------------:|:--------------------|---------------------:|
| Compliance scorecard (script and disclosure only)            |               100 |                          0   | 0%                  |                nan   |
| Random sample, reviewer judges the outcome                   |               100 |                         26.4 | 2%                  |                 22.7 |
| Detector scans everything, people review the flagged (rules) |               100 |                         64.6 | 6%                  |                  9.3 |

![Gaps found per day](gaps_found_per_day.png)

## 4. Rollout gates

A gap type moves from shadow mode to flagging only if precision >= 80% and recall >= 60% on a double-labelled sample of 200.

| gap                |   support | precision   | precision_ci_low   | recall   | recall_ci_low   | phase                |
|:-------------------|----------:|:------------|:-------------------|:---------|:----------------|:---------------------|
| unresolved         |        18 | 67%         | 44%                | 67%      | 44%             | Phase 1: shadow only |
| missed_entitlement |         8 | 71%         | 36%                | 62%      | 31%             | Phase 1: shadow only |
| ignored_second     |        12 | 100%        | 65%                | 58%      | 32%             | Phase 1: shadow only |
| vague_promise      |        15 | 83%         | 44%                | 33%      | 15%             | Phase 1: shadow only |

With 200 chats there are only 8 to 18 examples per gap type, so the lower bounds are wide. A real gate should use a sample stratified by gap type, with about 60 examples of each.

Once a type is live, sample unflagged chats to estimate what is being missed: about 586 of them give a miss rate within 3 points (roughly 16% of unflagged chats still hide a gap here).

![Rollout gates](rollout_gates.png)
