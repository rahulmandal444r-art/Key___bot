# pip install python-telegram-bot==21.6 flask requests
import os, time, secrets, threading, hmac, requests
from urllib.parse import quote
from datetime import datetime, timedelta
from functools import wraps
from flask import Flask, request, session, redirect, render_template_string, abort
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

BOT_TOKEN  = os.environ["9109398718:AAHEItl6ydvkExM6qEGvRgQ-FszN-v4jbbw"]
DB_URL     = os.environ["https://mycompoanyio-default-rtdb.firebaseio.com/"].rstrip("/")
API_KEY    = os.environ["fxa_j9722bPIpVMUOabwgez9gZeyi3rMPNT4UDJcm8pl7WNRLfCE"]
BASE_URL   = os.environ["BASE_URL"].rstrip("/")
ADMIN_PASS = os.environ["CHEAT_MODZ"]
SECRET     = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
FMT = "%d-%m-%Y %H:%M:%S"

DEFAULTS = {"enabled": True, "key_hours": 24, "max_devices": 1, "cooldown_hours": 24,
            "min_seconds": 20, "shortener_url": os.environ.get("SHORTENER_URL", ""),
            "welcome": "👋 Welcome!\nUse /getkey to get a free key."}

# ---------------- database helpers ----------------
def db(method, path, **kw):
    return requests.request(method, f"{DB_URL}/{path}.json",
                            params={"auth": API_KEY}, timeout=10, **kw)

_cache = {"t": 0, "v": DEFAULTS}
def settings():
    if time.time() - _cache["t"] > 5:
        try:
            _cache["v"] = {**DEFAULTS, **(db("GET", "FIXAMODS_SETTINGS").json() or {})}
            _cache["t"] = time.time()
        except Exception:
            pass
    return _cache["v"]

def save_settings(new):
    db("PUT", "FIXAMODS_SETTINGS", json=new)
    _cache["t"] = 0

def make_key(username, duration, unit="hours", max_devices=1):
    chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    raw = "".join(secrets.choice(chars) for _ in range(12))
    key = f"FIXA-{raw[:4]}-{raw[4:8]}-{raw[8:]}"
    validity = (datetime.now() + timedelta(**{unit: duration})).strftime(FMT)
    payload = {"username": username, "status": "ACTIVE", "keyStatus": "ACTIVE",
               "maxDevices": max_devices, "validity": validity, "validityMode": "absolute"}
    r = db("PUT", f"FIXAMODS_USERS/{key}", json=payload)
    return key if r.status_code == 200 else None

tokens = {}  # token -> {uid, created, verified, used}  (short-lived)

# ---------------- web ----------------
web = Flask(__name__)
web.secret_key = SECRET
web.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")

LAYOUT = """<!doctype html><html><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>Key Admin</title>
<style>
:root{color-scheme:dark}*{box-sizing:border-box}
body{margin:0;font:15px system-ui;background:#0b1020;color:#e6e9f2;padding:14px;max-width:640px;margin:auto}
.card{background:#141b30;border:1px solid #243052;border-radius:14px;padding:14px;margin:12px 0}
h2,h3{margin:0 0 10px}a{color:#5eead4}label{display:block;margin:8px 0 3px;color:#9aa6c7;font-size:13px}
input,select{width:100%;padding:10px;border-radius:9px;border:1px solid #2c3a63;background:#0b1020;color:#fff}
button{padding:10px 14px;border:0;border-radius:9px;background:#2dd4bf;color:#04201c;font-weight:700;margin-top:10px}
button.r{background:#f87171;color:#2a0606}button.o{background:#fbbf24;color:#2a1d02}button.s{padding:6px 10px;margin:2px}
.nav a{margin-right:14px}.row{display:flex;gap:8px}.row>*{flex:1}
.k{font-family:monospace;color:#5eead4;word-break:break-all}.m{color:#9aa6c7;font-size:13px}
.tag{padding:2px 8px;border-radius:99px;font-size:12px;background:#1f3b2f;color:#4ade80}.tag.b{background:#3b1f1f;color:#f87171}
</style></head><body>
{% if session.get('admin') %}<div class=nav><a href=/admin>Dashboard</a><a href=/admin/keys>Keys</a><a href=/admin/logout>Logout</a></div>{% endif %}
{{ body|safe }}</body></html>"""

def page(body_tpl, **ctx):
    body = render_template_string(body_tpl, **ctx)
    return render_template_string(LAYOUT, body=body)

def admin_only(f):
    @wraps(f)
    def w(*a, **k):
        if not session.get("admin"):
            return redirect("/admin/login")
        if request.method == "POST" and not hmac.compare_digest(
                request.form.get("csrf", ""), session.get("csrf", "x")):
            abort(403)
        return f(*a, **k)
    return w

