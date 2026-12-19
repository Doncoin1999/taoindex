#!/usr/bin/env python3
"""One-time sign-in to X for the daily TAOindex post. Run this on your own computer.

    python3 x_auth.py

It asks for the app's Client ID and Client Secret, opens X in your browser so you can
approve the app while logged in as the account that should post, and then prints a
refresh token. Save that as the GitHub Secret X_REFRESH_TOKEN. Uses only Python's
standard library. Nothing is sent anywhere except to X.

In the X Developer Console the app needs:
  Type of app: Web app, automated app or bot
  Callback URI / redirect URL: http://127.0.0.1:8976/callback
"""
import base64
import getpass
import hashlib
import http.server
import json
import secrets
import threading
import urllib.parse
import urllib.request
import webbrowser

PORT = 8976
REDIRECT = f"http://127.0.0.1:{PORT}/callback"
SCOPES = "tweet.read tweet.write users.read media.write offline.access"
AUTHORIZE = "https://x.com/i/oauth2/authorize"
TOKEN = "https://api.x.com/2/oauth2/token"
ME = "https://api.x.com/2/users/me"

result = {}


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        result.update({k: v[0] for k, v in q.items()})
        ok = "code" in result
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        msg = ("Done. You can close this tab and go back to the Terminal."
               if ok else f"X did not approve the app: {result.get('error', 'unknown error')}")
        self.wfile.write(f"<p style='font:20px system-ui;margin:40px'>{msg}</p>".encode())
        threading.Thread(target=self.server.shutdown, daemon=True).start()

    def log_message(self, *args):
        pass


def post(url, data, client_id, client_secret):
    basic = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST",
                                 headers={"Authorization": f"Basic {basic}",
                                          "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main():
    print(__doc__.split("\n\n")[1])
    client_id = input("Client ID: ").strip()
    client_secret = getpass.getpass("Client Secret (hidden while you type or paste): ").strip()

    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = secrets.token_urlsafe(16)
    url = AUTHORIZE + "?" + urllib.parse.urlencode({
        "response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT, "scope": SCOPES,
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256"})

    server = http.server.HTTPServer(("127.0.0.1", PORT), Handler)
    print("\nOpening X in your browser. Check that you are logged in as the account that should post,")
    print("then click Authorize app. If no browser opens, copy this address into one:\n")
    print(url + "\n")
    webbrowser.open(url)
    server.serve_forever()

    if result.get("state") != state or "code" not in result:
        raise SystemExit(f"Sign-in did not finish: {result.get('error_description') or result.get('error') or 'no code'}")

    tokens = post(TOKEN, {"grant_type": "authorization_code", "code": result["code"], "redirect_uri": REDIRECT,
                          "code_verifier": verifier, "client_id": client_id}, client_id, client_secret)
    req = urllib.request.Request(ME, headers={"Authorization": f"Bearer {tokens['access_token']}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        user = json.load(r)["data"]["username"]

    print(f"\nSigned in as @{user}.")
    print("Add this as the GitHub Secret X_REFRESH_TOKEN (Settings > Secrets and variables > Actions):\n")
    print(tokens["refresh_token"])
    print("\nAlso add X_CLIENT_ID and X_CLIENT_SECRET there. Do not share the token with anyone.")


if __name__ == "__main__":
    main()
