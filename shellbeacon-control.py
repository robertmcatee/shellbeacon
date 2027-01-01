#!/usr/bin/env python3
"""shellbeacon-control - the KJ5GBY station control panel service.

A deliberately small, standard-library-only HTTP service bound to
127.0.0.1:8891. nginx terminates HTTPS and Basic Auth on the public
side and proxies /kj5gby/control/ to it; nothing here is reachable
except through that authenticated location.

Actions (POST only):
  hold           minutes=30|60|120   hold voice announcements
  hold_until     until=HH:MM         hold until a clock time
  release                            release the hold now
  say_now                            speak one announcement now
  voice_on / voice_off               the voice.enabled flag
  rf_on / rf_off                     the rf.enabled flag

State lives in the beacon's own files (voice.enabled, rf.enabled,
voice.hold), so the panel and the beacon can never disagree. Every
action is logged to /var/aprs-beacon/control.log with its source.

Copyright (C) 2026 Robert McAtee, KJ5GBY. GPL v3 or later.
"""

import subprocess
import time
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

BEACON = Path("/var/aprs-beacon")
SAYNOW = BEACON / "shellbeacon-saynow.sh"
LOG = BEACON / "control.log"
PORT = 8891


def log(action, source, detail=""):
    try:
        with LOG.open("a") as f:
            f.write("%s %s %s %s\n" % (datetime.now().isoformat(timespec="seconds"),
                                       source, action, detail))
    except OSError:
        pass


def hold_state():
    """(active, until_epoch) from the hold file; stale files ignored."""
    try:
        until = int((BEACON / "voice.hold").read_text().strip())
    except (OSError, ValueError):
        return False, 0
    return (time.time() < until), until


def fmt_time(epoch):
    return datetime.fromtimestamp(epoch).strftime("%H:%M")


PAGE = """<!DOCTYPE html>
<html lang="en" data-theme="dark"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>KJ5GBY Station Control</title>
<style>
/* Design layer — estate Workshop kit. The tokens and base elements
   in this block are stamped from
   https://robertmcatee.net/assets/estate/solarized.css (2027-01-01):
   edit the kit and re-stamp; do not edit them here. The core stays
   byte-identical (after template brace escaping) in
   shellbeacon-page.py and shellbeacon-control.py; the rules after the
   surface-extras marker belong to this page alone. */
:root, html[data-theme="dark"] {
  --base03:#002b36; --base02:#073642; --base01:#586e75; --base00:#657b83;
  --base0:#839496; --base1:#93a1a1; --base2:#eee8d5; --base3:#fdf6e3;
  --accent:#268bd2; --accent2:#2aa198; --yellow:#b58900;
  --hot:#cb4b16; --good:#859900; --bad:#dc322f;
  --bg:var(--base03); --panel:var(--base02); --ink:var(--base0);
  --head:var(--base1); --line:var(--base01); --muted:var(--base01);
}
html[data-theme="light"] {
  --bg:var(--base3); --panel:var(--base2); --ink:var(--base00);
  --head:var(--base01); --line:var(--base1); --muted:var(--base0);
}
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--ink);
  font-family:ui-monospace,"SF Mono","Cascadia Mono",Menlo,Consolas,monospace;
  font-size:15px; line-height:1.5; }
main { max-width:760px; margin:0 auto; padding:28px 18px 40px; }
header.top { display:flex; justify-content:space-between; align-items:flex-start;
  gap:12px; border-bottom:2px solid var(--line); padding-bottom:12px; }
h1 { margin:0; font-size:34px; letter-spacing:.12em; color:var(--head); font-weight:700; }
.sub { color:var(--accent2); letter-spacing:.08em; margin-top:2px; }
button { background:var(--bg); color:var(--head); border:1px solid var(--accent2);
  border-radius:0; font:inherit; cursor:pointer; }
button:hover { border-color:var(--accent); }
button#theme { background:var(--panel); border:1px solid var(--line); color:var(--head);
  border-radius:999px; font-size:17px; line-height:1.2; padding:4px 12px; flex:none; }
button#theme:hover { border-color:var(--accent); }
section, .card { border:1px solid var(--line); background:var(--panel);
  border-radius:0; padding:14px 16px; margin-top:18px; }
h2 { margin:0 0 10px; font-size:12px; letter-spacing:.22em; color:var(--head);
  border-bottom:1px solid var(--line); padding-bottom:6px; font-weight:700; }
.dim { color:var(--muted); font-size:13px; }
a { color:var(--accent); }
/* -- Surface extras: control page -- */
.state{color:var(--head)}
form{margin:0}
.row{display:flex;flex-wrap:wrap;gap:8px}
.card button{padding:11px 15px;font-size:15px}
button.warn{border-color:var(--bad)}
button:active{background:var(--accent2);color:var(--bg)}
input[type=time]{background:var(--bg);color:var(--head);border:1px solid var(--line);
border-radius:0;padding:10px;font:inherit}
.msg{border-color:var(--accent2);color:var(--head)}
.foot{margin-top:22px;border-top:1px solid var(--line);padding-top:10px}
</style></head><body><main>
<header class="top"><div>
<h1>KJ5GBY</h1>
<div class="sub">STATION CONTROL &middot; SAN ANTONIO, TEXAS</div>
<div class="dim">146.430 voice &middot; APRS 144.390</div>
</div>
<button id="theme" type="button" aria-label="Toggle light and dark theme" title="Toggle light / dark">☀️</button>
</header>
{msg}
<div class="card"><h2>STATE</h2><div class="state">{state}</div></div>
<div class="card"><h2>VOICE HOLD &mdash; FOR A NET</h2>
<div class="row">
<form method="post" action="action"><input type="hidden" name="action" value="hold"><input type="hidden" name="minutes" value="30"><button>Hold 30 min</button></form>
<form method="post" action="action"><input type="hidden" name="action" value="hold"><input type="hidden" name="minutes" value="60"><button>Hold 1 hour</button></form>
<form method="post" action="action"><input type="hidden" name="action" value="hold"><input type="hidden" name="minutes" value="120"><button>Hold 2 hours</button></form>
<form method="post" action="action"><input type="hidden" name="action" value="release"><button class="warn">Release hold</button></form>
</div>
<form method="post" action="action" style="margin-top:10px">
<input type="hidden" name="action" value="hold_until">
<label>Hold until <input type="time" name="until" required></label>
<button>Set</button></form>
</div>
<div class="card"><h2>SPEAK</h2>
<form method="post" action="action"><input type="hidden" name="action" value="say_now"><button>Say announcement now</button></form>
</div>
<div class="card"><h2>SWITCHES</h2><div class="row">
<form method="post" action="action"><input type="hidden" name="action" value="voice_on"><button>Voice ON</button></form>
<form method="post" action="action"><input type="hidden" name="action" value="voice_off"><button class="warn">Voice OFF</button></form>
<form method="post" action="action"><input type="hidden" name="action" value="rf_on"><button>RF ON</button></form>
<form method="post" action="action"><input type="hidden" name="action" value="rf_off"><button class="warn">RF OFF</button></form>
</div></div>
<div class="dim foot">Every action is logged. Holds expire on their own.
<a href="/kj5gby/">Station page</a></div>
<script>
(function () {
  var root = document.documentElement, btn = document.getElementById('theme');
  try {
    var saved = localStorage.getItem('shellbeacon-theme');
    if (saved === 'light' || saved === 'dark') root.setAttribute('data-theme', saved);
  } catch (e) {}
  function label() { btn.textContent = root.getAttribute('data-theme') === 'dark' ? '☀️' : '🌙'; }
  label();
  btn.addEventListener('click', function () {
    var next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
    root.setAttribute('data-theme', next);
    try { localStorage.setItem('shellbeacon-theme', next); } catch (e) {}
    label();
  });
})();
</script>
</main></body></html>"""


