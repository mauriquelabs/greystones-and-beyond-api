"""Role catalog.

Add a role by adding a `Role` member, shipping a migration that updates
`ck_users_roles_allowed`, and granting the privileges it should have.
Add it to `ASSIGNABLE_ROLES` and `AssignableRole` only when an admin may
create it. Those two must list the same values.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal, get_args


class Role(StrEnum):
    MEMBER = "member"
    PRACTITIONER = "practitioner"
    BUSINESS = "business"
    OPERATOR = "operator"
    ADMIN = "admin"


PUBLISH: frozenset[Role] = frozenset({Role.OPERATOR, Role.ADMIN})
MANAGE_ACCOUNTS: frozenset[Role] = frozenset({Role.ADMIN})
ASSIGNABLE_ROLES: frozenset[Role] = frozenset({Role.OPERATOR})

AssignableRole = Literal[Role.OPERATOR]

ROLES_ARRAY_SQL = "ARRAY[" + ", ".join(f"'{role.value}'" for role in Role) + "]::varchar[]"


def _assert_assignable_role_matches() -> None:
    declared = {Role(value) for value in get_args(AssignableRole)}
    if declared != ASSIGNABLE_ROLES:
        raise RuntimeError("AssignableRole must match ASSIGNABLE_ROLES")


_assert_assignable_role_matches()


def has_privilege(roles: list[str], privilege: frozenset[Role]) -> bool:
    for value in roles:
        try:
            role = Role(value)
        except ValueError:
            continue
        if role in privilege:
            return True
    return False
