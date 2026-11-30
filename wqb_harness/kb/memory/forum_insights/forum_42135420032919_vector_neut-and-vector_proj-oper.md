---
title: "Vector_neut and Vector_proj operators in Alpha research"
type: forum_insight
permalink: memory/forum_insights/forum_42135420032919_vector_neut-and-vector_proj-oper
item_id: 42135420032919
votes: 0
tags: [forum, self_correlation]
---

# Vector_neut and Vector_proj operators in Alpha research

## Observations
- [summary] When working with vector datasets in WorldQuant Brain, two operators can help you extract or remove information relative to another vector:
`vector_proj()`
and
`vector_neut()`

📌
`vector_proj(x, y)`
– Project one vector onto another

This operator returns the component of vector
x
that lies in the direction of vector
y

Think of it as asking:

"How much of x can be explained by y?"

Use it when you want to isolate the portion of a vector signal that aligns with a reference vector.

Example:

`vector_proj(vec_feature1, vec_feature2)`

This extracts the part of
`vec_feature1`
that moves along the direction of
`vec_feature2`

`vector_neut(x, y)`
– Neutralize a vector against another

This operator removes the component of
x
that is explained by
y

Conceptually:

`vector_neut(x, y) = x − vector_proj(x, y)`

Now you're left with only the information in
x
that is orthogonal (independent) to
y

Example:

`vector_neut(vec_feature1, vec_feature2)`

This produces a version of
`vec_feature1`
with the influence of
`vec_feature2`
removed.

When should you use them?

Use
- [code_template] `vector_neut(x, y)`
- [code_template] `vector_neut(x, y) = x − vector_proj(x, y)`
- [code_template] `vector_neut(vec_feature1, vec_feature2)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
