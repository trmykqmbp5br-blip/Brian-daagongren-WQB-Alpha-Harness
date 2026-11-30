---
title: "Decay Functions vs. Simple Moving Averages – Does It Matter?"
type: forum_insight
permalink: memory/forum_insights/forum_37336147989015_decay-functions-vs-simple-movin
item_id: 37336147989015
votes: 0
tags: [forum, concentrated_weight]
---

# Decay Functions vs. Simple Moving Averages – Does It Matter?

## Observations
- [summary] I've been experimenting with replacing ts_mean() operations with decay_linear() or other weighted approaches. Sometimes it improves performance, sometimes it doesn't move the needle at all.

Is there a systematic way to determine when decay functions add value versus when simple averages are sufficient? Or is this purely empirical – test both and see?

Would love to hear if anyone has developed intuition around this choice.
- [code_template] `ts_mean() operations with decay_linear()`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
