"""Typed, agent-constructed tables. No SQL execution or hidden PDF parsing."""
from decimal import Decimal, localcontext
from .model import citations, fields, label
from .numeric import WorkbenchError, arithmetic_context, bounded, name, number


def validate_table(arguments, known_pages):
    fields(arguments, {"table_id", "columns", "rows", "note"})
    name(arguments["table_id"])
    label(arguments["note"], 2000)
    columns, rows = arguments["columns"], arguments["rows"]
    if not isinstance(columns, dict) or not 1 <= len(columns) <= 30:
        raise WorkbenchError("table requires 1..30 columns")
    for key, column in columns.items():
        name(key)
        fields(column, {"type", "unit"})
        if column["type"] not in {"text", "decimal"}:
            raise WorkbenchError("column type must be text or decimal")
        label(column["unit"], 80)
    if not isinstance(rows, list) or not 1 <= len(rows) <= 500:
        raise WorkbenchError("table requires 1..500 rows")
    for row in rows:
        fields(row, columns)
        for key, cell in row.items():
            fields(cell, {"value", "citations"})
            citations(cell["citations"], known_pages)
            if columns[key]["type"] == "decimal":
                number(cell["value"])
            else:
                label(cell["value"], 2000)
    return arguments


def query_table(arguments, tables):
    fields(arguments, {"table_id"}, {"where", "columns", "offset", "limit", "aggregate"})
    table_id = name(arguments["table_id"])
    if table_id not in tables:
        raise WorkbenchError("unknown table")
    table = tables[table_id]
    columns = arguments.get("columns", list(table["columns"]))
    if not isinstance(columns, list) or not columns or any(not isinstance(x, str) for x in columns) or len(set(columns)) != len(columns) or not set(columns) <= table["columns"].keys():
        raise WorkbenchError("columns must be unique existing names")
    conditions = arguments.get("where", [])
    if not isinstance(conditions, list) or len(conditions) > 10:
        raise WorkbenchError("where must contain at most 10 conditions")
    predicates = []
    for condition in conditions:
        fields(condition, {"column", "op", "value"})
        key = name(condition["column"])
        if key not in table["columns"]:
            raise WorkbenchError("unknown filter column")
        op = condition["op"]
        if op not in {"eq", "ne", "lt", "le", "gt", "ge"}:
            raise WorkbenchError("filter operator must be eq/ne/lt/le/gt/ge")
        numeric = table["columns"][key]["type"] == "decimal"
        value = number(condition["value"]) if numeric else label(condition["value"], 2000)
        if not numeric and op not in {"eq", "ne"}:
            raise WorkbenchError("text filters support eq/ne only")
        predicates.append((key, op, value, numeric))
    rows = []
    for index, row in enumerate(table["rows"]):
        keep = True
        for key, op, value, numeric in predicates:
            left = number(row[key]["value"]) if numeric else row[key]["value"]
            if not {"eq": left == value, "ne": left != value, "lt": left < value, "le": left <= value, "gt": left > value, "ge": left >= value}[op]:
                keep = False
                break
        if keep:
            rows.append((index, row))
    offset, limit = arguments.get("offset", 0), arguments.get("limit", 50)
    if type(offset) is not int or not 0 <= offset <= 500 or type(limit) is not int or not 1 <= limit <= 100:
        raise WorkbenchError("offset must be 0..500 and limit 1..100")
    result = {"table_id": table_id, "matched_rows": len(rows), "columns": {k: table["columns"][k] for k in columns},
              "rows": [{"source_row": i, "cells": {k: row[k] for k in columns}} for i, row in rows[offset:offset + limit]],
              "next_offset": offset + limit if offset + limit < len(rows) else None,
              "provenance_status": "Agent-constructed table; source support not verified."}
    if "aggregate" in arguments:
        agg = arguments["aggregate"]
        fields(agg, {"column", "op"})
        column = name(agg["column"])
        if column not in table["columns"] or table["columns"][column]["type"] != "decimal" or agg["op"] not in {"sum", "min", "max", "mean"}:
            raise WorkbenchError("aggregate requires decimal column and sum/min/max/mean")
        if not rows:
            aggregate_value = None
        else:
            values = [number(row[column]["value"]) for _, row in rows]
            with localcontext(arithmetic_context()):
                if agg["op"] == "sum":
                    v = sum(values, Decimal(0))
                elif agg["op"] == "mean":
                    v = sum(values, Decimal(0)) / Decimal(len(values))
                else:
                    v = {"min": min, "max": max}[agg["op"]](values)
                aggregate_value = str(bounded(v))
        value_refs = {(r["doc_id"], r["page"]) for _, row in rows for r in row[column]["citations"]}
        # Membership is part of the claimed aggregate. Preserve evidence for
        # inclusion AND exclusion, even when filter columns are projected out.
        selection_columns = sorted({key for key, _, _, _ in predicates})
        selection_refs = {(r["doc_id"], r["page"]) for row in table["rows"]
                          for key in selection_columns for r in row[key]["citations"]}
        refs = sorted(value_refs | selection_refs)
        result["aggregate"] = {**agg, "decimal": aggregate_value, "unit": table["columns"][column]["unit"],
                               "row_count": len(rows), "scope": "all filtered rows before pagination",
                               "citations": [{"doc_id": d, "page": p} for d, p in refs],
                               "value_citations": [{"doc_id": d, "page": p} for d, p in sorted(value_refs)],
                               "selection_citations": [{"doc_id": d, "page": p} for d, p in sorted(selection_refs)],
                               "selection_columns": selection_columns}
    return result
