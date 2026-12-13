#!/usr/bin/env python3
"""Embedded login browser for PixivUtil2 GUI.

Opens the Pixiv (and optionally FANBOX) login page in a webview. You sign in
yourself; once the site sets a signed-in session cookie, the cookies PixivUtil2
needs are printed to stdout as one JSON line and the window closes.

Usage: python PixivLoginBrowser.py pixiv [fanbox]

Runs as its own process because pywebview must own the main thread, which the
Tk GUI already uses.
"""
import json
import re
import sys
import time

import webview
from webview.menu import Menu, MenuAction

# site: (login page, domain to read cookies on, session cookie, {cookie name: config.ini key})
SITES = {
    "pixiv": ("https://accounts.pixiv.net/login?return_to=https%3A%2F%2Fwww.pixiv.net%2F", "www.pixiv.net",
              "PHPSESSID", {"PHPSESSID": "cookie"}),
    "fanbox": ("https://www.fanbox.cc/login", "www.fanbox.cc",
               "FANBOXSESSID", {"FANBOXSESSID": "cookieFanbox", "cf_clearance": "cf_clearance", "__cf_bm": "cf_bm"}),
}
SIGNED_IN = re.compile(r"^\d+_\w+$")  # signed-in session ids start with the numeric user id

found = {}
force = {"now": False}


def watch(window, targets):
    try:
        found["useragent"] = window.evaluate_js("navigator.userAgent")
        for i, site in enumerate(targets):
            url, host, session, wanted = SITES[site]
            if i:
                window.load_url(url)
            while True:
                time.sleep(1)
                if host not in (window.get_current_url() or ""):
                    continue
                cookies = {name: morsel.value for c in window.get_cookies() or [] for name, morsel in c.items()}
                if SIGNED_IN.match(cookies.get(session, "")) or (force["now"] and cookies.get(session)):
                    force["now"] = False
                    found.update({key: cookies[name] for name, key in wanted.items() if name in cookies})
                    break
        window.destroy()
    except Exception as ex:  # window closed by the user mid-way
        print(f"login browser stopped: {ex}", file=sys.stderr)


def main(targets):
    if not targets or any(t not in SITES for t in targets):
        sys.exit(f"usage: {sys.argv[0]} {' | '.join(SITES)} ...")
    window = webview.create_window("PixivUtil2 – sign in (the window closes by itself when done)",
                                   SITES[targets[0]][0], width=1000, height=800)
    menu = [Menu("Login", [MenuAction("I'm signed in – use the current cookies", lambda: force.update(now=True))])]
    webview.start(watch, (window, targets), menu=menu)  # private_mode (default): nothing is kept on disk
    print(json.dumps(found))


if __name__ == "__main__":
    main(sys.argv[1:])
