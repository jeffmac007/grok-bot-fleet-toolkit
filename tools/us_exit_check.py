#!/usr/bin/env python3
"""US-only gate for the shell's exit IP. Run it before any sign-in.

Asks several geolocation services and prints one JSON line.
Exit 0 = every answering source says US. 3 = sources disagree (treat as NOT US).
2 = clearly not US. 4 = no source answered.
This checks the shell's connection only. The box browser can exit differently
(it can exit through a different network than the shell), so browser tasks must still open
https://www.cloudflare.com/cdn-cgi/trace in the browser and require loc=US.
"""
import json, re, sys, urllib.request

SOURCES = {
    "ipinfo": ("https://ipinfo.io/country", lambda t: t.strip()),
    "ipapi": ("https://ipapi.co/country/", lambda t: t.strip()),
    "ip-api": ("http://ip-api.com/line/?fields=countryCode", lambda t: t.strip()),
    "cloudflare": ("https://www.cloudflare.com/cdn-cgi/trace",
                   lambda t: (re.search(r"^loc=(\w\w)", t, re.M) or [None, ""])[1]),
    "country.is": ("https://api.country.is/", lambda t: json.loads(t).get("country", "")),
}


def fetch(url, timeout=8):
    req = urllib.request.Request(url, headers={"User-Agent": "curl/8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore")


def check(fetcher=fetch):
    seen = {}
    for name, (url, parse) in SOURCES.items():
        try:
            c = parse(fetcher(url)).upper()
            if re.fullmatch(r"[A-Z]{2}", c):
                seen[name] = c
        except Exception:
            pass
    vals = set(seen.values())
    if not vals:
        verdict, code = "NO_DATA", 4
    elif vals == {"US"}:
        verdict, code = "US", 0
    elif "US" in vals:
        verdict, code = "MIXED", 3
    else:
        verdict, code = "NOT_US", 2
    return {"verdict": verdict, "sources": seen}, code


if __name__ == "__main__":
    res, code = check()
    print(json.dumps(res))
    sys.exit(code)