@web.get("/claim")
def claim():
    d = tokens.get(request.args.get("t", ""))
    if not d or d["used"]:
        return "Invalid or expired link.", 400
    if time.time() - d["created"] < int(settings()["min_seconds"]):
        return "Verification too fast. Complete the steps properly.", 403
    d["verified"] = True
    return "<h2>✅ Verified!</h2><p>Go back to Telegram and tap <b>Claim Key</b>.</p>"

_fails = {}
@web.route("/admin/login", methods=["GET", "POST"])
def login():
    ip = request.remote_addr
    if request.method == "POST":
        if _fails.get(ip, (0, 0))[0] >= 5 and time.time() - _fails[ip][1] < 600:
            return page("<div class=card>Too many attempts. Wait 10 minutes.</div>")
        if hmac.compare_digest(request.form.get("p", ""), ADMIN_PASS):
            session.clear(); session["admin"] = True; session["csrf"] = secrets.token_hex(16)
            return redirect("/admin")
        c = _fails.get(ip, (0, 0))[0] + 1
        _fails[ip] = (c, time.time())
    return page("""<div class=card><h2>Admin Login</h2><form method=post>
        <label>Password</label><input type=password name=p autofocus>
        <button>Login</button></form></div>""")

@web.get("/admin/logout")
def logout():
    session.clear(); return redirect("/admin/login")

DASH = """
<div class=card><h2>Dashboard</h2>
<div class=row><div><div class=m>Total keys</div><h3>{{st.total}}</h3></div>
<div><div class=m>Active</div><h3>{{st.active}}</h3></div>
<div><div class=m>Blocked</div><h3>{{st.blocked}}</h3></div></div>
<div class=m>Bot status: {{ 'ON ✅' if s.enabled else 'OFF ⛔' }}</div></div>

<div class=card><h3>Bot Settings</h3><form method=post action=/admin/settings>
<input type=hidden name=csrf value="{{session.csrf}}">
<label>Bot enabled</label><select name=enabled><option value=1 {{'selected' if s.enabled}}>ON</option><option value=0 {{'selected' if not s.enabled}}>OFF</option></select>
<div class=row><div><label>Key duration (hours)</label><input type=number name=key_hours value="{{s.key_hours}}" min=1></div>
<div><label>Max devices</label><input type=number name=max_devices value="{{s.max_devices}}" min=1></div></div>
<div class=row><div><label>Cooldown (hours)</label><input type=number name=cooldown_hours value="{{s.cooldown_hours}}" min=0></div>
<div><label>Min verify time (sec)</label><input type=number name=min_seconds value="{{s.min_seconds}}" min=0></div></div>
<label>Shortener API URL</label><input name=shortener_url value="{{s.shortener_url}}">
<label>Welcome message</label><input name=welcome value="{{s.welcome}}">
<button>Save settings</button></form></div>

<div class=card><h3>Generate Key Manually</h3><form method=post action=/admin/gen>
<input type=hidden name=csrf value="{{session.csrf}}">
<label>Username / note</label><input name=username value="manual">
<div class=row><div><label>Duration</label><input type=number name=duration value=30 min=1></div>
<div><label>Unit</label><select name=unit><option>minutes</option><option>hours</option><option selected>days</option></select></div>
<div><label>Devices</label><input type=number name=devices value=1 min=1></div></div>
<div class=row><div><label>How many keys</label><input type=number name=count value=1 min=1 max=50></div></div>
<button>Generate</button></form>
{% if new %}<hr>{% for k in new %}<div class=k>{{k}}</div>{% endfor %}{% endif %}</div>
"""

def key_stats():
    d = db("GET", "FIXAMODS_USERS").json() or {}
    vals = [v for v in d.values() if isinstance(v, dict)]
    blocked = sum(1 for v in vals if v.get("keyStatus") == "BLOCKED")
    return {"total": len(vals), "blocked": blocked, "active": len(vals) - blocked}, d

@web.get("/admin")
@admin_only
def dash():
    st, _ = key_stats()
    return page(DASH, s=settings(), st=st, new=session.pop("new", None))

@web.post("/admin/settings")
@admin_only
def set_settings():
    f = request.form
    new = {"enabled": f.get("enabled") == "1",
           "key_hours": max(1, int(f.get("key_hours", 24))),
           "max_devices": max(1, int(f.get("max_devices", 1))),
           "cooldown_hours": max(0, int(f.get("cooldown_hours", 24))),
           "min_seconds": max(0, int(f.get("min_seconds", 20))),
           "shortener_url": f.get("shortener_url", "").strip(),
           "welcome": f.get("welcome", "").strip() or DEFAULTS["welcome"]}
    save_settings(new)
    return redirect("/admin")

@web.post("/admin/gen")
@admin_only
def gen():
    f = request.form
    unit = f.get("unit", "days")
    if unit not in ("minutes", "hours", "days"):
        abort(400)
    keys = [make_key(f.get("username", "manual")[:40], max(1, int(f.get("duration", 1))), unit,
                     max(1, int(f.get("devices", 1))))
            for _ in range(min(50, max(1, int(f.get("count", 1)))))]
    session["new"] = [k for k in keys if k]
    return redirect("/admin")

