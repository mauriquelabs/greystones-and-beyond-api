"""allow the admin role

Revision ID: 0002_add_admin_role
Revises: 0001_phase1_b0_to_b3_schema
Create Date: 2026-11-25 03:04:00.000000

"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0002_add_admin_role"
down_revision: str | None = "0001_phase1_b0_to_b3_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ADMIN_ROLES = (
    "roles <@ ARRAY['member', 'practitioner', 'business', 'operator', 'admin']::varchar[]"
)
_PREVIOUS_ROLES = "roles <@ ARRAY['member', 'practitioner', 'business', 'operator']::varchar[]"


def upgrade() -> None:
    op.drop_constraint(op.f("ck_users_roles_allowed"), "users", type_="check")
    op.create_check_constraint(op.f("ck_users_roles_allowed"), "users", _ADMIN_ROLES)


def downgrade() -> None:
    op.drop_constraint(op.f("ck_users_roles_allowed"), "users", type_="check")
    op.create_check_constraint(op.f("ck_users_roles_allowed"), "users", _PREVIOUS_ROLES)
