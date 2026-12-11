"""Named formula graphs and scenarios, with explicit input provenance."""
from .numeric import Expression, WorkbenchError, name, number, round_number, source_id


def fields(value, required, optional=()):
    if not isinstance(value, dict) or not set(required) <= value.keys() or value.keys() - set(required) - set(optional):
        raise WorkbenchError(f"required fields: {sorted(required)}; optional: {sorted(optional)}")


def label(value, maximum=200):
    if not isinstance(value, str) or not 1 <= len(value) <= maximum:
        raise WorkbenchError(f"label requires 1..{maximum} characters")
    return value


def citations(items, known_pages):
    if not isinstance(items, list) or len(items) > 20:
        raise WorkbenchError("citations must be an array of at most 20 source references")
    seen = set()
    for ref in items:
        fields(ref, {"doc_id", "page"})
        source_id(ref["doc_id"])
        if type(ref["page"]) is not int or ref["page"] < 1:
            raise WorkbenchError("source page must be a positive physical page number")
        key = (ref["doc_id"], ref["page"])
        if key not in known_pages:
            raise WorkbenchError("source reference outside registered evidence")
        if key in seen:
            raise WorkbenchError("duplicate source reference")
        seen.add(key)
    return items


def calculate_model(arguments, known_pages):
    fields(arguments, {"inputs", "formulas"}, {"scenarios"})
    inputs, formulas = arguments["inputs"], arguments["formulas"]
    scenarios = arguments.get("scenarios", [])
    if not isinstance(inputs, dict) or not 1 <= len(inputs) <= 100:
        raise WorkbenchError("inputs must contain 1..100 named values")
    if not isinstance(formulas, dict) or not 1 <= len(formulas) <= 100:
        raise WorkbenchError("formulas must contain 1..100 named expressions")
    if not isinstance(scenarios, list) or len(scenarios) > 20:
        raise WorkbenchError("at most 20 scenarios supported")
    if inputs.keys() & formulas.keys():
        raise WorkbenchError("input and formula names must be distinct")
    initial = {}
    for key, item in inputs.items():
        name(key)
        fields(item, {"value", "unit", "kind", "citations", "note"})
        initial[key] = number(item["value"])
        label(item["unit"], 80)
        label(item["note"], 1000)
        citations(item["citations"], known_pages)
        if item["kind"] not in {"reported", "assumption", "derived"}:
            raise WorkbenchError("input kind must be reported, assumption or derived")
        if item["kind"] == "reported" and not item["citations"]:
            raise WorkbenchError("reported inputs require a source reference")
    parsed = {}
    for key, item in formulas.items():
        name(key)
        fields(item, {"expression", "unit"}, {"rounding"})
        label(item["unit"], 80)
        parsed[key] = Expression(item["expression"])
        if "rounding" in item:
            fields(item["rounding"], {"places", "mode"})
            round_number(number("0"), item["rounding"]["places"], item["rounding"]["mode"])
        unknown = parsed[key].dependencies - (inputs.keys() | formulas.keys())
        if unknown:
            raise WorkbenchError("unknown model names: " + ", ".join(sorted(unknown)))
    order, remaining = [], dict(parsed)
    available = set(inputs)
    while remaining:
        ready = sorted(k for k, expr in remaining.items() if expr.dependencies <= available)
        if not ready:
            raise WorkbenchError("cyclic formula dependencies")
        for key in ready:
            order.append(key)
            available.add(key)
            del remaining[key]
    def solve(overrides):
        values = dict(initial)
        values.update(overrides)
        records = {}
        source_refs = {k: {(r["doc_id"], r["page"]) for r in v["citations"]} for k, v in inputs.items()}
        for key in order:
            raw = parsed[key].evaluate(values)
            item = formulas[key]
            v = round_number(raw, item["rounding"]["places"], item["rounding"]["mode"]) if "rounding" in item else raw
            values[key] = v
            refs = set().union(*(source_refs[d] for d in parsed[key].dependencies)) if parsed[key].dependencies else set()
            source_refs[key] = refs
            records[key] = {"decimal": str(v), "unrounded_decimal": str(raw), "unit": item["unit"],
                            "expression": item["expression"], "dependencies": sorted(parsed[key].dependencies),
                            "citations": [{"doc_id": d, "page": p} for d, p in sorted(refs)],
                            "rounding": item.get("rounding")}
        return records
    results = [{"name": "base", "overrides": {}, "results": solve({})}]
    names = {"base"}
    for scenario in scenarios:
        fields(scenario, {"name", "overrides", "note"})
        scenario_name = name(scenario["name"])
        label(scenario["note"], 1000)
        if scenario_name in names:
            raise WorkbenchError("scenario names must be unique and cannot be base")
        names.add(scenario_name)
        overrides = scenario["overrides"]
        if not isinstance(overrides, dict) or not overrides or not overrides.keys() <= inputs.keys():
            raise WorkbenchError("scenario overrides must name existing inputs")
        numeric = {k: number(v) for k, v in overrides.items()}
        results.append({"name": scenario_name, "overrides": overrides, "note": scenario["note"], "results": solve(numeric)})
    return {"precision_digits": 50, "default_rounding": "half_even", "formula_order": order,
            "inputs": inputs, "scenarios": results,
            "provenance_status": "References resolve; their support for values is not verified. Overrides are authored scenarios.",
            "unit_status": "Unit labels are declarations; conversions and dimensional consistency are the agent's responsibility."}
