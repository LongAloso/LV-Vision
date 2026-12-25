"""Users and roles through the Gateway, with the real database. Creates and removes its own data.

Meant for the separate test system: python scripts/test_stack.py verify accounts
"""

import json
import os
import time
import urllib.error
import urllib.request
from uuid import uuid4

BASE = os.getenv("LV_GATEWAY_URL", "http://localhost:8888").rstrip("/") + "/identityservice/api"
ADMIN_PASSWORD = os.getenv("LV_TEST_ADMIN_PASSWORD", "Admin@123")


def call(method: str, path: str, body: dict | None = None, token: str = "", confirm: str = ADMIN_PASSWORD) -> tuple[int, dict]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers |= {"Authorization": f"Bearer {token}", "X-Reauth-Password": confirm}
    request = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                     method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as error:
        raw = error.read()
        return error.code, json.loads(raw) if raw else {}


def login(name: str, password: str) -> tuple[int, str]:
    status, data = call("POST", "/auth/login", {"userNameOrEmail": name, "password": password})
    while status == 429:  # five a minute from one address
        time.sleep(5)
        status, data = call("POST", "/auth/login", {"userNameOrEmail": name, "password": password})
    return status, data.get("accessToken") or data.get("token") or ""


def verify() -> None:
    status, admin = login("admin", ADMIN_PASSWORD)
    assert status == 200, status
    mark, first, second = uuid4().hex[:8], f"Aa1!{uuid4().hex}", f"Bb2!{uuid4().hex}"
    role = user = None
    try:
        wanted = {"Camera.Read", "Alert.Read", "Alert.Manage"}
        body = {"name": f"Test {mark}", "description": None, "permissions": sorted(wanted)}
        assert call("POST", "/roles", body, admin, confirm="wrong") == (401, {
            "code": "reauth_failed", "message": "Re-authentication failed."})
        status, role = call("POST", "/roles", body, admin)
        assert status == 201, (status, role)
        status, saved = call("GET", f"/roles/{role['id']}", token=admin)
        assert status == 200 and set(saved["permissions"]) == wanted, (status, saved)
        assert call("POST", "/roles", body, admin)[0] == 409

        person = {"userName": f"test-{mark}", "fullName": "Người thử", "email": f"{mark}@example.com",
                  "password": "123", "roles": [body["name"]]}
        assert call("POST", "/users", person, admin)[0] == 400, "weak password"
        status, user = call("POST", "/users", person | {"password": first}, admin)
        assert status == 201 and user["roles"] == [body["name"]], (status, user)
        assert call("POST", "/users", person | {"password": first}, admin)[0] == 409, "name already used"
        assert call("POST", "/auth/register", {})[0] == 404, "only an administrator adds people"

        status, token = login(person["userName"], first)
        status, refused = call("GET", "/auth/me", token=token)
        assert (status, refused["code"]) == (403, "PASSWORD_CHANGE_REQUIRED"), "a first password only opens the way to a new one"
        assert call("POST", "/auth/change-password", {"currentPassword": first, "newPassword": second}, token)[0] == 204
        assert login(person["userName"], first)[0] == 401
        status, token = login(person["userName"], second)
        assert status == 200 and set(call("GET", "/auth/me", token=token)[1]["permissions"]) == wanted
        assert call("POST", "/users", person, token, confirm=second)[0] == 403, "no right to add people"
        for path in ("/users?pageSize=5", "/users/lookup", f"/users/{user['id']}"):
            assert call("GET", path, token=token)[0] == 403, f"no right to see other people: {path}"
            assert call("GET", path, token=admin)[0] == 200, path

        # Changing a role replaces its permissions; its holders sign in again.
        status, _ = call("PUT", f"/roles/{role['id']}", {"permissions": ["Camera.Read"]}, admin)
        assert status == 200 and call("GET", f"/roles/{role['id']}", token=admin)[1]["permissions"] == ["Camera.Read"]
        status, token = login(person["userName"], second)
        assert call("GET", "/auth/me", token=token)[1]["permissions"] == ["Camera.Read"]

        # A permission of one person comes on top of the role, and an older screen that leaves it out changes nothing.
        page = f"/users/{user['id']}"
        extra = {**user, "directPermissions": ["Behavior.Read"], "reason": "Trực thay ca đêm"}
        status, saved = call("PUT", page, extra, admin)
        assert status == 200 and saved["directPermissions"] == ["Behavior.Read"], (status, saved)
        assert call("GET", "/auth/me", token=token)[0] == 401, "new permissions need a new sign-in"
        status, token = login(person["userName"], second)
        assert set(call("GET", "/auth/me", token=token)[1]["permissions"]) == {"Camera.Read", "Behavior.Read"}
        status, saved = call("PUT", page, {**user, "directPermissions": None}, admin)
        assert status == 200 and saved["directPermissions"] == ["Behavior.Read"], (status, saved)
        assert call("PUT", page, {**user, "directPermissions": ["No.Such"]}, admin)[0] == 409
        mine = {**user, "directPermissions": ["Users.Manage"], "roles": ["Admin"]}
        assert call("PUT", page, mine, token)[0] == 200, "everyone may change their own name"
        assert set(call("GET", "/auth/me", token=token)[1]["permissions"]) == {"Camera.Read", "Behavior.Read"}, "but not their rights"

        # Signed out by an administrator: the open session ends, the password still works.
        assert call("POST", f"{page}/sign-out", token=admin, confirm="wrong")[0] == 401
        assert call("POST", f"{page}/sign-out", token=token, confirm=second)[0] == 403
        assert call("POST", f"{page}/sign-out", token=admin)[0] == 204
        assert call("GET", "/auth/me", token=token)[0] == 401
        status, token = login(person["userName"], second)
        assert status == 200 and call("GET", page, token=admin)[1]["lastLoginAtUtc"]

        # Locked: signed out at once, and no way back in until unlocked.
        locked = {**user, "isActive": False}
        assert call("PUT", f"/users/{user['id']}", locked, admin)[0] == 200
        assert call("GET", "/auth/me", token=token)[0] == 401 and login(person["userName"], second)[0] == 401
        assert call("PUT", f"/users/{user['id']}", locked | {"isActive": True}, admin)[0] == 200
        assert login(person["userName"], second)[0] == 200

        # The history: newest first, with who, what and why, and never a password.
        assert call("GET", f"{page}/changes", token=token)[0] in (401, 403)
        history = call("GET", f"{page}/changes", token=admin)[1]
        assert [item["action"] for item in history] == ["unlocked", "locked", "signed_out", "updated", "updated", "created"], history
        given = history[3]
        assert (given["actorName"], given["reason"]) == ("admin", "Trực thay ca đêm"), given
        assert given["fields"] == [{"field": "permissions", "removed": [], "added": ["Behavior.Read"]}], given
        assert first not in json.dumps(history) and second not in json.dumps(history)
        changes = call("GET", f"/roles/{role['id']}/changes", token=admin)[1]
        assert [item["action"] for item in changes] == ["updated", "created"], changes
        assert changes[0]["fields"] == [{"field": "permissions", "removed": ["Alert.Manage", "Alert.Read"], "added": []}], changes

        # Nobody shuts themselves out.
        me = call("GET", "/users?pageSize=300&search=admin", token=admin)[1]["items"]
        me = next(item for item in me if item["userName"] == "admin")
        assert call("PUT", f"/users/{me['id']}", {**me, "isActive": False}, admin)[0] == 409
        assert call("DELETE", f"/users/{me['id']}", token=admin)[0] == 409
        top = next(item for item in call("GET", "/roles?pageSize=300", token=admin)[1]["items"] if item["name"] == "Admin")
        assert call("PUT", f"/roles/{top['id']}", {"permissions": []}, admin)[0] == 409
        assert call("DELETE", f"/roles/{top['id']}", token=admin)[0] == 409
        print("Accounts PASS: roles, users, first password, own permissions, signing out, history, locking, nobody shuts themselves out")
    finally:
        if user and user.get("id"):
            call("DELETE", f"/users/{user['id']}", token=admin)
        if role and role.get("id"):
            call("DELETE", f"/roles/{role['id']}", token=admin)


if __name__ == "__main__":
    verify()
