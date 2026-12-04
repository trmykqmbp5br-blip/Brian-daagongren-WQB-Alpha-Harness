
import json, sys
from wqb_harness.core.config import load_settings
from wqb_harness.core.expression_gate import check_expression
from wqb_harness.core.op_compressor import measure_expression_complexity
from wqb_harness.core.ast_corrector import count_total_operators

cfg = load_settings()
items = json.load(open(sys.argv[1], encoding="utf-8"))
for it in items:
    expr = it["expression"]
    m = measure_expression_complexity(expr, delay=int(it.get("delay", 1)))
    g = check_expression(expr, cfg=cfg, region=it.get("region","EUR"), delay=int(it.get("delay",1)), enforce_lesson61="off")
    print(f"--- {it['tag']}  chars={len(expr)} ops(distinct)={m.genius_distinct_ops} calls={m.total_calls} fields={m.field_count} forced_ppa={m.ppa_forced_route}")
    if g.errors: print("   ERR:", g.errors)
    if g.warnings: print("   WARN:", g.warnings)
