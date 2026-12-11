"""Bounded Decimal expression interpreter. Never evals or compiles input."""
from __future__ import annotations

import ast
import re
from decimal import Context, Decimal, DecimalException, ROUND_HALF_EVEN, ROUND_HALF_UP, localcontext


def arithmetic_context(precision=50):
    """Fresh context: never inherit caller rounding, traps or exponent limits."""
    return Context(prec=precision, rounding=ROUND_HALF_EVEN, Emin=-999999,
                   Emax=999999, capitals=1, clamp=0, flags=[], traps=[])


class WorkbenchError(ValueError):
    pass


def name(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", value):
        raise WorkbenchError("identifier must be 1..64 ASCII letters/digits/underscores, starting with a letter")
    return value


def source_id(value):
    """Public benchmark document IDs are not formula variable names."""
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value):
        raise WorkbenchError("source ID must use 1..128 ASCII letters/digits/dot/dash/underscore")
    return value


def number(value):
    if not isinstance(value, str) or len(value) > 80 or not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d{1,3})?", value):
        raise WorkbenchError("numeric values must be decimal strings of at most 80 characters")
    result = Decimal(value)
    if not result.is_finite() or result.copy_abs() > Decimal("1e100") or (result and result.adjusted() < -100):
        raise WorkbenchError("numeric magnitude outside 1e-100..1e100")
    return result


def bounded(value):
    if not value.is_finite() or value.copy_abs() > Decimal("1e100") or (value and value.adjusted() < -100):
        raise WorkbenchError("calculation result outside finite supported magnitude")
    return value


class Expression:
    def __init__(self, expression):
        if not isinstance(expression, str) or not 1 <= len(expression) <= 512:
            raise WorkbenchError("expression requires 1..512 characters")
        self.text = expression.strip()
        try:
            self.tree = ast.parse(self.text, mode="eval")
        except (SyntaxError, ValueError, RecursionError) as exc:
            raise WorkbenchError("invalid expression syntax") from exc
        if sum(1 for _ in ast.walk(self.tree)) > 128:
            raise WorkbenchError("expression exceeds 128 syntax nodes")
        self.dependencies = set()
        self._check(self.tree.body, 0)

    def _check(self, node, depth):
        if depth > 16:
            raise WorkbenchError("expression exceeds nesting limit")
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            number(ast.get_source_segment(self.text, node))
        elif isinstance(node, ast.Name):
            self.dependencies.add(name(node.id))
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            self._check(node.operand, depth + 1)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)):
            self._check(node.left, depth + 1)
            self._check(node.right, depth + 1)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"min", "max", "abs"} and not node.keywords:
            if not 1 <= len(node.args) <= 20 or (node.func.id == "abs" and len(node.args) != 1):
                raise WorkbenchError("invalid function arity")
            for arg in node.args:
                self._check(arg, depth + 1)
        else:
            raise WorkbenchError("only decimals, names, + - * / ** and min/max/abs are supported")

    def evaluate(self, values):
        missing = self.dependencies - values.keys()
        if missing:
            raise WorkbenchError("unknown inputs: " + ", ".join(sorted(missing)))
        def visit(node):
            if isinstance(node, ast.Constant):
                return number(ast.get_source_segment(self.text, node))
            if isinstance(node, ast.Name):
                return values[node.id]
            if isinstance(node, ast.UnaryOp):
                v = visit(node.operand)
                return v if isinstance(node.op, ast.UAdd) else -v
            if isinstance(node, ast.Call):
                args = [visit(a) for a in node.args]
                return {"min": min, "max": max, "abs": abs}[node.func.id](*args) if node.func.id == "abs" else {"min": min, "max": max}[node.func.id](args)
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Add):
                result = left + right
            elif isinstance(node.op, ast.Sub):
                result = left - right
            elif isinstance(node.op, ast.Mult):
                result = left * right
            elif isinstance(node.op, ast.Div):
                result = left / right
            else:
                if right != right.to_integral_value() or abs(right) > 120:
                    raise WorkbenchError("power exponent must be an integer in -120..120")
                result = left ** int(right)
            return bounded(result)
        try:
            with localcontext(arithmetic_context()):
                return bounded(visit(self.tree.body))
        except (DecimalException, OverflowError, ZeroDivisionError) as exc:
            raise WorkbenchError("undefined or out-of-bounds calculation") from exc


def round_number(value, places, rounding):
    if type(places) is not int or not 0 <= places <= 12 or rounding not in {"half_even", "half_up"}:
        raise WorkbenchError("rounding requires places 0..12 and half_even or half_up")
    with localcontext(arithmetic_context(120)):
        return value.quantize(Decimal(1).scaleb(-places), rounding={"half_even": ROUND_HALF_EVEN, "half_up": ROUND_HALF_UP}[rounding])
