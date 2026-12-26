"""Pure bounded arithmetic for explicit calculations. Never evaluate user code."""

import ast
import operator
import math
import re

OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.FloorDiv: operator.floordiv,
}


def _value(node):
    if isinstance(node, ast.Constant) and type(node.value) in {float, int}:
        value = node.value
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = _value(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
    elif isinstance(node, ast.BinOp) and type(node.op) in OPS:
        left, right = _value(node.left), _value(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 20:
            raise ValueError()
        value = OPS[type(node.op)](left, right)
    else:
        raise ValueError()
    if (
        type(value) not in {float, int}
        or abs(value) > 1e100
        or not math.isfinite(value)
    ):
        raise ValueError()
    return value


def calculate(message):
    expr = re.sub(
        r"^(?:(?:calculate|compute|what is|احسبلي|احسب|كام)\s+)",
        "",
        message.strip(),
        flags=re.I,
    )
    expr = (
        expr.rstrip("=؟? ")
        .translate(str.maketrans("٠١٢٣٤٥٦٧٨٩×÷٫", "0123456789*/."))
        .replace("^", "**")
    )
    if (
        len(expr) > 180
        or not re.fullmatch(r"[\d()+*/%. -]+", expr)
        or not re.search(r"[+*/%-]", expr)
    ):
        return None
    try:
        result = _value(ast.parse(expr, mode="eval").body)
        return str(result) if type(result) is int else format(result, ".14g")
    except (ValueError, SyntaxError, ArithmeticError):
        return None
