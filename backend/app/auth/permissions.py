from typing import Literal

Role = Literal["admin", "assessor", "viewer"]

VALID_ROLES: tuple[Role, ...] = ("admin", "assessor", "viewer")

# Single source of truth for RBAC module permissions
ROLE_PERMISSIONS: dict[Role, frozenset[str]] = {
    "admin": frozenset(
        {
            "runs:read_all",
            "runs:create_reasoning",
            "runs:create_benchmark",
            "runs:delete_any",
            "config:read",
            "config:write",
            "users:manage",
        }
    ),
    "assessor": frozenset(
        {
            "runs:read_own",
            "runs:create_reasoning",
            "runs:delete_own",
            "config:read",
        }
    ),
    "viewer": frozenset(
        {
            "runs:read_all",
            "config:read",
        }
    ),
}

REASONING_TASKS: frozenset[str] = frozenset({"structured", "consistency", "react", "verifier"})
ALL_TASKS: tuple[str, ...] = ("structured", "consistency", "react", "verifier", "benchmark")


def has_permission(role: str, permission: str) -> bool:
    perms = ROLE_PERMISSIONS.get(role, frozenset())  # type: ignore[arg-type]
    return permission in perms


def permissions_for_role(role: str) -> list[str]:
    return sorted(ROLE_PERMISSIONS.get(role, frozenset()))  # type: ignore[arg-type]


def allowed_tasks_for_role(role: str) -> list[str]:
    tasks: list[str] = []
    if has_permission(role, "runs:create_reasoning"):
        tasks.extend(["structured", "consistency", "react", "verifier"])
    if has_permission(role, "runs:create_benchmark"):
        tasks.append("benchmark")
    return tasks


def can_view_run(user_id: str, role: str, run_owner_id: str | None) -> bool:
    if has_permission(role, "runs:read_all"):
        return True
    if has_permission(role, "runs:read_own"):
        return run_owner_id == user_id or run_owner_id is None
    return False


def can_delete_run(user_id: str, role: str, run_owner_id: str | None) -> bool:
    if has_permission(role, "runs:delete_any"):
        return True
    if has_permission(role, "runs:delete_own"):
        return run_owner_id == user_id
    return False
