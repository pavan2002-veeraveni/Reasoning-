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

# Bounded, deterministic, read-only fixture dataset for lookup_fact tool
FIXTURE_FACTS: dict[str, str] = {
    # Numeric / scientific constants (preserved for backwards compatibility)
    "speed_of_light_km_s": "299792",
    "water_boiling_point_c": "100",
    "seconds_per_hour": "3600",
    "minutes_per_day": "1440",
    "days_in_leap_year": "366",
    "pi_approx": "3.14159",
    "earth_gravity_m_s2": "9.81",
    "kilometers_per_mile": "1.60934",
    # Reasoning & AI concepts
    "chain_of_thought": "Chain-of-Thought (CoT) prompts a model to break complex problems into concise, checkable intermediate reasoning steps before stating a final answer.",
    "self_consistency": "Self-Consistency samples multiple independent reasoning paths (e.g. n=5 at T=0.8), normalizes each answer, and picks the majority vote to reduce single-sample errors.",
    "react": "ReAct interleaves Thought, Action (calling allowlisted tools), and Observation steps in a bounded loop until the agent calls finish with a grounded answer.",
    "verifier": "A Second-Call Verifier uses a distinct model call to judge whether a proposed answer logically follows from its supplied reasoning steps (consistency, not universal truth).",
    "llm": "A Large Language Model (LLM) is a transformer-based neural network trained on large text corpora to predict tokens and perform reasoning, summarization, and generation tasks.",
    "rag": "Retrieval-Augmented Generation (RAG) retrieves relevant external documents before generation so LLM answers stay grounded in up-to-date or private context.",
    "transformer": "The Transformer architecture uses self-attention mechanisms to weigh relationships between all tokens in a sequence in parallel, powering modern LLMs.",
    "machine_learning": "Machine Learning enables software systems to learn patterns from data and generalize predictions without explicitly coding every decision rule.",
    # Software engineering, security & web concepts
    "rbac": "Role-Based Access Control (RBAC) restricts actions and data access by assigning permissions to roles (admin, assessor, viewer) rather than individual users.",
    "jwt": "JSON Web Token (JWT) is a signed token (header.payload.signature) carrying verifiable claims like user ID, role, and expiration for stateless API authentication.",
    "http_401_vs_403": "HTTP 401 (Unauthorized) means authentication is missing or invalid; HTTP 403 (Forbidden) means you are authenticated, but your role lacks permission.",
    "rest_api": "A REST API exposes resources over HTTP using standard verbs (GET, POST, PUT, PATCH, DELETE), stateless requests, JSON payloads, and semantic status codes.",
    "fastapi": "FastAPI is a high-performance Python web framework built on ASGI and Pydantic that provides automatic request validation, dependency injection, and OpenAPI docs.",
    "react_js": "React is a component-based JavaScript/TypeScript library for building declarative, stateful user interfaces with efficient DOM updates.",
    "postgresql": "PostgreSQL is an ACID-compliant open-source relational database supporting rich JSON indexing, transactions, foreign keys, and scalable SQL queries.",
    "docker": "Docker packages applications and their dependencies into lightweight, reproducible containers so apps run identically across local, staging, and production.",
    "ci_cd": "CI/CD automates testing, security scans, builds, and deployments on every push or PR to catch bugs early and ship reliable releases continuously.",
    "python": "Python is a readable, dynamically typed general-purpose language widely used for web APIs, automation, data science, and AI/ML engineering.",
    # General science & geography facts
    "capital_of_france": "Paris is the capital and largest city of France.",
    "capital_of_india": "New Delhi is the capital of India.",
    "capital_of_japan": "Tokyo is the capital of Japan.",
    "water_formula": "Water has the chemical formula H2O (two hydrogen atoms bonded to one oxygen atom).",
    "photosynthesis": "Photosynthesis is the process by which plants convert sunlight, water (H2O), and carbon dioxide (CO2) into glucose and oxygen.",
    "dna": "DNA (deoxyribonucleic acid) is the double-helix molecule that stores genetic instructions for the growth and functioning of living organisms.",
    "solar_system_planets": "There are 8 planets in our solar system: Mercury, Venus, Earth, Mars, Jupiter, Saturn, Uranus, and Neptune.",
    "earth_radius_km": "Earth's mean radius is approximately 6,371 kilometers.",
}

