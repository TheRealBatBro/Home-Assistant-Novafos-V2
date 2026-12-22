#!/usr/bin/env python3
"""Get a Watts On refresh token (and probe the API) without the phone app.

Usage:
    python login.py login            # interactive: prints a URL, you paste the redirect back
    python login.py probe [refresh]  # dump raw JSON for water; reuses the saved token
    python login.py dump YYYY-MM-DD  # one day's raw water records, safe to share

The B2C app registration only allows the app's own msauth:// redirect, so the
browser may not show the final address. In a private window, open Developer
Tools > Network and enable Preserve log before signing in. Copy the full
msauth:// redirect (it contains code=...) and paste it here.
"""
import base64
import datetime
import hashlib
import json
import os
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request

TENANT = "wattsenergyassistant"
POLICY = "B2C_1A_JITMigraion_signup_signin"
CLIENT_ID = "a19dc71d-697e-451a-86c4-cc112b202c90"
REDIRECT_URI = "msauth://com.seasnve.watts/fsJnZjQxAH1FUDb0pBECue0g650%3D"
SCOPE = (
    f"https://{TENANT}.onmicrosoft.com/{CLIENT_ID}/Watts.API offline_access openid"
)
BASE = f"https://{TENANT}.b2clogin.com/tfp/{TENANT}.onmicrosoft.com/{POLICY}/oauth2/v2.0"
API = "https://p.watts-energy.dk/"
TOKEN_FILE = "probe_refresh_token.txt"


def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def jwt_claims(token: str) -> dict:
    payload = token.split(".")[1]
    payload += "=" * (-len(payload) % 4)
    return json.loads(base64.urlsafe_b64decode(payload))


def post_form(url: str, data: dict) -> dict:
    req = urllib.request.Request(url, urllib.parse.urlencode(data).encode())
    with urllib.request.urlopen(req) as resp:
        return json.load(resp)


def ci(data: dict, *keys: str):
    """First non-null value among keys, ignoring case (the API uses PascalCase)."""
    lowered = {k.lower(): v for k, v in data.items()}
    return next((lowered[k.lower()] for k in keys if lowered.get(k.lower()) is not None), None)


def get_json(path: str, token: str, params: dict | None = None, quiet: bool = False):
    url = API + path.lstrip("/")
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as err:
        if not quiet:
            print(f"!! Watts API returned HTTP {err.code}")
        return None


