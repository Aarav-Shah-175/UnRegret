"""Architecture boundary tests enforcing pure-Python isolation in engine/."""

import ast
from pathlib import Path

from django.conf import settings


def test_engine_has_no_django_imports() -> None:
    """Every module inside engine/ must remain strictly free of Django imports."""
    engine_dir = Path(settings.BASE_DIR) / "engine"
    py_files = list(engine_dir.rglob("*.py"))
    assert py_files, "Expected at least engine/__init__.py to exist"

    for path in py_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("django"), (
                        f"Django import '{alias.name}' found in {path}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("django"), (
                    f"Django import 'from {node.module}' found in {path}"
                )


def test_engine_not_in_installed_apps() -> None:
    """Pure-Python rules engine should not be registered as a Django app."""
    assert "engine" not in settings.INSTALLED_APPS