# Keyword aliases mapping free-text queries to canonical FIXTURE_FACTS keys
FACT_ALIASES: list[tuple[tuple[str, ...], str]] = [
    (("chain of thought", "chain-of-thought", "structured reasoning", "cot"), "chain_of_thought"),
    (("self-consistency", "self consistency", "majority vote"), "self_consistency"),
    (("react loop", "react agent", "react pattern", "explain react", "what is react", "how does react"), "react"),
    (("verifier", "verification call", "second-call", "second call"), "verifier"),
    (("rbac", "role based", "role-based", "access control"), "rbac"),
    (("jwt", "json web token", "bearer token"), "jwt"),
    (("401", "403", "unauthorized vs forbidden"), "http_401_vs_403"),
    (("rest api", "restful"), "rest_api"),
    (("fastapi",), "fastapi"),
    (("postgresql", "postgres"), "postgresql"),
    (("docker", "container"), "docker"),
    (("ci/cd", "cicd", "continuous integration", "continuous deployment", "pipeline"), "ci_cd"),
    (("retrieval augmented", "retrieval-augmented", " rag"), "rag"),
    (("large language model", " llm", "llms"), "llm"),
    (("transformer", "self-attention", "attention mechanism"), "transformer"),
    (("machine learning", " ml "), "machine_learning"),
    (("python",), "python"),
    (("speed of light",), "speed_of_light_km_s"),
    (("boiling point", "water boil"), "water_boiling_point_c"),
    (("seconds in an hour", "seconds per hour"), "seconds_per_hour"),
    (("minutes in a day", "minutes per day"), "minutes_per_day"),
    (("leap year",), "days_in_leap_year"),
    (("gravity",), "earth_gravity_m_s2"),
    (("kilometers per mile", "km in a mile"), "kilometers_per_mile"),
    (("capital of france",), "capital_of_france"),
    (("capital of india",), "capital_of_india"),
    (("capital of japan",), "capital_of_japan"),
    (("chemical formula of water", "formula for water", "h2o"), "water_formula"),
    (("photosynthesis",), "photosynthesis"),
    (("dna", "deoxyribonucleic"), "dna"),
    (("solar system", "how many planets", "planets in our"), "solar_system_planets"),
    (("radius of earth", "earth radius"), "earth_radius_km"),
]


def match_fact_key(text: str) -> str | None:
    """Return the best matching FIXTURE_FACTS key for free-text input, or None."""
    norm = f" {text.strip().lower()} "
    # Direct key match
    compact = text.strip().lower().replace(" ", "_").replace("-", "_")
    if compact in FIXTURE_FACTS:
        return compact
    for phrases, key in FACT_ALIASES:
        if any(phrase in norm for phrase in phrases):
            return key
    for key in FIXTURE_FACTS:
        readable = key.replace("_", " ")
        if readable in norm:
            return key
    return None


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
    """Lookup a key or concept phrase in the bounded, read-only fixture dictionary."""
    norm = key.strip().lower().replace(" ", "_").replace("-", "_")
    if norm in FIXTURE_FACTS:
        return FIXTURE_FACTS[norm]
    matched = match_fact_key(key)
    if matched:
        return FIXTURE_FACTS[matched]
    sample_keys = ", ".join(sorted(FIXTURE_FACTS.keys())[:14])
    return (
        f"OFFLINE_NOT_FOUND: No built-in entry matched '{key.strip()[:40]}'. "
        f"Sample topics: {sample_keys}. Set OPENAI_API_KEY + MODEL_PROVIDER=openai for open-ended answers."
    )


ALLOWLISTED_TOOLS = {
    "calculator": {
        "description": "Evaluate an arithmetic expression (+, -, *, /, //, %, **).",
        "schema": {"expression": "string"},
    },
    "lookup_fact": {
        "description": "Lookup a known constant or informational concept from the bounded fixture table.",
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
