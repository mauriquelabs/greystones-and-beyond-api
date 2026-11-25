from __future__ import annotations

import subprocess
import sys

import pytest

# Seed scripts flush listings and registrations without importing identity first.
# Each model module has to register `users` itself or SQLAlchemy cannot resolve
# the foreign key.
_CASES = (
    ("wellness_api.modules.directory.models", "Listing"),
    ("wellness_api.modules.events.models", "Registration"),
)


@pytest.mark.parametrize(("module", "model"), _CASES)
def test_user_foreign_key_resolves_without_a_prior_identity_import(module: str, model: str) -> None:
    script = f"""
from sqlalchemy.orm import configure_mappers
from {module} import {model}

configure_mappers()
matches = [fk for fk in {model}.__table__.foreign_keys if fk.parent.name == "user_id"]
assert len(matches) == 1
foreign_key = matches[0]
assert foreign_key.column.table.name == "users"
assert foreign_key.column.name == "id"
"""
    completed = subprocess.run(
        [sys.executable, "-c", script],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
