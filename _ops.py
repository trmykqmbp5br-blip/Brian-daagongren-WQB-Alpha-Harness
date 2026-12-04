import json
d=json.load(open('wqb_harness/data/operators_registry.json',encoding='utf-8'))
if isinstance(d,dict):
    items = d.get('operators') or d
    if isinstance(items, dict):
        names=sorted(items)
    else:
        names=sorted(x.get('name') for x in items)
else:
    names=sorted(x.get('name') for x in d)
print(len(names))
print(names)
