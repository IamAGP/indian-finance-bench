"""Compare pre-extracted financial fields without inferring units or periods from prose."""
from decimal import Decimal, InvalidOperation, localcontext

# Multipliers convert to a canonical unit within the dimension.
UNITS = {
    "INR crore": ("INR", Decimal("10")),
    "INR million": ("INR", Decimal(1)),
    "INR billion": ("INR", Decimal("1000")),
    "USD million": ("USD", Decimal(1)),
    "USD billion": ("USD", Decimal("1000")),
    "percentage points": ("rate difference", Decimal(1)),
    "basis points": ("rate difference", Decimal("0.01")),
    "percent level": ("rate level", Decimal(1)),
    "relative percent": ("relative rate of change", Decimal(1)),
}

def decimal_value(value):
    if not isinstance(value, (str, int, Decimal)) or isinstance(value, bool):
        raise ValueError("use a decimal string, integer or Decimal")
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("invalid decimal") from exc
    if not parsed.is_finite() or len(parsed.as_tuple().digits) > 30 or abs(parsed.as_tuple().exponent) > 30:
        raise ValueError("invalid or out-of-bounds decimal")
    return parsed

def compare(candidate, reference, *, enforce_output_unit=False):
    """Inputs must already identify one measure. Tolerance is in reference units."""
    required = ("entity", "period", "measure", "unit", "value")
    if any(not isinstance(reference.get(k), str) or not reference[k] for k in required[:-1]):
        raise ValueError("invalid reference field contract")
    target = decimal_value(reference["value"])
    tolerance = decimal_value(reference["absoluteTolerance"])
    if tolerance < 0 or reference["unit"] not in UNITS:
        raise ValueError("unsupported reference contract")
    if candidate is None or any(candidate.get(k) is None for k in required):
        return {"semantic": "undetermined", "representation": "incomplete"}
    got_unit = candidate["unit"]
    form = "wrong_unit" if enforce_output_unit and got_unit != reference["unit"] else "pass"
    if any(candidate[k] != reference[k] for k in ("entity","period","measure")):
        return {"semantic": "incorrect", "representation": form, "reason": "scope_period_or_measure"}
    if got_unit not in UNITS:
        return {"semantic": "undetermined", "representation": "unknown_unit"}
    got_dim, got_scale = UNITS[got_unit]
    expect_dim, expect_scale = UNITS[reference["unit"]]
    if got_dim != expect_dim:
        return {"semantic": "incorrect", "representation": form, "reason": "incompatible_dimension"}
    try:
        got = decimal_value(candidate["value"])
    except ValueError:
        return {"semantic": "undetermined", "representation": "invalid_number"}
    with localcontext() as ctx:
        ctx.prec = 128
        difference = abs(got * got_scale - target * expect_scale)
        passed = difference <= tolerance * expect_scale
        return {"semantic": "correct" if passed else "incorrect", "representation": form,
                "absoluteErrorInReferenceUnit": str(difference / expect_scale)}
