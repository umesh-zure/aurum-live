#!/usr/bin/env python
# AURUM live-site pusher (Master Dec 24: host the model monitor on GitHub like
# the pattern maker, live). Silent machinery: no Telegram, no cron pings.
import base64, hashlib, json, sys, time, urllib.request, urllib.error
from pathlib import Path

REPO = "umesh-zure/aurum-live"
DESK_LOG = Path(r"C:\Users\umesh\Desktop\AURUM\data\desk\desk_log.jsonl")
BOOT_LOG = Path(r"C:\Users\umesh\Desktop\AURUM\data\desk\boot_supervisor.log")
TOK = Path(r"C:\Users\umesh\AURUM_site_token.txt")
HASHMARK = Path(r"C:\Users\umesh\Desktop\AURUM\site_live\.last_state_hash")
sys.path.insert(0, r"C:\Users\umesh\Desktop\trading tools")
from mt5_ws_client import mt5_call

def read_state():
    st = {}
    try:
        tail = [json.loads(l) for l in
                DESK_LOG.read_text(encoding="utf-8", errors="replace").splitlines()[-500:]
                if l.strip()]
        ss = [p for p in tail if p.get("ev") == "state_save"]
        if ss:
            s = ss[-1]
            st["gen"], st["alive"], st["decided"] = s.get("gen"), s.get("alive"), s.get("decided")
        opens = [p for p in tail if p.get("ev") == "order_open"][-12:]
        st["tickets"] = [{"vid": o.get("vid"), "tick": o.get("ticket"),
                          "side": o.get("side"), "lots": o.get("lots"),
                          "when": time.strftime("%m-%d %H:%M", time.gmtime(o["t"]))} for o in opens]
        evs = []
        for p in tail[-12:]:
            e = {"ev": p.get("ev"), "t": time.strftime("%H:%M:%S", time.gmtime(p["t"]))}
            for k in ("vid","side","lots","ticket","result","reason","action","mandate",
                      "stance","p","gen","alive","decided","bars","note","phase","error"):
                if k in p:
                    e[k] = round(p[k], 4) if isinstance(p[k], float) else p[k]
            evs.append(e)
        st["events"] = evs
        if tail:
            st["pulse_s"] = max(0, int(time.time() - tail[-1].get("t", 0)))
        try:
            st["supervisor"] = BOOT_LOG.read_text(errors="replace").splitlines()[-1][:160]
        except Exception:
            st["supervisor"] = "unavailable"
    except Exception as e:
        st["log_error"] = str(e)[:120]
    try:
        h = mt5_call("health")
        acc = h.get("account", h)
        st["connected"] = bool(h.get("connected"))
        st["balance"] = acc.get("balance")
        st["equity"] = acc.get("equity")
    except Exception as e:
        st["bridge_error"] = str(e)[:120]
    try:
        pos = (mt5_call("positions") or {}).get("positions") or []
        if pos:
            p0 = pos[0]
            st["position"] = {"ticket": p0.get("ticket"),
                              "side": str(p0.get("side") or p0.get("type") or "?"),
                              "lots": p0.get("volume"), "open_px": p0.get("price_open"),
                              "cur": p0.get("price_current"),
                              "pnl": round(float(p0.get("profit") or 0), 2),
                              "sl": p0.get("sl"), "tp": p0.get("tp"),
                              "comment": (p0.get("comment") or "")[:34]}
        else:
            st["position"] = None
    except Exception as e:
        st["pos_error"] = str(e)[:120]
    st["pushed_at"] = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())
    return st

def gh(method, path, token, data=None):
    req = urllib.request.Request("https://api.github.com" + path, method=method,
        data=json.dumps(data).encode() if data is not None else None,
        headers={"Authorization": "Bearer " + token,
                 "Accept": "application/vnd.github+json",
                 "User-Agent": "aurum-live"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, {}
    except Exception:
        return 0, {}

def main():
    token = TOK.read_text().strip()
    st = read_state()
    payload = json.dumps(st, ensure_ascii=False, separators=(",", ":")).encode()
    digest = hashlib.sha1(payload).hexdigest()
    try:
        last = HASHMARK.read_text().strip()
    except OSError:
        last = ""
    c, j = gh("GET", f"/repos/{REPO}/contents/state.json", token)
    if c == 200 and j.get("sha"):
        cur = base64.b64decode(j["content"])
        if hashlib.sha1(cur).hexdigest() == digest:
            print("unchanged, skip")
            return
    d = {"message": "aurum-live refresh", "content": base64.b64encode(payload).decode(), "branch": "main"}
    if c == 200 and j.get("sha"):
        d["sha"] = j["sha"]
    c2, _ = gh("PUT", f"/repos/{REPO}/contents/state.json", token, d)
    HASHMARK.parent.mkdir(exist_ok=True)
    HASHMARK.write_text(digest)
    print(time.strftime("%H:%M:%S"), "PUT state.json", c2)

if __name__ == "__main__":
    main()
