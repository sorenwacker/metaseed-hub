"""The two people the collaboration tutorial signs in as, created in Keycloak.

The development realm's users are a demo account and an administrator. A
tutorial's screenshots should show two researchers of one collaboration, and
their passwords should exist only for the run. `create_people` makes them
through Keycloak's admin API with fresh passwords and says how to sign in as
each. It needs the Keycloak admin's credentials, which only a throwaway stack
hands out: CI's browser job and ``scripts/tutorial_stack.py``.
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass

import httpx

#: The collaboration both belong to, as SRAM names it: organisation, then collaboration.
COLLABORATION = "urn:mace:surf.nl:sram:group:example:metaseed"


@dataclass(frozen=True)
class Person:
    """Someone the tutorial signs in as."""

    username: str
    first_name: str
    last_name: str
    email: str
    group: str
    password: str = ""

    @property
    def name(self) -> str:
        """The name the hub shows, from the identity provider."""
        return f"{self.first_name} {self.last_name}"


#: You, who owns the dataset, and the colleague you share it with. Each is in
#: one group of the collaboration, as SRAM reports a member.
YOU = Person("alex", "Alex", "Example", "alex@example.org", f"{COLLABORATION}:ena")
COLLEAGUE = Person("robin", "Robin", "Example", "robin@example.org", f"{COLLABORATION}:pride")


def keycloak_admin() -> tuple[str, str, str] | None:
    """Keycloak's URL and admin credentials from the environment, if a stack gave them."""
    url = os.environ.get("KEYCLOAK_URL")
    user = os.environ.get("KEYCLOAK_ADMIN_USER")
    password = os.environ.get("KEYCLOAK_ADMIN_PASSWORD")
    if not (url and user and password):
        return None
    return url, user, password


def create_people(url: str, admin: str, admin_password: str) -> tuple[Person, Person]:
    """Create `YOU` and `COLLEAGUE` in the metaseed realm, each with a new password.

    Run again on the same stack, it gives each the new password instead.

    Args:
        url: Keycloak's base URL.
        admin: The Keycloak admin's username.
        admin_password: The Keycloak admin's password.

    Returns:
        Both people, with their passwords.
    """
    token = httpx.post(
        f"{url}/realms/master/protocol/openid-connect/token",
        data={
            "grant_type": "password",
            "client_id": "admin-cli",
            "username": admin,
            "password": admin_password,
        },
        timeout=30,
    )
    token.raise_for_status()
    headers = {"Authorization": f"Bearer {token.json()['access_token']}"}
    users = f"{url}/admin/realms/metaseed/users"
    created = []
    with httpx.Client(headers=headers, timeout=30) as client:
        for person in (YOU, COLLEAGUE):
            password = secrets.token_urlsafe(18)
            answer = client.post(
                users,
                json={
                    "username": person.username,
                    "email": person.email,
                    "firstName": person.first_name,
                    "lastName": person.last_name,
                    "enabled": True,
                    "emailVerified": True,
                    "groups": [f"/{person.group}"],
                    "credentials": [{"type": "password", "value": password, "temporary": False}],
                },
            )
            if answer.status_code == 409:
                found = client.get(users, params={"username": person.username, "exact": "true"})
                found.raise_for_status()
                client.put(
                    f"{users}/{found.json()[0]['id']}/reset-password",
                    json={"type": "password", "value": password, "temporary": False},
                ).raise_for_status()
            else:
                answer.raise_for_status()
            created.append(Person(**{**person.__dict__, "password": password}))
    return created[0], created[1]
