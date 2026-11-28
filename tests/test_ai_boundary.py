"""Architecture boundary tests keeping all Groq SDK imports strictly inside ai/gateway.py."""

import ast
from pathlib import Path

from django.conf import settings


def test_only_ai_gateway_imports_groq() -> None:
    """No Python module outside ai/gateway.py may import or import-from groq."""
    base_dir = Path(settings.BASE_DIR)
    gateway_path = (base_dir / "ai" / "gateway.py").resolve()
    app_dirs = (
        "accounts",
        "ledger",
        "engine",
        "ai",
        "gmail_sync",
        "reports",
        "notifications",
        "config",
    )

    for app_name in app_dirs:
        app_dir = base_dir / app_name
        if not app_dir.exists():
            continue
        for py_path in app_dir.rglob("*.py"):
            if py_path.resolve() == gateway_path:
                continue
            tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        assert not (alias.name == "groq" or alias.name.startswith("groq.")), (
                            f"Direct groq import found outside ai/gateway.py: {py_path}"
                        )
                elif isinstance(node, ast.ImportFrom) and node.module:
                    assert not (node.module == "groq" or node.module.startswith("groq.")), (
                        f"Direct groq from-import found outside ai/gateway.py: {py_path}"
                    )
