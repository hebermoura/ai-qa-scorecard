# QA scorecard report (synthetic data, detector: llm_judge (read in a chat session))

200 conversations.

## 1. What the scorecard sees and what the customer got

- Script and disclosure followed: **88%**.
- Of the conversations that pass the scorecard, **22%** still had an outcome gap.
- Overall, 23% of conversations had a real gap and only 69% were both compliant and solved.

![Scorecard vs outcome](scorecard_vs_outcome.png)

## 2. How well the detector finds each gap

| gap                |   support | precision   | recall   |
|:-------------------|----------:|:------------|:---------|
| unresolved         |        19 | 100%        | 100%     |
| missed_entitlement |         6 | 100%        | 100%     |
| ignored_second     |         8 | 100%        | 75%      |
| vague_promise      |        13 | 57%         | 100%     |

Any gap: precision 81%, recall 96%.

## 3. Capacity

Assumptions: 4,000 conversations a day, 5 analysts reviewing 20 each a day, R$ 6 per human review.

| method                                                                                    |   reviews_per_day |   outcome_gaps_found_per_day | share_of_all_gaps   |   cost_per_gap_found |
|:------------------------------------------------------------------------------------------|------------------:|-----------------------------:|:--------------------|---------------------:|
| Compliance scorecard (script and disclosure only)                                         |               100 |                          0   | 0%                  |                nan   |
| Random sample, reviewer judges the outcome                                                |               100 |                         23   | 2%                  |                 26.1 |
| Detector scans everything, people review the flagged (llm_judge (read in a chat session)) |               100 |                         81.5 | 9%                  |                  9.8 |

![Gaps found per day](gaps_found_per_day.png)

## 4. Rollout gates

A gap type moves from shadow mode to flagging only if precision >= 80% and recall >= 60% on a double-labelled sample of 200.

| gap                |   support | precision   | precision_ci_low   | recall   | recall_ci_low   | phase                    |
|:-------------------|----------:|:------------|:-------------------|:---------|:----------------|:-------------------------|
| unresolved         |        19 | 100%        | 83%                | 100%     | 83%             | Phase 2: flag for review |
| missed_entitlement |         6 | 100%        | 61%                | 100%     | 61%             | Phase 2: flag for review |
| ignored_second     |         8 | 100%        | 61%                | 75%      | 41%             | Phase 2: flag for review |
| vague_promise      |        13 | 57%         | 37%                | 100%     | 77%             | Phase 1: shadow only     |

With 200 chats there are only 6 to 19 examples per gap type, so the lower bounds are wide. A real gate should use a sample stratified by gap type, with about 60 examples of each.

Once a type is live, sample unflagged chats to estimate what is being missed: about 58 of them give a miss rate within 3 points (roughly 1% of unflagged chats still hide a gap here).

![Rollout gates](rollout_gates.png)
