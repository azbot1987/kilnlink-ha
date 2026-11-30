#!/usr/bin/env python3
"""Minimal unofficial KilnLink client (read-only).

Endpoints were taken from the public www.kilnlink.com web app (v2.12.0):
  login:   POST https://api.kilnlink.com/users/login   {email, password}
  kilns:   POST https://kiln.bartinst.com/kilns/view    {ids: [...]}
  status:  POST https://kiln.bartinst.com/kilns/slim    {ids: [...]}
  history: POST https://kiln.bartinst.com/kilns/history {mac_address, serial_number, page, ...}
  firing:  GET  https://kiln.bartinst.com/firings/<id>

Usage:
  python3 kilnlink.py login     # asks for email/password, saves token to ~/.kilnlink_token
  python3 kilnlink.py explore   # fetches what it can and saves JSON to ./data/
"""
import getpass
import json
import os
import sys
import urllib.error
import urllib.request

CLAIM_API = "https://api.kilnlink.com"
KILN_API = "https://kiln.bartinst.com"
APP_INFO = "com.skutt.kilnlinkprem,$2b$10$n8aVufFUov9SlJsZVVrAfuySAj774hXtez8w9DyT2GrGb/92..k7q"
TOKEN_FILE = os.path.expanduser("~/.kilnlink_token")
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def request(method, url, body=None, token=None):
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    if url.startswith(KILN_API):
        headers["x-app-info"] = APP_INFO
        if token:
            headers["x-app-auth"] = "token"
    if token:
        headers["x-access-token"] = token
        headers["x-app-name-token"] = "kiln-link"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        text = e.read().decode(errors="replace")
        try:
            return e.code, json.loads(text)
        except ValueError:
            return e.code, text[:500]


def redact(obj):
    """Hide secrets so the saved files are safe to show."""
    if isinstance(obj, dict):
        return {k: ("<redacted>" if any(s in k.lower() for s in ("token", "password", "secret", "refresh", "access", "jwt", "auth"))
                    else redact(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    return obj


def save(name, obj):
    os.makedirs(DATA_DIR, exist_ok=True)
    path = os.path.join(DATA_DIR, name + ".json")
    with open(path, "w") as f:
        json.dump(redact(obj), f, indent=2)
    print("  saved", path)


def login():
    email = input("KilnLink email: ").strip()
    password = getpass.getpass("KilnLink password (hidden): ")
    status, resp = request("POST", CLAIM_API + "/users/login", {"email": email, "password": password})
    print("login HTTP", status)
    if status != 200 or not isinstance(resp, dict) or not resp.get("token"):
        print("Login failed:", resp if not isinstance(resp, dict) else redact(resp))
        sys.exit(1)
    fd = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(resp, f)
    print("Token saved to", TOKEN_FILE, "(only readable by you)")
    save("login_response", resp)


def find_kiln_ids(obj, out):
    """Look through the login response for anything that looks like kiln IDs."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if "kiln" in k.lower() and isinstance(v, list):
                for item in v:
                    if isinstance(item, (str, int)):
                        out.add(item)
                    elif isinstance(item, dict):
                        for idk in ("id", "_id", "kiln_id"):
                            if idk in item:
                                out.add(item[idk])
            find_kiln_ids(v, out)
    elif isinstance(obj, list):
        for v in obj:
            find_kiln_ids(v, out)


def explore():
    with open(TOKEN_FILE) as f:
        login_data = json.load(f)
    token = login_data["token"]
    ids = set()
    find_kiln_ids(login_data, ids)
    ids = sorted(ids, key=str)
    print("kiln ids found in login response:", ids or "none")
    if not ids:
        print("Look at data/login_response.json to see where kilns are listed.")
        return
    for name, path in (("kilns_view", "/kilns/view"), ("kilns_slim", "/kilns/slim")):
        status, resp = request("POST", KILN_API + path, {"ids": ids}, token)
        print(path, "HTTP", status)
        if status != 200:
            # Keep the last good capture; save the error beside it instead.
            save(name + "_error", resp)
            if status in (400, 401, 403):
                print("  sign-in has probably expired: run `python3 kilnlink.py login`")
            continue
        save(name, resp)
        if name == "kilns_view" and status == 200:
            kilns = resp.get("kilns", resp) if isinstance(resp, dict) else resp
            for k in kilns if isinstance(kilns, list) else []:
                mac, serial = k.get("mac_address"), k.get("serial_number")
                if mac and serial:
                    s2, hist = request("POST", KILN_API + "/kilns/history",
                                       {"mac_address": mac, "serial_number": serial, "page": 0,
                                        "limit": True, "start_date": None, "end_date": None}, token)
                    print("/kilns/history", serial, "HTTP", s2)
                    save("history_" + str(serial) + ("" if s2 == 200 else "_error"), hist)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "login":
        login()
    elif cmd == "explore":
        explore()
    else:
        print(__doc__)
