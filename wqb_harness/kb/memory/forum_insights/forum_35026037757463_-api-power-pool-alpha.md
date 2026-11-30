---
title: "【免费API】使用大模型自动生成Power Pool Alpha描述"
type: forum_insight
permalink: memory/forum_insights/forum_35026037757463_-api-power-pool-alpha
item_id: 35026037757463
votes: 0
tags: [forum, general]
---

# 【免费API】使用大模型自动生成Power Pool Alpha描述

## Observations
- [summary] 一个好用的函数提供给大家，调用这个函数可以自动生成alpha的描述，模型调用的硅基流动的，免费

def get_description_ai(regular):

"""

Generate AI-based description for alpha using SiliconFlow API.

Args:

regular (str): The alpha expression code

Returns:

str: AI-generated description or error message

"""

url = "
https://api.siliconflow.cn/v1/chat/completions
"

question = f"""

Assume the role of a senior quantitative analyst at a leading hedge fund. Your primary task is to deconstruct and interpret alpha expressions within the WorldQuant Brain framework. For the given expression, provide a concise and professional analysis in English, strictly adhering to the following three-line template without any additional text, headings, or character counts.

**Alpha Expression to Analyze:**

{regular}

**Output Template (Must Follow Exactly):**

Idea: [Concise one-sentence investment hypothesis]

Rationale for data used: [Specific datasets/fields and their relevance]

Rationale for operators used: [Key functions/operations and their purpose]

**Examples for Guidance:**

**Example 1:**

- Alpha: "ts_rank(volume, 10)"

- Idea: Capture short-term reversal signals by identifying periods of abnormally high or low trading volume activity.

- Rationale for data used: Volume data is used as a proxy for market participation and interest intensity.

- Rationale for operators used: Ts_rank calculates the cross-sectional percentile ranking over a 10-day window, highligh
- [code_template] `ts_rank(volume, 10)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
