from typing import Any

class SafeExpressions:
    """Tiny allowlisted expression engine; intentionally does not eval arbitrary Python."""
    @staticmethod
    def transform(name: str | None, value: Any):
        if name in (None, "identity"): return value
        if name == "count":
            return len(value) if hasattr(value, "__len__") else 0
        if name == "is_nonempty":
            return bool(value)
        raise ValueError(f"unsupported transform expression: {name}")

    @staticmethod
    def condition(name: str | None, value: Any) -> bool:
        if name == "truthy": return bool(value)
        if name == "nonempty": return bool(value)
        if name == "empty": return not bool(value)
        raise ValueError(f"unsupported condition expression: {name}")