def state_html():
    voice = (BEACON / "voice.enabled").exists()
    rf = (BEACON / "rf.enabled").exists()
    active, until = hold_state()
    parts = ["Voice announcements: <b>%s</b>" % ("ON" if voice else "OFF"),
             "RF (APRS + voice TX): <b>%s</b>" % ("ON" if rf else "OFF")]
    if active:
        parts.append("Voice hold: <b>HELD until %s</b>" % fmt_time(until))
    elif voice:
        parts.append("Voice hold: none")
    return " &middot; ".join(parts)


def render(msg=""):
    m = '<div class="card msg">%s</div>' % msg if msg else ""
    # str.replace, not str.format: the page's CSS is full of braces.
    return PAGE.replace("{msg}", m).replace("{state}", state_html())


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, body, code=200):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send(render())

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            length = 0
        fields = parse_qs(self.rfile.read(length).decode("utf-8", "replace"))
        action = fields.get("action", [""])[0]
        source = self.headers.get("X-Forwarded-For", self.client_address[0])
        msg = self.act(action, fields, source)
        log(action, source, msg)
        self._send(render(msg))

    def act(self, action, fields, source):
        if action == "hold":
            try:
                minutes = int(fields.get("minutes", ["0"])[0])
            except ValueError:
                return "Bad hold duration."
            if minutes not in (30, 60, 120):
                return "Bad hold duration."
            until = int(time.time()) + minutes * 60
            (BEACON / "voice.hold").write_text("%d\n" % until)
            return "Voice held for %d minutes, until %s." % (minutes, fmt_time(until))
        if action == "hold_until":
            raw = fields.get("until", [""])[0]
            try:
                hh, mm = (int(x) for x in raw.split(":"))
                now = datetime.now()
                target = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
                if target <= now:
                    target += timedelta(days=1)
            except (ValueError, IndexError):
                return "Bad time."
            (BEACON / "voice.hold").write_text("%d\n" % int(target.timestamp()))
            return "Voice held until %s." % target.strftime("%H:%M")
        if action == "release":
            try:
                (BEACON / "voice.hold").unlink()
            except FileNotFoundError:
                pass
            return "Hold released. Voice announcements resume next cycle."
        if action == "say_now":
            try:
                r = subprocess.run([str(SAYNOW)], capture_output=True, text=True,
                                   timeout=200)
                out = (r.stdout or r.stderr).strip().splitlines()
                return out[-1] if out else "Say-now finished."
            except subprocess.TimeoutExpired:
                return "Say-now timed out - check the station."
            except OSError as e:
                return "Say-now could not run: %s" % e
        if action in ("voice_on", "voice_off", "rf_on", "rf_off"):
            flag = BEACON / ("voice.enabled" if action.startswith("voice")
                             else "rf.enabled")
            if action.endswith("_on"):
                flag.touch()
                return "%s is ON." % flag.name.split(".")[0].upper()
            try:
                flag.unlink()
            except FileNotFoundError:
                pass
            return "%s is OFF." % flag.name.split(".")[0].upper()
        return "Unknown action."

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
