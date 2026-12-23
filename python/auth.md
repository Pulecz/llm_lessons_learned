# Python: auth

## With python-jose, decode with `options={"require_aud": True}`: `audience=` alone accepts a token without `aud`

**Applies:** python · **Seen on:** python-jose 3.5.0; PyJWT 2.15.1 refuses the same token by default · **Caught by:** a test that decodes a token issued without an audience and expects a refusal · **Recorded cases:** 1

Give each use of a token its own audience: web session cookies one, API bearer
tokens another. Then a token stolen from one place does not work in the other.
python-jose checks the audience only when the token has an `aud` claim, so a
token issued without one passes `jwt.decode(..., audience="api")`. That covers
every token issued before the change, and any issuer that forgets the claim.
Pass `options={"require_aud": True}`.

```python
# BAD
claims = jwt.decode(token, key, algorithms=["HS256"], audience="api")
```

```python
from jose import JWTError, jwt

KEY = "k" * 32


def subject(token, audience):
    """The token's subject, or None when it is not for this audience."""
    try:
        claims = jwt.decode(token, KEY, algorithms=["HS256"], audience=audience,
                            options={"require_aud": True})
    except JWTError:
        return None
    return claims["sub"]


legacy = jwt.encode({"sub": "u1"}, KEY, algorithm="HS256")              # no aud
web = jwt.encode({"sub": "u1", "aud": "web"}, KEY, algorithm="HS256")
assert jwt.decode(legacy, KEY, algorithms=["HS256"], audience="api")["sub"] == "u1"   # the trap
assert subject(legacy, "api") is None
assert subject(web, "api") is None
assert subject(web, "web") == "u1"
```

## Redact a secret by key at every depth, and print a config's shape before any value

**Applies:** general · **Seen on:** python 3.14.8 · **Caught by:** the session reading its own output, after the value was printed · **Recorded cases:** 1

A script that reads someone else's config to learn its layout prints the
layout, not the content. Print each leaf's path and type first; print a value
only when a question needs that one value, and then through a mask that
walks every dict and list, so a secret nested in a list of objects is masked
as well as one at the top. Try the mask on a synthetic file with a nested
secret before it runs on a real one. A mask by key name over-masks (`hotkey`
matches `key`, `mapping` matches `pin`), which is the safe side. It misses a
secret under a name that is not on its list, and one inside a value
(`obsws://:pw@host` under `url`); the shape-first print covers both: read the
names there, and add yours to the list.

```python
# BAD
for k, v in settings.items():
    print(k, "<redacted>" if "password" in k.lower() else v)   # a list of dicts prints whole
```

```python
# parts of a name: "pass" is also in password, passwd and passphrase. A name with none of them is printed.
SECRET_WORDS = ("pass", "pwd", "pin", "psk", "secret", "token", "key", "auth", "cred", "cookie", "session")


def is_secret(name):
    return any(word in name.lower() for word in SECRET_WORDS)


def redact(value):
    """A copy of value with every secret-named key masked, at any depth."""
    if isinstance(value, dict):
        return {k: "<redacted>" if is_secret(k) else redact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


def shape(value, path="$"):
    """One line per leaf: its path and its type, never its value."""
    if isinstance(value, dict):
        return [line for k, v in value.items() for line in shape(v, f"{path}.{k}")]
    if isinstance(value, list):
        return [line for i, v in enumerate(value) for line in shape(v, f"{path}[{i}]")]
    return [f"{path}: {type(value).__name__}"]


settings = {"server_password": "s1", "connections": [{"host": "x", "password": "s2"}]}
shallow = {k: "<redacted>" if is_secret(k) else v for k, v in settings.items()}
assert "s2" in repr(shallow)                                   # the trap
assert "s1" not in repr(redact(settings)) and "s2" not in repr(redact(settings))
assert shape(settings) == ["$.server_password: str", "$.connections[0].host: str",
                           "$.connections[0].password: str"]
for name in ("passphrase", "pwd", "pass", "credentials", "Cookie", "wifi_psk", "pin", "session_id"):
    assert redact({"a": [{name: "s3"}]}) == {"a": [{name: "<redacted>"}]}, name
assert redact({"seed": "s4"}) == {"seed": "s4"}                 # not on the list: printed
```

## A client's account reads only: refuse writes in the dependency that resolves the user, not route by route

**Applies:** python · **Seen on:** fastapi 0.135.1 · **Recorded cases:** 1

An account made for another program (a bot, a sibling service, a sandbox) gets reads
only. A write is a grant someone decides, never a default of the role a new account
starts with. Enforce it in the one dependency every route already uses to find its user:
there a non-safe method from a role without the grant is refused, so a route written next
year is closed without anyone remembering a line for it. The few POSTs that only read (a
lookup whose id list is too long for a URL) carry a mark; the many write routes carry
nothing. A test walks the app's route table and sends a reader's credentials to every
POST, PUT, PATCH and DELETE, expecting the refusal, and a fake app with one unguarded
route proves the walk can fail.

```python
# BAD: the role is checked in two handlers; every other write is open to any account
@router.delete("/works/{work_id}")
async def delete_work(work_id: str, user: User = Depends(get_current_user)) -> None:
    if user.role != "admin":
        raise HTTPException(403)
    ...

@router.post("/works/ingest")  # a bot's key may call this, and every other write route
async def ingest(data: Ingest, user: User = Depends(get_current_user)) -> Work:
    ...
```

```python
from collections.abc import Callable
from typing import TypeVar

from fastapi import HTTPException, Request

WRITE_ROLES = frozenset({"curator", "admin"})
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
F = TypeVar("F", bound=Callable[..., object])


def reads_only(endpoint: F) -> F:
    """Mark a POST that changes nothing, so a reader may call it."""
    setattr(endpoint, "reads_only", True)
    return endpoint


def may_call(request: Request, role: str) -> bool:
    if request.method in SAFE_METHODS or role in WRITE_ROLES:
        return True
    endpoint = getattr(request.scope.get("route"), "endpoint", None)
    return bool(getattr(endpoint, "reads_only", False))


def refuse_a_readers_write(request: Request, role: str) -> None:
    """Called at the end of get_current_user, after the key or token is resolved."""
    if not may_call(request, role):
        raise HTTPException(status_code=403, detail="This account reads only")
```

FastAPI resolves dependencies before it validates the path, query and body, so a reader
with an empty body still gets the 403, not a 422 that says nothing about the account. A
dependency for HTML pages raises too, rather than returning a page: a returned page lets
the form's validation run after it.
