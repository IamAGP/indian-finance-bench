"""Portable tool descriptions/JSON Schemas; no provider-specific prompt additions."""


def obj(properties, required=None):
    return {"type": "object", "properties": properties, "required": list(properties) if required is None else required, "additionalProperties": False}


ID = {"type": "string", "pattern": "^[A-Za-z][A-Za-z0-9_]{0,63}$"}
SOURCE_ID = {"type": "string", "pattern": "^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$"}
DECIMAL = {"type": "string", "maxLength": 80, "description": "Decimal string; numeric JSON values are rejected."}
TEXT = {"type": "string"}
CITATIONS = {"type": "array", "maxItems": 20, "items": obj({"doc_id": SOURCE_ID, "page": {"type": "integer", "minimum": 1}})}
INPUT = obj({"value": DECIMAL, "unit": TEXT, "kind": {"enum": ["reported", "assumption", "derived"]}, "citations": CITATIONS, "note": TEXT})
FORMULA = obj({"expression": {"type": "string", "maxLength": 512}, "unit": TEXT,
               "rounding": obj({"places": {"type": "integer", "minimum": 0, "maximum": 12}, "mode": {"enum": ["half_even", "half_up"]}})}, ["expression", "unit"])


def mapping(schema, maximum):
    return {"type": "object", "minProperties": 1, "maxProperties": maximum, "propertyNames": ID, "additionalProperties": schema}


def catalog():
    definitions = [
        ("calculate_model", "Evaluate your named formulas and scenario overrides using Decimal arithmetic. You choose the financial model, units and assumptions. This does not verify evidence support or accounting scope.",
         obj({"inputs": mapping(INPUT, 100), "formulas": mapping(FORMULA, 100),
              "scenarios": {"type": "array", "maxItems": 20, "items": obj({"name": ID, "overrides": mapping(DECIMAL, 100), "note": TEXT})}}, ["inputs", "formulas"])),
        ("create_table", "Store an immutable table you constructed from evidence. Citations must resolve to the assigned evidence pages; cell content is not automatically verified.",
         obj({"table_id": ID, "columns": mapping(obj({"type": {"enum": ["text", "decimal"]}, "unit": TEXT}), 30),
              "rows": {"type": "array", "minItems": 1, "maxItems": 500, "items": mapping(obj({"value": TEXT, "citations": CITATIONS}), 30)}, "note": TEXT})),
        ("query_table", "Filter, project and paginate an existing table; aggregate all matched rows before pagination. No accounting classification is inferred.",
         obj({"table_id": ID, "columns": {"type": "array", "items": ID, "minItems": 1, "uniqueItems": True},
              "where": {"type": "array", "maxItems": 10, "items": obj({"column": ID, "op": {"enum": ["eq", "ne", "lt", "le", "gt", "ge"]}, "value": TEXT})},
              "offset": {"type": "integer", "minimum": 0, "maximum": 500}, "limit": {"type": "integer", "minimum": 1, "maximum": 100},
              "aggregate": obj({"column": ID, "op": {"enum": ["sum", "min", "max", "mean"]}})}, ["table_id"])),
        ("write_artifact", "Save an immutable JSON or Markdown deliverable with a byte hash. Existing IDs cannot be overwritten; use a new ID for a revision.",
         obj({"artifact_id": ID, "format": {"enum": ["json", "markdown"]}, "content": {}})),
        ("export_table_csv", "Create a literal CSV artifact from an existing table. Formula-like cells receive an apostrophe prefix, disclosed in the receipt. Unit/citation metadata remain in the table/workspace export.",
         obj({"table_id": ID, "artifact_id": ID})),
        ("read_artifact", "Read an artifact with pagination by Unicode character offset.",
         obj({"artifact_id": ID, "offset": {"type": "integer", "minimum": 0}, "max_chars": {"type": "integer", "minimum": 1, "maximum": 12000}}, ["artifact_id"])),
        ("list_workspace", "List tables and artifacts with content hashes and counts.", obj({})),
    ]
    return [{"name": n, "description": d, "input_schema": s} for n, d, s in definitions]
