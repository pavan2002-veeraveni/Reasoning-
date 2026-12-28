import ast
import operator
from typing import Any

from app.errors import ToolNotAllowedError

ALLOWED_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

ALLOWED_UNARYOPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

# Bounded, deterministic fixture dataset for lookup_fact tool
FIXTURE_FACTS: dict[str, str] = {
    "speed_of_light_km_s": "299792",
    "water_boiling_point_c": "100",
    "seconds_per_hour": "3600",
    "minutes_per_day": "1440",
    "days_in_leap_year": "366",
    "pi_approx": "3.14159",
    "earth_gravity_m_s2": "9.81",
    "kilometers_per_mile": "1.60934",
}


def _eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in ALLOWED_BINOPS:
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 12:
            raise ValueError("Exponent too large for safe calculator")
        if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
            raise ValueError("Division by zero")
        return float(ALLOWED_BINOPS[type(node.op)](left, right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in ALLOWED_UNARYOPS:
        return float(ALLOWED_UNARYOPS[type(node.op)](_eval_node(node.operand)))
    raise ValueError(f"Unsupported expression element: {type(node).__name__}")


def safe_calculate(expression: str) -> str:
    """Evaluate a bounded arithmetic expression using Python AST (no eval/exec)."""
    expr = expression.strip()
    if not expr or len(expr) > 120:
        raise ValueError("Expression must be 1..120 characters")
    tree = ast.parse(expr, mode="eval")
    result = _eval_node(tree)
    if result.is_integer():
        return str(int(result))
    return str(round(result, 6))


def lookup_fact(key: str) -> str:
    """Lookup a key in the bounded, read-only fixture dictionary."""
    norm = key.strip().lower().replace(" ", "_")
    if norm in FIXTURE_FACTS:
        return FIXTURE_FACTS[norm]
    return f"NOT_FOUND (available keys: {', '.join(sorted(FIXTURE_FACTS.keys()))})"


ALLOWLISTED_TOOLS = {
    "calculator": {
        "description": "Evaluate an arithmetic expression (+, -, *, /, //, %, **).",
        "schema": {"expression": "string"},
    },
    "lookup_fact": {
        "description": "Lookup a known constant from the bounded fixture table.",
        "schema": {"key": "string"},
    },
}


def execute_allowlisted_tool(tool_name: str, tool_input: dict[str, Any]) -> str:
    if tool_name not in ALLOWLISTED_TOOLS:
        raise ToolNotAllowedError(f"Tool '{tool_name}' is not in the allowlist")
    if tool_name == "calculator":
        expr = str(tool_input.get("expression", ""))
        return safe_calculate(expr)
    if tool_name == "lookup_fact":
        key = str(tool_input.get("key", ""))
        return lookup_fact(key)
    raise ToolNotAllowedError(f"Tool '{tool_name}' has no handler")