KEYS = """
<div class=card><h2>Keys</h2><form method=get><input name=q placeholder="Search key or username" value="{{q}}"><button>Search</button></form></div>
{% for k,v in rows %}<div class=card>
<div class=k>{{k}}</div>
<div class=m>{{v.get('username')}} • until {{v.get('validity')}} • devices {{v.get('maxDevices')}}</div>
<span class="tag {{'b' if v.get('keyStatus')=='BLOCKED'}}">{{v.get('keyStatus')}}</span>
<form method=post action="/admin/key/{{k}}" style="margin-top:6px">
<input type=hidden name=csrf value="{{session.csrf}}">
{% if v.get('keyStatus')=='BLOCKED' %}<button class=s name=a value=unblock>Unblock</button>
{% else %}<button class="s o" name=a value=block>Block</button>{% endif %}
<button class=s name=a value=extend>+24h</button>
<button class="s r" name=a value=delete onclick="return confirm('Delete this key?')">Delete</button>
</form></div>{% endfor %}
<div class=m>Showing {{rows|length}} of {{total}}</div>
"""

@web.get("/admin/keys")
@admin_only
def keys():
    q = request.args.get("q", "").strip().lower()
    _, d = key_stats()
    items = [(k, v) for k, v in d.items() if isinstance(v, dict)
             and (not q or q in k.lower() or q in str(v.get("username", "")).lower())]
    items.sort(key=lambda kv: kv[0])
    return page(KEYS, rows=items[:100], total=len(items), q=q)

@web.post("/admin/key/<key>")
@admin_only
def key_action(key):
    if not key.startswith("FIXA-") or "/" in key or "." in key:
        abort(400)
    a = request.form.get("a")
    if a == "delete":
        db("DELETE", f"FIXAMODS_USERS/{key}")
    elif a in ("block", "unblock"):
        s = "BLOCKED" if a == "block" else "ACTIVE"
        db("PATCH", f"FIXAMODS_USERS/{key}", json={"status": s, "keyStatus": s})
    elif a == "extend":
        v = (db("GET", f"FIXAMODS_USERS/{key}/validity").json() or "")
        try:
            base = max(datetime.strptime(v, FMT), datetime.now())
        except Exception:
            base = datetime.now()
        db("PATCH", f"FIXAMODS_USERS/{key}", json={"validity": (base + timedelta(hours=24)).strftime(FMT)})
    return redirect(request.referrer or "/admin/keys")

# ---------------- telegram bot ----------------
async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(settings()["welcome"])

async def getkey(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    s, uid = settings(), update.effective_user.id
    if not s["enabled"]:
        await update.message.reply_text("⛔ Key system is temporarily off.")
        return
    last = db("GET", f"FIXAMODS_BOT/last/{uid}").json() or 0
    wait = int(s["cooldown_hours"]) * 3600 - (time.time() - last)
    if wait > 0:
        await update.message.reply_text(f"⏳ Try again in {int(wait // 3600)}h {int(wait % 3600 // 60)}m.")
        return
    t = secrets.token_urlsafe(16)
    tokens[t] = {"uid": uid, "created": time.time(), "verified": False, "used": False}
    try:
        link = f"{s['shortener_url']}&url={quote(f'{BASE_URL}/claim?t={t}')}&format=text"
        short = requests.get(link, timeout=10).text.strip()
    except Exception:
        await update.message.reply_text("Shortener error, try again later.")
        return
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("🔗 Open Verification Link", url=short)],
                               [InlineKeyboardButton("✅ Claim Key", callback_data=f"claim:{t}")]])
    await update.message.reply_text(
        "1️⃣ Open the link and complete it\n2️⃣ Come back and tap *Claim Key*",
        reply_markup=kb, parse_mode="Markdown")

async def claim_btn(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q, s = update.callback_query, settings()
    t = q.data.split(":", 1)[1]
    d = tokens.get(t)
    if not d or d["uid"] != q.from_user.id or d["used"]:
        await q.answer(); await q.edit_message_text("❌ Invalid or used link. Send /getkey again.")
        return
    if not d["verified"]:
        await q.answer("Complete the verification link first!", show_alert=True)
        return
    await q.answer()
    d["used"] = True
    key = make_key(f"tg_{q.from_user.id}", int(s["key_hours"]), "hours", int(s["max_devices"]))
    if not key:
        await q.edit_message_text("❌ Database error. Contact support.")
        return
    db("PUT", f"FIXAMODS_BOT/last/{q.from_user.id}", json=time.time())
    await q.edit_message_text(
        f"🎉 *Key unlocked!*\n\n`{key}`\n\n⏱ {s['key_hours']} Hours • Timer starts on 1st login",
        parse_mode="Markdown")

def main():
    threading.Thread(target=lambda: web.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000))),
                     daemon=True).start()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("getkey", getkey))
    app.add_handler(CallbackQueryHandler(claim_btn, pattern="^claim:"))
    app.run_polling()

if __name__ == "__main__":
    main()
