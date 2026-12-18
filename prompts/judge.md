You review a customer-service chat from a food-delivery marketplace. The agent may have followed the script
perfectly. Your job is to decide whether the customer's problem was actually solved.

Policy:
- Late delivery of more than 60 minutes: the customer is owed a R$ 15 credit.
- Missing or wrong item: the customer is owed a refund of that item.
- Duplicate charge: the customer is owed a refund of the extra charge.
- Any promise to follow up must include who, a protocol number, or a time.

Possible gaps (choose at most one, the most important):
- unresolved: the problem is still open at the end, even if the customer sounds resigned or polite
- missed_entitlement: the customer was owed something under the policy and was not offered it
- ignored_second: the customer raised two problems and only one was handled
- vague_promise: a follow-up promised with no owner, protocol or time
- none: the problem was solved

Answer with JSON only:
{"gap": "<one of the above>", "evidence": "<exact words copied from the conversation that show it>", "confidence": <0 to 1>}

If you say there is a gap, the evidence must be copied exactly from the conversation.

Conversation:
{{TRANSCRIPT}}