def login() -> None:
    verifier = b64url(secrets.token_bytes(48))
    challenge = b64url(hashlib.sha256(verifier.encode()).digest())
    query = urllib.parse.urlencode(
        {
            "client_id": CLIENT_ID,
            "response_type": "code",
            "redirect_uri": REDIRECT_URI,
            "response_mode": "query",
            "scope": SCOPE,
            "state": secrets.token_urlsafe(8),
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )
    print("1. Open this URL in an Incognito or private browser window:\n")
    print(f"{BASE}/authorize?{query}\n")
    print("2. Open Developer Tools > Network, enable Preserve log, then sign in.")
    print("   Copy the full final msauth:// URL with code= and state= from Network.")
    print("   If missing, check the last redirect's Response Headers > Location.\n")
    redirected = input("3. Paste it here: ").strip()
    code = urllib.parse.parse_qs(urllib.parse.urlparse(redirected).query).get("code")
    if not code:
        sys.exit("No code= found in what you pasted.")
    tokens = post_form(
        f"{BASE}/token",
        {
            "grant_type": "authorization_code",
            "client_id": CLIENT_ID,
            "code": code[0],
            "redirect_uri": REDIRECT_URI,
            "code_verifier": verifier,
            "scope": SCOPE,
        },
    )
    claims = jwt_claims(tokens.get("id_token") or tokens["access_token"])
    open(TOKEN_FILE, "w").write(tokens["refresh_token"])
    print(f"\nRefresh token saved to {TOKEN_FILE} (only used by the probe command).")
    print("\nUser id claims:", {k: claims.get(k) for k in ("sub", "oid", "userId")})
    print("refresh_token_expires_in:", tokens.get("refresh_token_expires_in"))


def probe(refresh_token: str) -> None:
    tokens = post_form(
        f"{BASE}/token",
        {
            "grant_type": "refresh_token",
            "client_id": CLIENT_ID,
            "refresh_token": refresh_token,
            "scope": SCOPE,
        },
    )
    access = tokens["access_token"]
    claims = jwt_claims(tokens.get("id_token") or access)
    access_claims = jwt_claims(access)
    shown = ("iss", "aud", "scp", "sub", "oid", "tfp", "exp")
    print("access token claims:", {k: access_claims.get(k) for k in shown})
    print("id token claim names:", sorted(claims))
    print("new refresh token: (saved in", "probe_refresh_token.txt)\n")
    open(TOKEN_FILE, "w").write(tokens["refresh_token"])

    # "Current user" call needs no user id, so it also tests the token itself.
    me = get_json("users/api/v3/User", access)
    print("== users/api/v3/User\n", json.dumps(me, indent=2)[:2000])
    user_id = claims.get("oid") or claims.get("sub")
    if isinstance(me, dict):
        user_id = ci(me, "id", "userId") or user_id
    print("using user id:", user_id)

    locations = get_json(f"installations/api/v3/users/{user_id}/locations", access)
    if isinstance(locations, dict):
        locations = ci(locations, "locations", "items", "data") or []
    loc_ids = [ci(x, "id", "locationId") for x in (locations or []) if isinstance(x, dict)]

    # Print only water devices; the full payload carries addresses we don't need.
    water: dict[str, str] = {}
    for loc in loc_ids:
        detail = get_json(f"provisioning/api/v1/locations/{loc}", access) or {}
        for dev in ci(detail, "devices") or []:
            if "water" in str(ci(dev, "utilityType") or "").lower():
                water[str(ci(dev, "deviceId", "id"))] = str(ci(dev, "unit"))
    print("== water devices (id: unit):", water)


    # Parameter names come from the app's Retrofit interface (WaterConsumptionService):
    #   /recent endpoints take ?newerThan=<Instant>, the others ?startDate=<Instant>.
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    since = (now - datetime.timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    for device in water:
        for path, params in (
            (f"water/api/consumptions/{device}/recent", {"newerThan": since}),
            (f"water/api/forecasts/{device}/recent", {"newerThan": since}),
            (f"water/api/consumptions/{device}", {"startDate": since}),
        ):
            print("==", path, params)
            data = get_json(path, access, params)
            text = json.dumps(data, indent=2)
            print(text[:3000] + ("\n... (truncated)" if len(text) > 3000 else ""))


# Field names that could identify the account, meter or home.
PRIVATE = ("id", "number", "serial", "address", "customer", "name", "email", "phone")


def redact(value):
    """Blank identifying fields, keep the structure and the measurements."""
    if isinstance(value, list):
        return [redact(v) for v in value]
    if not isinstance(value, dict):
        return value
    return {
        k: "<removed>" if k.lower().endswith(PRIVATE) else redact(v) for k, v in value.items()
    }


def only_day(data, day: datetime.date):
    """Drop timed records of other (local) days; keep everything else as it is."""
    if isinstance(data, dict):
        return {k: only_day(v, day) for k, v in data.items()}
    if not isinstance(data, list):
        return data
    kept = []
    for item in data:
        stamp = ci(item, "sd", "startDate", "start") if isinstance(item, dict) else None
        if stamp:
            start = datetime.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
            if start.astimezone().date() != day:
                continue
        kept.append(only_day(item, day))
    return kept


def dump(day_text: str) -> None:
    day = datetime.date.fromisoformat(day_text)
    with open(TOKEN_FILE) as file:
        refresh_token = file.read().strip()
    tokens = post_form(
        f"{BASE}/token",
        {
            "grant_type": "refresh_token",
            "client_id": CLIENT_ID,
            "refresh_token": refresh_token,
            "scope": SCOPE,
        },
    )
    with open(TOKEN_FILE, "w") as file:
        file.write(tokens["refresh_token"])
    access = tokens["access_token"]

    me = get_json("users/api/v3/User", access)
    user_id = ci(me, "id", "userId") if isinstance(me, dict) else None
    if not user_id:
        sys.exit("Could not read the Watts user.")
    locations = get_json(f"installations/api/v3/users/{user_id}/locations", access, quiet=True)
    if isinstance(locations, dict):
        locations = ci(locations, "locations", "items", "data")
    water = []
    for loc in locations or []:
        loc_id = ci(loc, "id", "locationId")
        detail = get_json(f"provisioning/api/v1/locations/{loc_id}", access, quiet=True) or {}
        for dev in ci(detail, "devices") or []:
            if "water" in str(ci(dev, "utilityType") or "").lower():
                water.append(str(ci(dev, "deviceId", "id")))
    if not water:
        sys.exit("No water meter found.")

    # Start a day early: the API takes UTC and the day is local.
    since = f"{day - datetime.timedelta(days=1)}T00:00:00Z"
    for number, device in enumerate(water, 1):
        data = get_json(f"water/api/consumptions/{device}", access, {"startDate": since})
        print(f"== water meter {number}, {day}")
        print(json.dumps(redact(only_day(data, day)), indent=2))


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "login":
        login()
    elif sys.argv[1:2] == ["probe"] and len(sys.argv) <= 3:
        # No argument: reuse the token saved by the last login/probe run.
        if len(sys.argv) == 3:
            probe(sys.argv[2].strip("<>"))
        elif os.path.exists(TOKEN_FILE):
            probe(open(TOKEN_FILE).read().strip())
        else:
            sys.exit(f"No {TOKEN_FILE} here. Run 'login' first, or pass a token.")
    elif sys.argv[1:2] == ["dump"] and len(sys.argv) == 3:
        if not os.path.exists(TOKEN_FILE):
            sys.exit(f"No {TOKEN_FILE} here. Run 'login' first.")
        dump(sys.argv[2])
    else:
        print(f"Unrecognised arguments: {sys.argv[1:]}\n")
        sys.exit(__doc__)
