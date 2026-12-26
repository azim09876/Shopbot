#!/usr/bin/env python3
"""Telegram Shop Bot — premium emoji, colored buttons, auto/manual delivery & deposit.

Run:  pip install requests   then   python proxybot.py
Keep emoji.txt in the same folder. Data is stored in selling_bot_db.json.
"""
import hashlib
import hmac
import html
import io
import json
import os
import random
import re
import string
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import requests

# ═════════════════════════ CONFIG ═════════════════════════
BOT_TOKEN = os.getenv("BOT_TOKEN") or "9232721127:AAFgf9xJrrEjNSwlRG0vzeqw1kQuDTukej4"
OWNER_ID = 7609926798
BASE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE, "selling_bot_db.json")
EMOJI_FILE = os.path.join(BASE, "emoji.txt")
PAYVORA = "https://payvora.online/api/"

LOCK = threading.RLock()
db = {}
session = requests.Session()
BOT_USERNAME = "NjProxyHub_bot"

# ═════════════════════════ EMOJI ══════════════════════════
EMOJI = {  # main choices (mostly from emoji.txt)
    "✔": "6053202116707622090", "❌": "6052869226677410910", "⚠": "6052867933892254014",
    "⛔": "6053376986301078841", "🚫": "6052902989415324360", "❗": "6053062818033309122",
    "❓": "6339378519239303549", "🌐": "6339280615459789282", "💬": "6052964261418769099",
    "📊": "6053234303192537471", "🔼": "6053325330729409422", "🔽": "6053078043692374997",
    "📈": "6053216517732964810", "📉": "6053183296160930683", "🔔": "6053142399482339205",
    "📌": "6052991826518873591", "💵": "6053104294532487625", "💸": "6052982111302850548",
    "💱": "6053387526150823179", "▶": "6053128350644311646", "🔴": "6053134711490878159",
    "🟢": "6053400449707416241", "➡": "6052883185321121442", "🔥": "6053163053980063912",
    "📣": "6053275839821257175", "🔍": "6053117952528493140", "🛡": "6052869252447215120",
    "🔗": "6052886672834566125", "ℹ": "6053028307971085979", "💯": "6053175754198358605",
    "🔄": "6053225373955530616", "🆕": "6339306810465327721", "📍": "6052854533594289999",
    "➕": "6339079894458179573", "💎": "6053314026375485069", "⭐": "6053229398339884957",
    "✨": "6053229479944264545", "👑": "6338946058982267602", "🗑": "6053400522721859262",
    "🔖": "6052914628776697272", "✉": "6053193097276298985", "🔒": "6052921672523061549",
    "📎": "6339251525646293192", "⚙": "6053063247530039664", "⌛": "6053323501073341449",
    "⬇": "6053169517905845173", "🛍": "6339201691140758295", "❤‍🔥": "6314409378971657327",
    "🎁": "6314298001879735512", "💰": "6312104703815590263", "🎉": "6314309731435420506",
    "👋": "6311842100925176802", "👍": "6314167383334329685", "🗓": "6314128625549450770",
    "👤": "5352861489541714456", "✅": "5352694861990501856", "📦": "6237772233104691646",
    "🛒": "6235727781427155894", "💳": "5190899075968441286", "📝": "5192739271886282680",
    "📢": "5789428375261023681", "🆔": "5192739271886282680", "🤝": "5337302974806922068",
    "🔑": "5197288647275071607", "⏳": "5337172996211648018", "🚀": "5352597830089347330",
}
EMOJI_RE = None
VS = "\ufe0f"


def norm(e):
    return e.replace(VS, "")


def build_emoji_re():
    global EMOJI_RE
    keys = sorted(EMOJI, key=len, reverse=True)
    EMOJI_RE = re.compile("(?:%s)\ufe0f?" % "|".join(
        "\ufe0f?".join(map(re.escape, k)) for k in keys))


def load_emoji():
    """Read every ID in emoji.txt; ask Telegram which emoji each unlabeled ID is."""
    ids = []
    if os.path.exists(EMOJI_FILE):
        with open(EMOJI_FILE, encoding="utf-8-sig") as f:
            for line in f:
                m = re.search(r"(\d{15,})\s*$", line)
                if not m:
                    continue
                label = norm(line[:m.start()].strip(" -\t"))
                if label:
                    EMOJI.setdefault(label, m.group(1))
                ids.append(m.group(1))
    else:
        print("⚠ emoji.txt not found")
    cache = db.setdefault("emoji_cache", {})
    missing = [i for i in ids if i not in cache]
    for n in range(0, len(missing), 200):
        res = api("getCustomEmojiStickers", custom_emoji_ids=missing[n:n + 200])
        for s in res.get("result", []):
            cache[s.get("custom_emoji_id", "")] = norm(s.get("emoji", ""))
    for i in ids:
        if cache.get(i):
            EMOJI.setdefault(cache[i], i)
    save_db()
    build_emoji_re()
    print(f"✨ Premium emoji loaded: {len(EMOJI)} symbols / {len(ids)} IDs")


def R(text):
    """Turn normal emoji into premium emoji (not inside <code>/<pre>)."""
    parts = re.split(r"(<code>.*?</code>|<pre>.*?</pre>|<tg-emoji.*?</tg-emoji>)", text, flags=re.S)
    for i in range(0, len(parts), 2):
        parts[i] = EMOJI_RE.sub(
            lambda m: f'<tg-emoji emoji-id="{EMOJI[norm(m.group())]}">{m.group()}</tg-emoji>', parts[i])
    return "".join(parts)


def esc(x):
    return html.escape(str(x))


def card(title, *lines, foot=""):
    """Common message design: title, divider, quoted body, hint."""
    body = "\n".join(x for x in lines if x)
    return (f"{title}\n━━━━━━━━━━━━━━━━" + (f"\n<blockquote>{body}</blockquote>" if body else "")
            + (f"\n{foot}" if foot else ""))


# ═════════════════════════ BUTTONS ════════════════════════
def with_icon(button, eid=None):
    """A leading emoji in the label becomes the animated button icon."""
    m = EMOJI_RE.match(button["text"])
    if m and button["text"][m.end():].strip():
        eid = eid or EMOJI[norm(m.group())]
        button["text"] = button["text"][m.end():].strip()
    if eid:
        button["icon_custom_emoji_id"] = eid
    return button


def btn(text, cb=None, style="primary", url=None, eid=None):
    b = {"text": text[:60], "style": style}
    if url:
        b["url"] = url
    else:
        b["callback_data"] = cb or "noop"
    return with_icon(b, eid)


def kb(*rows):
    return {"inline_keyboard": [r for r in rows if r]}


def grid(buttons, n=2):
    return [buttons[i:i + n] for i in range(0, len(buttons), n)]


def back(cb):
    return [btn("⬅️ Back", cb, "primary"), btn("❌ Close", "close", "danger")]


# ═════════════════════════ TELEGRAM ═══════════════════════
def api(method, _timeout=20, **kw):
    try:
        return session.post(f"https://api.telegram.org/bot{BOT_TOKEN}/{method}",
                            json=kw, timeout=_timeout).json()
    except Exception as e:
        return {"ok": False, "description": type(e).__name__}


def plain(p):
    """Copy of a payload without premium emoji (used if Telegram rejects them)."""
    p = json.loads(json.dumps(p))
    for k in ("text", "caption"):
        if k in p:
            p[k] = re.sub(r"<tg-emoji[^>]*>(.*?)</tg-emoji>", r"\1", p[k])
    markup = p.get("reply_markup") or {}
    for row in markup.get("inline_keyboard", []) + markup.get("keyboard", []):
        for b in row:
            eid = b.pop("icon_custom_emoji_id", None)
            symbol = next((k for k, v in EMOJI.items() if v == eid), None)
            if symbol:
                b["text"] = f"{symbol} {b['text']}"
    return p


def call(method, **p):
    res = api(method, **p)
    d = res.get("description", "")
    if res.get("error_code") == 400 and "not modified" not in d and "chat not found" not in d:
        res = api(method, **plain(p))
    return res


def send(chat, text, markup=None):
    p = {"chat_id": chat, "text": R(text), "parse_mode": "HTML"}
    if markup:
        p["reply_markup"] = markup
    return call("sendMessage", **p)


def show(chat, mid, text, markup=None):
    """Edit the current message, or send a new one."""
    if mid:
        p = {"chat_id": chat, "message_id": mid, "text": R(text), "parse_mode": "HTML"}
        if markup:
            p["reply_markup"] = markup
        res = call("editMessageText", **p)
        if res.get("ok") or "not modified" in res.get("description", ""):
            return res
    return send(chat, text, markup)


def send_file(chat, name, content, caption=""):
    try:
        return session.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendDocument",
            data={"chat_id": chat, "caption": R(caption), "parse_mode": "HTML"},
            files={"document": (name, io.BytesIO(content.encode("utf-8")))}, timeout=60).json()
    except Exception:
        return {"ok": False}


def download(file_id):
    try:
        path = api("getFile", file_id=file_id)["result"]["file_path"]
        r = session.get(f"https://api.telegram.org/file/bot{BOT_TOKEN}/{path}", timeout=60)
        r.raise_for_status()
        return r.content
    except Exception:
        return None


def notify_admins(text, markup=None, copy_from=None):
    for a in admins():
        send(a, text, markup)
        if copy_from:
            api("copyMessage", chat_id=a, from_chat_id=copy_from[0], message_id=copy_from[1])


# ═════════════════════════ DATABASE ═══════════════════════
DEFAULTS = {
    "admins": [], "bot_name": "SHOP BOT", "currency": "TK", "buy_label": "🛒 Buy",
    "welcome": "💎 Premium products — Fast delivery\n🚀 Secure • Reliable • 24/7",
    "support_link": "", "refer_reward": 5, "footer": "Thank you for shopping!",
    "low_stock_threshold": 5, "auto_announce": True, "txt_from_qty": 5, "points_ratio": 10, "points_per_redeem": 100,
    "join_force_enabled": False, "join_force_channel": "", "join_force_link": "",
    "manual_deposit": True, "payment_methods": {},
    "binance": {"enabled": False, "uid": "", "api_key": "", "secret": "", "rate": 120, "min_usdt": 1,
                "since": 0},
    "payvora": {"enabled": False, "api_key": "", "callback_url": "", "min_topup": 10},
    "vip_tiers": {"vip": {"min_spent": 500, "discount": 5, "label": "⭐ VIP"},
                  "vvip": {"min_spent": 2000, "discount": 10, "label": "👑 VVIP"}},
}


def load_db():
    global db
    if os.path.exists(DB_FILE):
        with open(DB_FILE, encoding="utf-8") as f:
            db = json.load(f)  # a broken file stops the bot instead of wiping data
        stamp = DB_FILE + ".before_update"
        if not os.path.exists(stamp):
            with open(stamp, "w", encoding="utf-8") as f:
                json.dump(db, f, ensure_ascii=False)
    else:
        db = {}
    migrate()


def migrate():
    for k in ("settings", "categories", "products", "users", "orders", "transactions",
              "topup_requests", "states", "temp", "coupons", "wishlists", "flash_sales", "emoji_cache"):
        db.setdefault(k, {})
    db.setdefault("banned_users", [])
    s = db["settings"]
    for k, v in DEFAULTS.items():
        s.setdefault(k, json.loads(json.dumps(v)))
    for key, m in s["payment_methods"].items():
        m.setdefault("name", key)
        m["number"] = m.get("number") or m.pop("account", "")
        m.setdefault("min_topup", 10)
        m.setdefault("rate", 1)
        m.setdefault("enabled", False)
        m.setdefault("note", "")
    # old VPN/Proxy market products become normal products (stock is kept)
    for p in db["products"].values():
        p.pop("market", None)
        p.setdefault("data", [])
        p.setdefault("delivery_type", "auto" if p["data"] else "manual")
        if p.get("file_id"):
            p.setdefault("file_ids", []).append(
                {"file_id": p.pop("file_id"), "file_type": p.pop("file_type", "document")})
    save_db()


def save_db():
    with LOCK:
        with open(DB_FILE + ".tmp", "w", encoding="utf-8") as f:
            f.write(json.dumps(db, ensure_ascii=False))  # one-shot snapshot
        os.replace(DB_FILE + ".tmp", DB_FILE)


def S():
    return db["settings"]


def admins():
    return list(dict.fromkeys([OWNER_ID] + [int(a) for a in S()["admins"]]))


def is_admin(uid):
    return uid in admins()


def user(uid):
    with LOCK:
        u = db["users"].setdefault(str(uid), {})
        for k, v in (("name", ""), ("username", ""), ("balance", 0.0), ("refers", 0),
                     ("referred_by", None), ("joined", int(time.time())),
                     ("total_spent", 0.0), ("points", 0)):
            u.setdefault(k, v)
        return u


def new_id(prefix):
    return prefix + "".join(random.choices(string.ascii_uppercase + string.digits, k=8))


def money(x):
    return f"{float(x):,.2f}".replace(".00", "") + " " + S()["currency"]


def when(ts):
    return datetime.fromtimestamp(ts).strftime("%d/%m/%Y %H:%M")


def set_state(uid, state, **data):
    with LOCK:
        db["states"][str(uid)] = state
        db["temp"][str(uid)] = data
        save_db()


def clear_state(uid):
    with LOCK:
        db["states"].pop(str(uid), None)
        db["temp"].pop(str(uid), None)
        save_db()


def ask(chat, mid, state, prompt, cancel="close", **data):
    set_state(chat, state, **data)
    show(chat, mid, prompt, kb([btn("❌ Cancel", "cancel:" + cancel, "danger")]))


# ═════════════════════════ PRICING ════════════════════════
def vip(uid):
    spent = user(uid)["total_spent"]
    for key in ("vvip", "vip"):
        t = S()["vip_tiers"][key]
        if spent >= t["min_spent"]:
            return t["label"], t["discount"]
    return "👤 Normal", 0


def unit_price(uid, pid):
    price = float(db["products"][pid]["price"])
    flash = db["flash_sales"].get(pid)
    if flash and flash.get("ends_at", 0) > time.time():
        price = float(flash["sale_price"])
    return price * (1 - vip(uid)[1] / 100)


def quote(uid, pid, qty):
    total = unit_price(uid, pid) * qty
    code = db["temp"].get(f"c{uid}")
    c = db["coupons"].get(code or "")
    off = 0
    if c and c.get("active", True) and c.get("uses_left", 0) > 0:
        off = min(total, total * c["value"] / 100 if c["type"] == "percent" else c["value"])
    else:
        code = None
    return round(max(0, total - off), 2), round(off, 2), code


def stock_label(p):
    if p["delivery_type"] != "auto":
        return "🔵 Manual delivery"
    return f"🟢 Stock: {len(p['data'])}" if p["data"] else "🔴 Stock Out (manual delivery)"


# ═════════════════════════ USER SCREENS ═══════════════════
MENU = {"deposit": "💳 Deposit", "balance": "💰 Balance", "orders": "📦 My Orders",
        "refer": "🎁 Refer", "search": "🔍 Search", "wish": "⭐ Wishlist",
        "support": "💬 Support", "profile": "👤 Profile", "help": "❓ Help", "admin": "⚙️ Admin Panel"}


def key_btn(label, style):
    return with_icon({"text": label, "style": style})


def main_menu(uid):
    rows = [[key_btn(S()["buy_label"], "success")],
            [key_btn(MENU["deposit"], "primary"), key_btn(MENU["balance"], "primary")],
            [key_btn(MENU["orders"], "primary"), key_btn(MENU["profile"], "primary")],
            [key_btn(MENU["search"], "primary"), key_btn(MENU["wish"], "primary")],
            [key_btn(MENU["refer"], "success"), key_btn(MENU["support"], "success")],
            [key_btn(MENU["help"], "primary")]]
    if is_admin(uid):
        rows.append([key_btn(MENU["admin"], "danger")])
    return {"keyboard": rows, "resize_keyboard": True}


def welcome(chat):
    u = user(chat)
    send(chat, card(f"👑 <b>{esc(S()['bot_name'])}</b> 👑",
                    f"👋 স্বাগতম, <b>{esc(u['name'] or 'Friend')}</b>!",
                    f"🆔 আপনার ID: <code>{chat}</code>",
                    f"💰 Balance: <b>{money(u['balance'])}</b>",
                    foot=f"{esc(S()['welcome'])}\n\n⬇️ নিচের menu থেকে বেছে নিন"), main_menu(chat))


def channel_ref(value):
    """@name, name, t.me/name or -100… ID -> what Telegram accepts."""
    v = str(value).strip()
    if re.fullmatch(r"-100\d{5,}", v):
        return v
    v = re.sub(r"^(https?://)?(t|telegram)\.me/", "", v).strip("/").lstrip("@")
    return "@" + v if re.fullmatch(r"[A-Za-z]\w{3,31}", v) else ""


def check_channel(ref):
    """Empty string if the bot can check members there, else the reason."""
    if not ref:
        return "Channel সেট করা নেই। @username দিন অথবা channel-এর একটি post forward করুন।"
    me = api("getMe").get("result", {}).get("id")
    res = api("getChatMember", chat_id=ref, user_id=me)
    if res.get("result", {}).get("status") not in ("administrator", "creator"):
        return "Bot ওই channel-এর admin নয় অথবা channel ভুল। " + esc(res.get("description", ""))
    return ""


last_join_alert = [0]


def joined(uid):
    s = S()
    if is_admin(uid) or not (s["join_force_enabled"] and s["join_force_channel"]):
        return True
    res = api("getChatMember", chat_id=channel_ref(s["join_force_channel"]), user_id=uid)
    if not res.get("ok") and time.time() - last_join_alert[0] > 600:
        last_join_alert[0] = time.time()
        notify_admins(f"⚠️ <b>Force Join কাজ করছে না</b>\n{esc(res.get('description', ''))}\n"
                      "📌 Settings থেকে Join Channel আবার দিন।")
    m = res.get("result", {})
    return m.get("status") in ("member", "administrator", "creator") \
        or (m.get("status") == "restricted" and bool(m.get("is_member")))


def join_url():
    ref = channel_ref(S()["join_force_channel"])
    return S()["join_force_link"] or ("https://t.me/" + ref[1:] if ref.startswith("@") else "")


def ask_join(chat):
    url = join_url()
    send(chat, card("📣 <b>Channel Join করুন</b>", "🔒 Bot ব্যবহার করতে আমাদের channel-এ join করতে হবে।",
                    foot="1️⃣ Join Channel চাপুন\n2️⃣ ফিরে এসে Verify চাপুন"),
         kb([btn("📣 Join Channel", url=url, style="primary")] if url else [],
            [btn("✅ Verify", "joined", "success")]))


def product_button(uid, pid, p):
    out = p["delivery_type"] == "auto" and not p["data"]
    label = f"{p['name']} • {money(unit_price(uid, pid))}" + (" • Stock Out" if out else "")
    return [btn(label, "p:" + pid, "danger" if out else "success", eid=p.get("emoji_id"))]


def visible():
    return {k: p for k, p in db["products"].items() if not p.get("hidden")}


def shop(chat, mid=None, cat=None):
    items = visible()
    rows = []
    if cat is None:
        rows = grid([btn(c["name"], "cat:" + k, "primary", eid=c.get("emoji_id"))
                     for k, c in db["categories"].items()])
        rows += [product_button(chat, k, p) for k, p in items.items()
                 if p.get("cat_id") not in db["categories"]]
        rows.append([btn("❌ Close", "close", "danger")])
        title = "🛒 <b>𝗦𝗛𝗢𝗣</b>"
    else:
        rows = [product_button(chat, k, p) for k, p in items.items() if p.get("cat_id") == cat]
        rows.append(back("shop"))
        title = f"🛍 <b>{esc(db['categories'].get(cat, {}).get('name', 'Products'))}</b>"
    empty = "" if len(rows) > 1 else "\n\n❌ এখনো কোনো product নেই।"
    show(chat, mid, f"{title}\n━━━━━━━━━━━━━━\n📌 একটি বেছে নিন{empty}", kb(*rows[:95]))


def product_view(chat, mid, pid, qty=1):
    p = db["products"].get(pid)
    if not p or p.get("hidden"):
        return show(chat, mid, "❌ Product পাওয়া যায়নি।", kb(back("shop")))
    qty = max(1, min(qty, max(1, int(p.get("max_qty", 100) or 100))))
    total, off, code = quote(chat, pid, qty)
    out = p["delivery_type"] == "auto" and len(p["data"]) < qty
    text = card(f"💎 <b>{esc(p['name'])}</b>",
                f"📝 {esc(p['desc'])}" if p.get("desc") else "",
                f"🗓 Validity: {esc(p['validity'])}" if p.get("validity") else "",
                f"💵 দাম: <b>{money(unit_price(chat, pid))}</b>", stock_label(p),
                f"📦 Quantity: <b>{qty}</b>",
                f"🎁 Coupon {esc(code)}: -{money(off)}" if code else "",
                f"💰 মোট: <b>{money(total)}</b>", f"👤 Balance: {money(user(chat)['balance'])}",
                foot=f"📎 {S()['txt_from_qty']}+ কিনলে TXT file-এ delivery")
    wished = pid in db["wishlists"].get(str(chat), [])
    show(chat, mid, text, kb(
        [btn("🔽 -1", f"q:{pid}:{qty - 1}", "danger"), btn(str(qty), "noop"),
         btn("🔼 +1", f"q:{pid}:{qty + 1}", "success")],
        [btn("➕ +5", f"q:{pid}:{qty + 5}"), btn("📝 Custom Qty", "cq:" + pid)],
        [btn("🛒 Manual Order" if out else "✅ Buy Now", f"ok:{pid}:{qty}", "success")],
        [btn("🎁 Coupon", "coupon:" + pid), btn("❌ Unwish" if wished else "⭐ Wishlist", "w:" + pid)],
        back("cat:" + p["cat_id"] if p.get("cat_id") in db["categories"] else "shop")))


def confirm(chat, mid, pid, qty):
    p = db["products"].get(pid)
    if not p:
        return shop(chat, mid)
    total = quote(chat, pid, qty)[0]
    show(chat, mid, f"❓ <b>Order confirm করবেন?</b>\n💎 {esc(p['name'])} × {qty}\n💰 {money(total)}",
         kb([btn("✅ Confirm", f"buy:{pid}:{qty}:{int(total * 100)}", "success"),
             btn("❌ Cancel", "p:" + pid, "danger")]))


def buy(chat, mid, pid, qty, seen_cents):
    with LOCK:
        p, u = db["products"].get(pid), user(chat)
        if not p or p.get("hidden") or not 1 <= qty <= int(p.get("max_qty", 99) or 99):
            return shop(chat, mid)
        total, off, code = quote(chat, pid, qty)
        if int(total * 100) != seen_cents:  # price changed since the confirm screen
            return product_view(chat, mid, pid, qty)
        if round(u["balance"], 2) < total:
            return show(chat, mid, f"❌ <b>Balance কম!</b>\nদরকার {money(total)}, আছে {money(u['balance'])}",
                        kb([btn("💳 Deposit", "dep", "success")], back("p:" + pid)))
        items = []
        if p["delivery_type"] == "auto" and len(p["data"]) >= qty:
            items, p["data"] = p["data"][:qty], p["data"][qty:]
        ratio = S()["points_ratio"]
        points = int(total / ratio) if ratio else 0
        u["balance"] = round(u["balance"] - total, 2)
        log_balance(u, -total, "Purchase")
        u["total_spent"] = round(u["total_spent"] + total, 2)
        u["points"] += points
        if code:
            db["coupons"][code]["uses_left"] -= 1
            db["temp"].pop(f"c{chat}", None)
        oid = new_id("ORD")
        order = db["orders"][oid] = {
            "user_id": str(chat), "prod_id": pid, "prod_name": p["name"], "qty": qty,
            "price": total, "points": points, "time": int(time.time()),
            "status": "completed" if items else "processing", "delivery": "\n\n".join(items)}
        save_db()
    head = (f"📝 Order: <code>{oid}</code>\n💎 {esc(p['name'])} × {qty}\n"
            f"💸 Paid: {money(total)}\n💰 Balance: {money(u['balance'])}")
    who = f"👤 {esc(u['name'])} (<code>{chat}</code>)"
    if items:
        deliver_items(chat, mid, head, order, oid)
        send_product_files(chat, p)
        notify_admins(f"🔔 <b>Auto Order</b>\n{head.split(chr(10) + '💰')[0]}\n{who}")
        stock_alert(p)
    else:
        show(chat, mid, f"⏳ <b>Order admin-এর কাছে পাঠানো হয়েছে</b>\n{head}\n\n"
                        "🚀 Manual delivery খুব শীঘ্রই পাবেন।", kb([btn("❌ Close", "close", "danger")]))
        notify_admins(f"🔔 <b>Manual Order</b>\n{head.split(chr(10) + '💰')[0]}\n{who}",
                      order_admin_kb(oid))


def order_file(oid, o):
    items = str(o.get("delivery", "")).split("\n\n")
    lines = ["═" * 34, f"  {S()['bot_name']} — ORDER", "═" * 34, f"Order ID : {oid}",
             f"Product  : {o['prod_name']}", f"Quantity : {o.get('qty', 1)}",
             f"Paid     : {money(o['price'])}", f"Date     : {when(o['time'])}", "═" * 34, ""]
    lines += [f"[{n}]\n{item}\n" for n, item in enumerate(items, 1)]
    return "\n".join(lines + [S()["footer"]])


def needs_file(o):
    return o.get("qty", 1) >= S()["txt_from_qty"] or len(str(o.get("delivery", ""))) > 3000


def items_text(o):
    return "\n".join(f"🔑 <b>Item {n}</b>\n<code>{esc(x)}</code>"
                     for n, x in enumerate(str(o.get("delivery", "")).split("\n\n"), 1))


def deliver_items(chat, mid, head, order, oid):
    as_file = needs_file(order)
    text = card("🎉 <b>𝗢𝗥𝗗𝗘𝗥 𝗗𝗘𝗟𝗜𝗩𝗘𝗥𝗘𝗗</b>", head,
                foot=("📎 আপনার সব item নিচের <b>TXT file</b>-এ আছে" if as_file else items_text(order))
                + f"\n\n🤝 {esc(S()['footer'])}")
    show(chat, mid, text, kb([btn("📦 My Orders", "orders"), btn("🛒 Buy More", "shop", "success")],
                             [btn("❌ Close", "close", "danger")]))
    if as_file:
        send_file(chat, oid + ".txt", order_file(oid, order), f"📎 <b>{esc(order['prod_name'])}</b> × {order['qty']}")


def send_product_files(chat, p):
    for f in p.get("file_ids", []):
        kind = f.get("file_type", "document")
        api("sendPhoto" if kind == "photo" else "sendDocument",
            **{"chat_id": chat, "photo" if kind == "photo" else "document": f["file_id"]})


def stock_alert(p):
    left = len(p["data"])
    if left <= S()["low_stock_threshold"]:
        notify_admins(f"{'⚠️ <b>Low stock' if left else '🔴 <b>Stock Out'}:</b> {esc(p['name'])} — {left}")


def balance_view(chat, mid=None):
    u = user(chat)
    label, off = vip(chat)
    rows = [[btn("💳 Deposit", "dep", "success")]]
    if u["points"] >= S()["points_per_redeem"]:
        rows.append([btn("⭐ Redeem Points", "redeem", "primary")])
    show(chat, mid, f"💰 <b>Balance: {money(u['balance'])}</b>\n━━━━━━━━━━━━━━\n"
                    f"📈 Total spent: {money(u['total_spent'])}\n👑 Level: {esc(label)} ({off}% off)\n"
                    f"⭐ Points: {u['points']}\n🎁 Refers: {u['refers']}",
         kb(*rows, [btn("❌ Close", "close", "danger")]))


ICONS = {"completed": "✅", "processing": "⏳", "refunded": "❌"}


def orders_view(chat, mid=None, uid=None, back_cb=None):
    uid = str(uid or chat)
    mine = sorted(((k, o) for k, o in db["orders"].items() if str(o["user_id"]) == uid),
                  key=lambda x: -x[1]["time"])[:15]
    rows = [[btn(f"{ICONS.get(o['status'], '📝')} {o['prod_name']} • {money(o['price'])}",
                 ("A:order:" if back_cb else "o:") + k, "primary")] for k, o in mine]
    rows.append(back(back_cb) if back_cb else [btn("❌ Close", "close", "danger")])
    show(chat, mid, "📦 <b>𝗢𝗥𝗗𝗘𝗥𝗦</b>" + ("" if mine else "\n❌ No orders yet!"), kb(*rows))


def order_text(oid, o):
    lines = card(f"{ICONS.get(o['status'], '📝')} <b>ORDER {esc(o['status']).upper()}</b>",
                 f"🆔 <code>{oid}</code>", f"💎 {esc(o['prod_name'])} × {o.get('qty', 1)}",
                 f"💸 {money(o['price'])}", f"🗓 {when(o['time'])}")
    if o.get("delivery") and not needs_file(o):
        lines += "\n" + items_text(o)
    return lines


def refer_view(chat, mid=None):
    show(chat, mid, f"🎁 <b>𝗥𝗘𝗙𝗘𝗥 & 𝗘𝗔𝗥𝗡</b>\n🔗 <code>https://t.me/{BOT_USERNAME}?start=ref{chat}</code>\n"
                    f"👤 Total refers: {user(chat)['refers']}\n💸 Per refer: {money(S()['refer_reward'])}",
         kb([btn("🚀 Share Link", url=f"https://t.me/share/url?url=https://t.me/{BOT_USERNAME}?start=ref{chat}",
                 style="success")], [btn("❌ Close", "close", "danger")]))


def wish_view(chat, mid=None):
    ids = [i for i in db["wishlists"].get(str(chat), []) if i in visible()]
    rows = [product_button(chat, i, db["products"][i]) for i in ids]
    show(chat, mid, "⭐ <b>𝗪𝗜𝗦𝗛𝗟𝗜𝗦𝗧</b>" + ("" if ids else "\n❌ খালি"),
         kb(*rows, [btn("❌ Close", "close", "danger")]))


def profile_view(chat, mid=None):
    u = user(chat)
    mine = [o for o in db["orders"].values() if str(o["user_id"]) == str(chat)]
    label, off = vip(chat)
    show(chat, mid, card("👤 <b>𝗠𝗬 𝗣𝗥𝗢𝗙𝗜𝗟𝗘</b>", f"📝 নাম: <b>{esc(u['name'] or '—')}</b>",
                         f"🆔 ID: <code>{chat}</code>", f"👑 Level: {esc(label)} ({off}% ছাড়)",
                         f"💰 Balance: <b>{money(u['balance'])}</b>", f"📈 মোট খরচ: {money(u['total_spent'])}",
                         f"📦 Orders: {len(mine)}", f"⭐ Points: {u['points']}",
                         f"🗓 Joined: {when(u['joined'])}"),
         kb([btn("💳 Deposit", "dep", "success"), btn("📦 Orders", "orders")],
            [btn("📊 Balance History", "history"), btn("❌ Close", "close", "danger")]))


def history_view(chat, mid):
    rows = [f"{'🟢' if d >= 0 else '🔴'} {'+' if d >= 0 else '-'}{money(abs(d))} • {esc(why)}\n     🗓 {when(t)}"
            for t, d, why in reversed(user(chat).get("log", [])[-10:])]
    show(chat, mid, card("📊 <b>𝗕𝗔𝗟𝗔𝗡𝗖𝗘 𝗛𝗜𝗦𝗧𝗢𝗥𝗬</b>", *(rows or ["❌ কোনো history নেই"])),
         kb([btn("💳 Deposit", "dep", "success"), btn("❌ Close", "close", "danger")]))


def help_view(chat, mid=None):
    show(chat, mid, card("❓ <b>কীভাবে ব্যবহার করবেন</b>",
                         "💳 <b>Deposit:</b> method বেছে balance add করুন",
                         "🛒 <b>Buy:</b> product → quantity → Confirm",
                         f"📎 {S()['txt_from_qty']} টি বা বেশি কিনলে TXT file পাবেন",
                         "📦 <b>My Orders:</b> আগের কেনা জিনিস আবার দেখুন",
                         "🎁 <b>Refer:</b> বন্ধু আনলে bonus",
                         "⭐ <b>Wishlist:</b> পছন্দের product রাখুন",
                         "👤 <b>Profile:</b> balance ও history"),
         kb([btn("💬 Support", url=S()["support_link"], style="success")] if S()["support_link"] else [],
            [btn("❌ Close", "close", "danger")]))


GUIDE = {
    "product": ("📦 Product Add", ["1️⃣ Admin Panel → Products → Add Product", "2️⃣ নাম → দাম → description → photo (Skip করা যায়)", "📣 Add হলেই সবাই announcement পাবে",
                "3️⃣ Panel থেকে Category, Description, Emoji Logo দিন", "4️⃣ Upload Stock চাপুন",
                "🔄 Auto/Manual: delivery-র ধরন বদলায়", "🚫 Hide: customer দেখবে না", "🔥 Flash Sale: সময়সীমার কম দাম"]),
    "stock": ("➕ Stock Upload", ["📎 UTF-8 .txt file দিন", "1️⃣ প্রতি line = ১টি item",
              "2️⃣ কয়েক line-এর item হলে মাঝে --- দিন", "⚠️ # দিয়ে শুরু line বাদ যায়",
              "🔍 Download Stock: বাকি stock দেখুন", "🔴 Stock শেষ হলে order manual হবে"]),
    "coupon": ("🎁 Coupon", ["1️⃣ Admin Panel → Coupons → Add Coupon", "2️⃣ Code লিখুন (যেমন SAVE10)",
               "3️⃣ Percent বা Flat বেছে নিন", "4️⃣ কত ছাড়, তারপর কতবার ব্যবহার",
               "🛒 Customer: product page → Coupon → code", "🟢 ON/OFF বা Delete: coupon চাপুন"]),
    "pay": ("💳 Payment", ["🚀 Auto: API Key + Callback URL দিয়ে ON করুন", "💵 Manual: Add Method চাপুন",
            "📝 Format: নাম | number | minimum", "💱 Rate: ১ unit পাঠালে কত balance",
            "✉️ Note: customer-কে নির্দেশনা", "✅ Deposits → TrxID মিলিয়ে Approve/Reject"]),
    "users": ("👤 Users", ["📎 All Users TXT: সবার পূর্ণ details", "🔍 Find: ID / username / নাম",
              "➕ Add • 💸 Cut • 📝 Set Balance", "🚫 Ban / ✅ Unban (কারণসহ)",
              "📎 Full Report: একজনের order, deposit, history", "🎁 Gift All: সবাইকে bonus"]),
    "order": ("⏳ Orders", ["🟢 Stock থাকলে নিজে নিজে delivery", "⏳ না থাকলে Pending Orders-এ আসে",
              "✅ Deliver: text, file বা photo পাঠান", "💸 Refund: টাকা balance-এ ফেরত"]),
    "other": ("⚙️ Others", ["📣 Broadcast: photo/voice/text + link button, preview, send", "📊 Sales Report: আজ/৭/৩০ দিনের বিক্রি",
              "⚙️ Settings: নাম, welcome, refer, VIP, join force", "📎 TXT File From Qty: কয়টি থেকে file",
              "⬇️ Backup: সব data সেভ ও restore", "🛡 Admins: নতুন admin (শুধু owner)"]),
}


def guide_view(chat, mid, key=None):
    if key in GUIDE:
        return show(chat, mid, card(f"<b>{GUIDE[key][0]}</b>", *GUIDE[key][1]), kb(back("A:guide")))
    show(chat, mid, card("❓ <b>𝗔𝗗𝗠𝗜𝗡 𝗚𝗨𝗜𝗗𝗘</b>", "📌 কোনটা জানতে চান?"),
         kb(*grid([btn(v[0], "A:guide:" + k) for k, v in GUIDE.items()]), back("A:home")))


# ═════════════════════════ DEPOSIT ════════════════════════
def auto_on():
    return S()["payvora"].get("enabled")


def deposit_view(chat, mid=None):
    rows = []
    if auto_on():
        rows.append([btn("🚀 Auto Pay (Instant)", "dep_auto", "success")])
    if bn_on():
        rows.append([btn("🟡 Binance Pay (USDT)", "dep_bn", "success")])
    if S()["manual_deposit"]:
        rows += grid([btn(f"💳 {m['name']}", "dep_m:" + k)
                      for k, m in S()["payment_methods"].items() if m["enabled"] and m["number"]])
    info = (["🚀 <b>Auto Pay:</b> সাথে সাথে balance add", "💵 <b>Manual Pay:</b> admin verify করে add"]
            if rows else ["❌ এখন deposit বন্ধ আছে, Support-এ যোগাযোগ করুন"])
    show(chat, mid, card("💳 <b>𝗔𝗗𝗗 𝗕𝗔𝗟𝗔𝗡𝗖𝗘</b>", f"💰 বর্তমান Balance: <b>{money(user(chat)['balance'])}</b>",
                         *info, foot="📌 Payment method বেছে নিন"),
         kb(*rows, [btn("📊 History", "history"), btn("❌ Close", "close", "danger")]))


def amount_kb(minimum):
    quick = [btn(f"💵 {a}", f"amt:{a}", "success") for a in (50, 100, 200, 500, 1000, 2000) if a >= minimum]
    return kb(*grid(quick, 3), [btn("❌ Cancel", "cancel:close", "danger")])


def payvora_post(endpoint, **data):
    try:
        data["api_key"] = S()["payvora"].get("api_key", "")
        res = session.post(PAYVORA + endpoint, data=data, timeout=20).json()
        return res if isinstance(res, dict) else {}
    except Exception as e:
        return {"status": False, "message": type(e).__name__}


def start_auto(chat, amount):
    cfg = S()["payvora"]
    clear_state(chat)
    res = payvora_post("create_invoice.php", user_id=chat, amount=amount,
                       customer_name=user(chat)["name"] or "Telegram User", customer_phone="",
                       customer_note=f"Bot Top-up | User {chat}", callback_url=cfg["callback_url"])
    inv, url = str(res.get("invoice_id") or ""), str(res.get("payment_url") or "")
    if not res.get("status") or not inv or not url:
        return send(chat, f"❌ Invoice তৈরি হয়নি: {esc(res.get('message', 'Gateway error'))}", main_menu(chat))
    rid = new_id("PV")
    with LOCK:
        db["topup_requests"][rid] = {
            "user_id": str(chat), "amount": float(res.get("amount") or amount), "invoice_id": inv,
            "method": "payvora", "status": "pending", "time": int(time.time())}
        save_db()
    send(chat, card("🚀 <b>𝗔𝗨𝗧𝗢 𝗣𝗔𝗬 𝗜𝗡𝗩𝗢𝗜𝗖𝗘</b>", f"🆔 Invoice: <code>{esc(inv)}</code>",
                    f"💰 Amount: <b>{money(amount)}</b>", "⏳ Status: Pending",
                    foot="1️⃣ Pay Now চাপুন\n2️⃣ Payment শেষ করুন\n✅ Balance নিজে নিজে add হবে"),
         kb([btn("💳 Pay Now", url=url, style="success")],
            [btn("🔄 Check Payment", "pv:" + rid, "primary")],
            [btn("❌ Close", "close", "danger")]))


def log_balance(u, delta, reason):
    u.setdefault("log", []).append([int(time.time()), round(delta, 2), reason])
    del u["log"][:-100]


def add_balance(uid, amount, reason="Balance update"):
    with LOCK:
        u = user(uid)
        u["balance"] = round(u["balance"] + amount, 2)
        log_balance(u, amount, reason)
        save_db()
        return u["balance"]


def check_invoice(rid):
    """Verify with the gateway and credit exactly once."""
    req = db["topup_requests"].get(rid)
    if not req or req["status"] != "pending":
        return bool(req and req["status"] == "approved")
    v = payvora_post("check_invoice.php", invoice_id=req["invoice_id"])
    if str(v.get("payment_status", "")).lower() != "paid":
        return False
    with LOCK:
        if req["status"] != "pending":
            return req["status"] == "approved"
        amount = float(v.get("amount") or 0)
        trx = str(v.get("trxid") or req["invoice_id"])
        if amount <= 0 or abs(amount - float(req["amount"])) > 0.009 or trx in db["transactions"]:
            req["status"] = "rejected"
            save_db()
            notify_admins(f"⚠️ Auto deposit mismatch: <code>{esc(req['invoice_id'])}</code>")
            return False
        req.update(status="approved", trxid=trx)
        db["transactions"][trx] = {"user_id": req["user_id"], "amount": amount,
                                   "method": "payvora", "time": int(time.time())}
        bal = add_balance(req["user_id"], amount, "Auto deposit")
    send(int(req["user_id"]), card("🎉 <b>𝗣𝗔𝗬𝗠𝗘𝗡𝗧 𝗦𝗨𝗖𝗖𝗘𝗦𝗦𝗙𝗨𝗟</b>", f"💰 Added: <b>+{money(amount)}</b>",
                                   f"🔖 TrxID: <code>{esc(trx)}</code>", f"💎 Balance: <b>{money(bal)}</b>", foot="🛒 এখন কেনাকাটা করুন!"))
    notify_admins(f"✅ Auto deposit {money(amount)} — <code>{req['user_id']}</code>")
    return True


def auto_watcher():
    while True:
        time.sleep(45)
        try:
            for rid, r in list(db["topup_requests"].items()):
                if r.get("method") == "payvora" and r["status"] == "pending" \
                        and time.time() - r.get("time", 0) < 86400:
                    check_invoice(rid)
        except Exception:
            traceback.print_exc()


class Callback(BaseHTTPRequestHandler):
    def do_POST(self):
        ok = False
        try:
            n = min(int(self.headers.get("Content-Length") or 0), 65536)
            inv = str(json.loads(self.rfile.read(n).decode("utf-8-sig")).get("invoice_id"))
            for rid, r in list(db["topup_requests"].items()):
                if str(r.get("invoice_id")) == inv:
                    ok = check_invoice(rid)
        except Exception:
            traceback.print_exc()
        self.do_GET(ok)

    def do_GET(self, ok=True):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"status": ok}).encode())

    def log_message(self, *a):
        pass


# ═════════════════════════ BINANCE ════════════════════════
BINANCE = "https://api.binance.com"
bn_cache = {"at": 0, "res": None}
bn_last_try = {}


def usd(x):
    return f"{x:.8f}".rstrip("0").rstrip(".")


def bn_ready():
    c = S()["binance"]
    return bool(c["uid"] and c["api_key"] and c["secret"])


def bn_on():
    return S()["binance"]["enabled"] and bn_ready()


def bn_history(fresh=False):
    """(list of Pay transactions of the last 24h, error text)."""
    with LOCK:  # one request at a time; the endpoint is rate limited
        if not fresh and time.time() - bn_cache["at"] < 10:
            return bn_cache["res"]
        c = S()["binance"]
        try:
            now = session.get(BINANCE + "/api/v3/time", timeout=10).json()["serverTime"]
            query = f"startTime={now - 86400000}&limit=100&recvWindow=10000&timestamp={now}"
            sign = hmac.new(c["secret"].encode(), query.encode(), hashlib.sha256).hexdigest()
            r = session.get(f"{BINANCE}/sapi/v1/pay/transactions?{query}&signature={sign}",
                            headers={"X-MBX-APIKEY": c["api_key"]}, timeout=20).json()
            ok = r.get("code") == "000000"
            res = (r.get("data") or [], "") if ok else ([], str(r.get("msg") or r.get("message") or "API error"))
        except Exception as e:
            res = ([], type(e).__name__)  # never print the signed URL
        bn_cache.update(at=time.time(), res=res)
        return res


def bn_verify(chat, order_id):
    """Credit a Binance Pay transfer exactly once. Returns (done, message)."""
    c = S()["binance"]
    data, error = bn_history()
    if error:
        notify_admins(f"⚠️ <b>Binance API error</b>\n{esc(error[:200])}")
        return False, "⚠️ এখন verify করা যাচ্ছে না। একটু পরে আবার চেষ্টা করুন।"
    want = order_id.upper()
    t = next((x for x in data if want in (str(x.get("transactionId", "")).upper(),
                                          str(x.get("orderId", "")).upper())), None)
    if not t:
        return False, "⏳ <b>Payment পাওয়া যায়নি।</b>\nID ঠিক আছে কিনা দেখে ১-২ মিনিট পর আবার পাঠান।"
    amount = float(t.get("amount") or 0)
    receiver = str((t.get("receiverInfo") or {}).get("binanceId") or "")
    if amount <= 0 or t.get("currency") != "USDT" or t.get("orderType") not in ("C2C", "PAY") \
            or (receiver and receiver != c["uid"]):
        return False, "❌ এটা আমাদের UID-তে পাঠানো USDT payment নয়।"
    if int(t.get("transactionTime") or 0) < c["since"] * 1000:
        return False, "❌ এই payment অনেক পুরোনো। Support-এ যোগাযোগ করুন।"
    if amount < c["min_usdt"]:
        return False, f"❌ Minimum {usd(c['min_usdt'])} USDT। Support-এ যোগাযোগ করুন।"
    key = "BN:" + str(t.get("transactionId"))
    credit = round(amount * c["rate"], 2)
    with LOCK:
        if key in db["transactions"]:
            return False, "❌ এই payment আগেই ব্যবহার হয়েছে।"
        db["transactions"][key] = {"user_id": str(chat), "amount": credit, "usdt": amount,
                                   "method": "binance", "time": int(time.time())}
        db["topup_requests"][new_id("BN")] = {
            "user_id": str(chat), "amount": amount, "credit": credit, "method": "binance",
            "method_name": "Binance Pay", "txn_num": str(t.get("transactionId")),
            "status": "approved", "time": int(time.time())}
        bal = add_balance(chat, credit, "Binance deposit")
    notify_admins(f"✅ Binance deposit {usd(amount)} USDT = {money(credit)} — <code>{chat}</code>")
    return True, card("🎉 <b>𝗣𝗔𝗬𝗠𝗘𝗡𝗧 𝗩𝗘𝗥𝗜𝗙𝗜𝗘𝗗</b>", f"💵 Received: <b>{usd(amount)} USDT</b>",
                      f"💰 Added: <b>+{money(credit)}</b>", f"💎 Balance: <b>{money(bal)}</b>")


def bn_start(chat, mid):
    c = S()["binance"]
    set_state(chat, "bn_id")
    show(chat, mid, card("🟡 <b>𝗕𝗜𝗡𝗔𝗡𝗖𝗘 𝗣𝗔𝗬</b>", f"🆔 UID: <code>{esc(c['uid'])}</code>",
                         f"💱 1 USDT = <b>{money(c['rate'])}</b>", f"📌 Minimum: <b>{usd(c['min_usdt'])} USDT</b>",
                         foot="1️⃣ UID-তে <b>USDT</b> পাঠান\n2️⃣ Payment details থেকে <b>Order ID</b> copy করুন\n"
                              "3️⃣ ID টা এখানে পাঠান"),
         kb([btn("❌ Cancel", "cancel:close", "danger")]))


def admin_binance(chat, mid=None):
    c = S()["binance"]
    mark = lambda v: "✅ Set" if v else "❌ নেই"
    on = c["enabled"]
    rows = [[btn(f"{'🟢' if on else '🔴'} Binance Pay: {'ON' if on else 'OFF'}", "A:bntog",
                 "success" if on else "danger")],
            [btn("🆔 Binance UID", "A:in:bn:uid")],
            [btn("💱 USDT Price", "A:in:bn:rate", "success"), btn("💵 Min Deposit", "A:in:bn:min_usdt", "success")]]
    if chat == OWNER_ID:
        rows.append([btn("🔑 API Key", "A:in:bn:api_key"), btn("🔐 Secret Key", "A:in:bn:secret")])
        rows.append([btn("🧪 Test API", "A:bntest", "success"), btn("🗑 Remove Keys", "A:bnclear", "danger")])
    show(chat, mid, card("🟡 <b>𝗕𝗜𝗡𝗔𝗡𝗖𝗘 𝗦𝗘𝗧𝗧𝗜𝗡𝗚𝗦</b>", f"🆔 UID: <code>{esc(c['uid'] or '—')}</code>",
                         f"💱 1 USDT = <b>{money(c['rate'])}</b>", f"💵 Minimum: <b>{usd(c['min_usdt'])} USDT</b>",
                         f"🔑 API Key: {mark(c['api_key'])}", f"🔐 Secret: {mark(c['secret'])}"),
         kb(*rows, back("A:pay")))


def safe_dump(**kw):
    """Database as JSON without the Binance keys."""
    copy = json.loads(json.dumps(db))
    copy["settings"].get("binance", {}).update(api_key="", secret="")
    return json.dumps(copy, ensure_ascii=False, **kw)


def manual_review(chat, mid, rid, approve):
    with LOCK:
        r = db["topup_requests"].get(rid)
        if not r or r["status"] != "pending" or r.get("method") == "payvora":
            return show(chat, mid, "ℹ️ এই request আগেই process হয়েছে।", kb(back("A:deps")))
        r["status"] = "approved" if approve else "rejected"
        if approve:
            db["transactions"][r["txn_num"]] = {"user_id": r["user_id"], "amount": r["credit"],
                                                "method": r["method"], "time": int(time.time())}
            add_balance(r["user_id"], r["credit"], "Manual deposit")
        save_db()
    send(int(r["user_id"]), f"✅ <b>Deposit approved!</b> +{money(r['credit'])}" if approve
         else f"❌ <b>Deposit rejected.</b>\nTrxID: <code>{esc(r['txn_num'])}</code>")
    show(chat, mid, f"{'✅ Approved' if approve else '❌ Rejected'} — {money(r.get('credit', 0))}",
         kb(back("A:deps")))


# ═════════════════════════ ADMIN SCREENS ══════════════════
def admin_panel(chat, mid=None):
    pending_o = sum(o["status"] == "processing" for o in db["orders"].values())
    pending_d = sum(r["status"] == "pending" and r.get("method") != "payvora"
                    for r in db["topup_requests"].values())
    revenue = sum(o["price"] for o in db["orders"].values() if o["status"] == "completed")
    show(chat, mid, card("⚙️ <b>𝗔𝗗𝗠𝗜𝗡 𝗣𝗔𝗡𝗘𝗟</b>", f"👤 Users: <b>{len(db['users'])}</b>",
                         f"📦 Products: <b>{len(db['products'])}</b>", f"📈 Total sales: <b>{money(revenue)}</b>",
                         f"⏳ Pending orders: <b>{pending_o}</b>", f"💳 Pending deposits: <b>{pending_d}</b>"), kb(
        [btn("📦 Products", "A:prods", "success"), btn("🛍 Categories", "A:cats", "success")],
        [btn(f"⏳ Orders ({pending_o})", "A:orders", "danger" if pending_o else "primary"),
         btn(f"💵 Deposits ({pending_d})", "A:deps", "danger" if pending_d else "primary")],
        [btn("📣 Broadcast", "A:bc:new", "success"), btn("👤 Users", "A:users:0", "success")],
        [btn("💳 Payments", "A:pay"), btn("🎁 Coupons", "A:coupons")],
        [btn("📊 Sales Report", "A:report"), btn("⚙️ Settings", "A:settings")],
        [btn("🛡 Admins", "A:admins"), btn("⬇️ Backup", "A:backup")],
        [btn("❓ Guide", "A:guide"), btn("❌ Close", "close", "danger")]))


def admin_products(chat, mid):
    rows = [[btn(f"{p['name']} • {money(p['price'])} • "
                 f"{len(p['data']) if p['delivery_type'] == 'auto' else 'Manual'}",
                 "A:prod:" + k, "danger" if p.get("hidden") else "primary", eid=p.get("emoji_id"))]
            for k, p in db["products"].items()]
    show(chat, mid, "📦 <b>𝗣𝗥𝗢𝗗𝗨𝗖𝗧 𝗠𝗔𝗡𝗔𝗚𝗘𝗠𝗘𝗡𝗧</b>",
         kb([btn("➕ Add Product", "A:in:newprod", "success")], *rows[:90], back("A:home")))


def admin_product(chat, mid, pid):
    p = db["products"].get(pid)
    if not p:
        return admin_products(chat, mid)
    cat = db["categories"].get(p.get("cat_id"), {}).get("name", "—")
    flash = db["flash_sales"].get(pid, {})
    sale = flash.get("ends_at", 0) > time.time()
    edit = lambda label, field: btn(label, f"A:in:edit:{field}:{pid}", "primary")
    show(chat, mid,
         f"💎 <b>{esc(p['name'])}</b>\n━━━━━━━━━━━━━━\n💵 Price: {money(p['price'])}\n"
         f"📝 Desc: {esc(p.get('desc') or '—')}\n🗓 Validity: {esc(p.get('validity') or '—')}\n"
         f"🛍 Category: {esc(cat)}\n📦 Max qty: {p.get('max_qty', 99)}\n"
         f"🚀 Delivery: {p['delivery_type'].upper()}\n📊 Stock: {len(p['data'])}\n"
         f"📎 Files: {len(p.get('file_ids', []))}\n"
         + (f"🔥 Flash: {money(flash['sale_price'])} till {when(flash['ends_at'])}\n" if sale else "")
         + ("🚫 Hidden" if p.get("hidden") else "🟢 Visible"),
         kb([edit("📝 Name", "name"), edit("💵 Price", "price")],
            [edit("✉️ Description", "desc"), edit("🗓 Validity", "validity")],
            [edit("📦 Max Qty", "max_qty"), edit("✨ Emoji Logo", "emoji_id")],
            [btn("🛍 Category", "A:pcat:" + pid), btn("🔄 Auto/Manual", "A:ptype:" + pid)],
            [btn("➕ Upload Stock (.txt)", "A:in:stock:" + pid, "success")],
            [btn("🔥 Photo / Video", "A:in:pphoto:" + pid),
             btn("📣 Announce", "A:ann:" + pid, "success")],
            [btn("🔍 Download Stock", "A:pdl:" + pid), btn("🗑 Clear Stock", "A:sure:pclear:" + pid, "danger")],
            [btn("📎 Add File", "A:in:pfile:" + pid, "success"),
             btn("🗑 Remove Files", "A:sure:pfclear:" + pid, "danger")],
            [btn("🔥 Stop Flash" if sale else "🔥 Flash Sale",
                 ("A:fstop:" if sale else "A:in:flash:") + pid, "success"),
             btn("✅ Show" if p.get("hidden") else "🚫 Hide", "A:phide:" + pid)],
            [btn("🗑 Delete Product", "A:sure:pdel:" + pid, "danger")],
            back("A:prods")))


def admin_cats(chat, mid):
    rows = [[btn(c["name"], f"A:in:catname:{k}", "primary", eid=c.get("emoji_id")),
             btn("✨ Logo", f"A:in:catemoji:{k}", "success"),
             btn("🗑 Delete", "A:sure:cdel:" + k, "danger")] for k, c in db["categories"].items()]
    show(chat, mid, "🛍 <b>𝗖𝗔𝗧𝗘𝗚𝗢𝗥𝗜𝗘𝗦</b>\n📌 নাম চাপলে rename হবে",
         kb([btn("➕ Add Category", "A:in:newcat", "success")], *rows, back("A:home")))


def admin_users(chat, mid, page, mode="all"):
    banned = set(map(str, db["banned_users"]))
    ids = list(db["users"])
    if mode == "ban":
        ids = [k for k in ids if k in banned]
    ids.sort(key=lambda k: -(user(k)["total_spent"] if mode == "top" else user(k)["joined"]))
    page = max(0, min(page, max(0, len(ids) - 1) // 8))
    rows = [[btn(f"{'🚫' if k in banned else '👤'} {user(k)['name'] or k} • {money(user(k)['balance'])}",
                 "A:user:" + k, "danger" if k in banned else "primary")] for k in ids[page * 8:page * 8 + 8]]
    nav = ([btn("⬅️ Prev", f"A:users:{page - 1}:{mode}")] if page else []) + \
          ([btn("➡️ Next", f"A:users:{page + 1}:{mode}")] if (page + 1) * 8 < len(ids) else [])
    total = sum(u.get("balance", 0) for u in db["users"].values())
    today = time.time() - 86400
    show(chat, mid, card("👤 <b>𝗨𝗦𝗘𝗥 𝗠𝗔𝗡𝗔𝗚𝗘𝗠𝗘𝗡𝗧</b>", f"📊 মোট user: <b>{len(db['users'])}</b>",
                         f"🆕 শেষ ২৪ ঘণ্টায়: {sum(u.get('joined', 0) > today for u in db['users'].values())}",
                         f"🚫 Banned: {len(banned)}", f"💰 মোট balance: {money(total)}"),
         kb([btn("📎 All Users TXT", "A:export", "success"), btn("🔍 Find User", "A:in:find")],
            [btn("👑 Top Spenders", "A:users:0:top"), btn("🚫 Banned List", "A:users:0:ban", "danger")],
            [btn("👤 All List", "A:users:0:all"), btn("🎁 Gift All", "A:in:giftall", "success")],
            *rows, nav, back("A:home")))


def user_report(uid, full=False):
    u = user(uid)
    orders = [(k, o) for k, o in db["orders"].items() if str(o["user_id"]) == uid]
    deps = [r for r in db["topup_requests"].values() if str(r["user_id"]) == uid]
    out = ["═" * 40, f"ID          : {uid}", f"Name        : {u['name']}",
           f"Username    : @{u['username']}" if u["username"] else "Username    : -",
           f"Status      : {'BANNED' if uid in map(str, db['banned_users']) else 'Active'}",
           f"Ban reason  : {u.get('ban_reason') or '-'}", f"Balance     : {money(u['balance'])}",
           f"Total spent : {money(u['total_spent'])}", f"Points      : {u['points']}",
           f"Refers      : {u['refers']}", f"Referred by : {u['referred_by'] or '-'}",
           f"Joined      : {when(u['joined'])}", f"Orders      : {len(orders)}",
           f"Deposited   : {money(sum(r.get('credit', r['amount']) for r in deps if r['status'] == 'approved'))}"]
    out.append("-- Orders --")
    for oid, o in sorted(orders, key=lambda x: x[1]["time"]):
        out.append(f"{when(o['time'])} | {oid} | {o['prod_name']} x{o.get('qty', 1)} | {money(o['price'])} | {o['status']}")
        if full and o.get("delivery"):
            out.append(str(o["delivery"]))
    out.append("-- Deposits --")
    out += [f"{when(r.get('time', 0))} | {r.get('method', '')} | {money(r.get('credit', r['amount']))} | "
            f"{r.get('txn_num') or r.get('trxid') or r.get('invoice_id', '')} | {r['status']}" for r in deps]
    out.append("-- Balance history --")
    out += [f"{when(t)} | {d:+} | {why}" for t, d, why in u.get("log", [])]
    return "\n".join(out)


def admin_user(chat, mid, uid):
    if uid not in db["users"]:
        return show(chat, mid, "❌ User পাওয়া যায়নি।", kb(back("A:users:0")))
    u = user(uid)
    banned = uid in map(str, db["banned_users"])
    show(chat, mid, card(f"👤 <b>{esc(u['name'] or '—')}</b>", f"📝 @{esc(u['username'] or '—')}",
                         f"🆔 <code>{uid}</code>", f"💰 Balance: <b>{money(u['balance'])}</b>",
                         f"📈 Spent: {money(u['total_spent'])}", f"⭐ Points: {u['points']}",
                         f"🎁 Refers: {u['refers']}", f"🗓 Joined: {when(u['joined'])}",
                         f"🚫 Banned — {esc(u.get('ban_reason') or '')}" if banned else "🟢 Active"), kb(
        [btn("➕ Add Balance", f"A:in:bal:add:{uid}", "success"),
         btn("💸 Cut Balance", f"A:in:bal:cut:{uid}", "danger")],
        [btn("📝 Set Balance", f"A:in:bal:set:{uid}"), btn("⭐ Set Points", f"A:in:points:{uid}")],
        [btn("✅ Unban", "A:ban:" + uid, "success") if banned else btn("🚫 Ban", "A:in:banwhy:" + uid, "danger"),
         btn("✉️ Message", "A:in:msg:" + uid)],
        [btn("📦 Orders", "A:uorders:" + uid), btn("📎 Full Report TXT", "A:ureport:" + uid, "success")],
        back("A:users:0")))


def set_ban(uid, banned, reason=""):
    if int(uid) in admins():
        return
    with LOCK:
        others = [str(x) for x in db["banned_users"] if str(x) != uid]
        db["banned_users"] = others + [uid] if banned else others
        user(uid)["ban_reason"] = reason if banned else ""
        save_db()
    send(int(uid), card("🚫 <b>আপনাকে ban করা হয়েছে</b>", f"📝 কারণ: {esc(reason or '—')}") if banned
         else "✅ <b>আপনার account আবার চালু হয়েছে।</b>")


def order_admin_kb(oid):
    return kb([btn("✅ Deliver", "A:in:deliver:" + oid, "success"),
               btn("💸 Refund", "A:sure:refund:" + oid, "danger")])


def admin_order(chat, mid, oid):
    o = db["orders"].get(oid)
    if not o:
        return show(chat, mid, "❌ Order পাওয়া যায়নি।", kb(back("A:orders")))
    rows = order_admin_kb(oid)["inline_keyboard"] if o["status"] == "processing" else []
    show(chat, mid, order_text(oid, o) + f"\n👤 <code>{o['user_id']}</code>", kb(*rows, back("A:orders")))


def admin_pay(chat, mid):
    pv = S()["payvora"]
    flag = lambda on: ("🟢", "ON", "success") if on else ("🔴", "OFF", "danger")
    a, m = flag(pv["enabled"]), flag(S()["manual_deposit"])
    rows = [[btn(f"{flag(v['enabled'])[0]} {v['name']}", "A:pm:" + k, flag(v["enabled"])[2])]
            for k, v in S()["payment_methods"].items()]
    show(chat, mid, f"💳 <b>𝗣𝗔𝗬𝗠𝗘𝗡𝗧 𝗦𝗘𝗧𝗧𝗜𝗡𝗚𝗦</b>\n━━━━━━━━━━━━━━\n🔑 API Key: {'✅' if pv['api_key'] else '❌'}\n"
                    f"🔗 Callback: {esc(pv['callback_url'] or '—')}\n💵 Auto minimum: {money(pv['min_topup'])}", kb(
        [btn(f"{a[0]} Auto Deposit: {a[1]}", "A:tog:auto", a[2])],
        [btn(f"{m[0]} Manual Deposit: {m[1]}", "A:tog:manual", m[2])],
        [btn("🔑 API Key", "A:in:pv:api_key"), btn("🔗 Callback", "A:in:pv:callback_url"),
         btn("💵 Minimum", "A:in:pv:min_topup")],
        [btn("🟡 Binance Pay Settings", "A:bn", "success")],
        *rows, [btn("➕ Add Method", "A:in:newpm", "success")], back("A:home")))


def admin_method(chat, mid, key):
    m = S()["payment_methods"].get(key)
    if not m:
        return admin_pay(chat, mid)
    edit = lambda label, f: btn(label, f"A:in:pm:{f}:{key}")
    show(chat, mid, f"💳 <b>{esc(m['name'])}</b>\n📌 Number: <code>{esc(m['number'] or '—')}</code>\n"
                    f"💵 Minimum: {m['min_topup']}\n💱 Rate: 1 = {money(m['rate'])}\n"
                    f"📝 Note: {esc(m['note'] or '—')}\n{'🟢 ON' if m['enabled'] else '🔴 OFF'}", kb(
        [edit("📝 Name", "name"), edit("📌 Number", "number")],
        [edit("💵 Minimum", "min_topup"), edit("💱 Rate", "rate")],
        [edit("✉️ Note", "note")],
        [btn("🔄 ON / OFF", "A:pmtog:" + key, "success"), btn("🗑 Remove", "A:sure:pmdel:" + key, "danger")],
        back("A:pay")))


SETTING_NAMES = {
    "bot_name": "📝 Bot Name", "welcome": "👋 Welcome Text", "buy_label": "🛒 Buy Button Name",
    "currency": "💱 Currency", "support_link": "💬 Support Link", "footer": "🎉 Delivery Footer",
    "refer_reward": "🎁 Refer Reward", "low_stock_threshold": "⚠️ Low Stock Alert", "txt_from_qty": "📎 TXT File From Qty",
    "points_ratio": "⭐ Spend per Point", "points_per_redeem": "⭐ Points per 1 Money",
    "join_force_channel": "📣 Join Channel (@name)", "join_force_link": "🔗 Join Link"}
NUMBERS = {"txt_from_qty", "refer_reward", "low_stock_threshold", "points_ratio", "points_per_redeem",
           "min_topup", "rate", "price", "max_qty"}


def admin_settings(chat, mid):
    on = S()["join_force_enabled"]
    show(chat, mid, "⚙️ <b>𝗦𝗘𝗧𝗧𝗜𝗡𝗚𝗦</b>", kb(
        *grid([btn(v, "A:in:set:" + k) for k, v in SETTING_NAMES.items()]),
        [btn("⭐ VIP", "A:in:vip:vip"), btn("👑 VVIP", "A:in:vip:vvip")],
        [btn(f"{'🟢' if on else '🔴'} Join Force: {'ON' if on else 'OFF'}", "A:tog:join",
             "success" if on else "danger")],
        [btn(f"{'🟢' if S()['auto_announce'] else '🔴'} Auto Announce: {'ON' if S()['auto_announce'] else 'OFF'}",
             "A:tog:announce", "success" if S()["auto_announce"] else "danger")], back("A:home")))


def ex(title, sample, note=""):
    return (f"📝 <b>{title}</b>\n━━━━━━━━━━━━━━━━\n📌 Example:\n<code>{sample}</code>"
            + (f"\n\n{note}" if note else ""))


PROMPTS = {
    "newprod": ex("Product-এর নাম লিখুন", "Premium VPN 30 Days"),
    "newprice": ex("দাম লিখুন", "120", "শুধু সংখ্যা"),
    "newdesc": ex("Description লিখুন", "⚡ High Speed\n🛡 Private ও Secure\n📱 1 Device"),
    "newphoto": ex("Photo বা Video পাঠান", "Gallery থেকে একটি product banner"),
    "pphoto": ex("Photo বা Video পাঠান", "Product banner", "মুছতে - লিখুন"),
    "newcat": ex("Category-র নাম লিখুন", "🛡 VPN"),
    "catname": ex("নতুন নাম লিখুন", "🌐 Proxy"),
    "catemoji": ex("একটি Premium Emoji পাঠান", "💎"),
    "stock": ex("Stock দিন (.txt file বা text)", "user1@mail.com:pass123\nuser2@mail.com:pass456",
                "কয়েক line-এর item হলে মাঝে --- দিন"),
    "pfile": ex("File বা Photo পাঠান", "setup_guide.pdf"),
    "flash": ex("Sale দাম ও কত ঘণ্টা", "40 6", "মানে ৪০ দামে ৬ ঘণ্টা"),
    "bcpart": ex("Broadcast content পাঠান", "🔥 আজকের special offer!", "Text, photo, video, voice বা file"),
    "bclink": ex("Link button লিখুন", "Join Channel | https://t.me/yourchannel", "প্রতি line-এ একটি"),
    "find": ex("User ID, username বা নাম", "@rahim"),
    "msg": ex("User-কে message দিন", "আপনার order ready!"),
    "deliver": ex("Delivery দিন", "Email: a@mail.com\nPassword: 12345", "File বা photo-ও দেওয়া যায়"),
    "newpm": ex("Payment method দিন", "বিকাশ | 017XXXXXXXX | 20", "নাম | number | minimum"),
    "cpcode": ex("Coupon code লিখুন", "SAVE10"),
    "points": ex("নতুন point সংখ্যা", "150"),
    "banwhy": ex("Ban-এর কারণ", "Fake Transaction ID", "কারণ না দিলে - লিখুন"),
    "giftall": ex("প্রত্যেককে কত দেবেন", "10"),
    "addadmin": ex("Admin-এর Telegram ID", "123456789"),
    "restore": ex("Backup .json file দিন", "backup_20261225_1200.json"),
}
EXAMPLES = {
    "name": "Premium VPN", "price": "120", "desc": "⚡ High Speed, 1 Device", "validity": "30 Days",
    "max_qty": "10", "emoji_id": "💎 (premium emoji)", "bot_name": "NJ PROXY HUB",
    "welcome": "✨ Premium Proxy ও VPN Store ✨", "buy_label": "🛒 Buy Now", "currency": "TK",
    "support_link": "https://t.me/YourUsername", "footer": "ধন্যবাদ! আবার আসবেন।", "refer_reward": "5",
    "low_stock_threshold": "5", "txt_from_qty": "5", "points_ratio": "10", "points_per_redeem": "100",
    "join_force_channel": "@YourChannel", "join_force_link": "https://t.me/YourChannel",
    "api_key": "আপনার Payvora API Key", "callback_url": "https://yourdomain.com/callback",
    "min_topup": "20", "number": "017XXXXXXXX", "rate": "1", "note": "শুধু Send Money করুন",
}


def prompt_for(kind, args):
    if kind in ("edit", "set", "pm", "pv"):
        note = "খালি করতে - লিখুন"
        if args[0] == "join_force_channel":
            note = "Bot-কে channel-এর admin করুন। Private হলে একটি post forward করুন।"
        return ex("নতুন value দিন", EXAMPLES[args[0]], note)
    if kind == "bn":
        return ex(*{"uid": ("Binance UID দিন", "1018704761"), "rate": ("1 USDT = কত BDT", "130"),
                    "min_usdt": ("Minimum deposit (USDT)", "1"),
                    "api_key": ("API Key দিন", "আপনার নতুন API Key", "Save হলে message টা মুছে যাবে"),
                    "secret": ("Secret Key দিন", "আপনার নতুন Secret Key", "Save হলে message টা মুছে যাবে")}[args[0]])
    if kind == "bal":
        return ex("Amount লিখুন", "100")
    if kind == "vip":
        return ex("Minimum খরচ ও discount %", "500 5" if args[0] == "vip" else "2000 10")
    return PROMPTS[kind]


def pick_emoji(msg):
    for e in msg.get("entities", []):
        if e["type"] == "custom_emoji":
            return e["custom_emoji_id"]
    t = msg.get("text", "").strip()
    return t if t.isdigit() and len(t) > 14 else EMOJI.get(norm(t))


def number(text, allow_zero=True):
    v = float(text)
    if not (0 <= v < 1e9) or (not allow_zero and v == 0):
        raise ValueError
    return int(v) if v == int(v) else round(v, 2)


def parse_stock(raw):
    if re.search(r"(?m)^\s*-{3,}\s*$", raw):
        parts = re.split(r"(?m)^\s*-{3,}\s*$", raw)
    else:
        parts = raw.splitlines()
    return [x.strip() for x in parts if x.strip() and not x.strip().startswith("#")]


def admin_input(chat, msg, kind, args):
    """Handle what an admin typed/uploaded. ValueError keeps the question open."""
    text = msg.get("text", "").strip()
    done = lambda: (clear_state(chat), send(chat, "✅ <b>Saved!</b>", main_menu(chat)))
    doc = msg.get("document")
    if kind in ("newprod", "newcat", "catname", "edit", "set", "find", "newpm") and not text \
            and not (kind == "edit" and args[0] == "emoji_id"):
        raise ValueError
    if kind == "newprod":
        set_state(chat, "A_newprice", name=text[:100])
        send(chat, PROMPTS["newprice"], kb([btn("❌ Cancel", "cancel:A:prods", "danger")]))
    elif kind == "newprice":
        set_state(chat, "A_newdesc", name=args["name"], price=number(text))
        send(chat, PROMPTS["newdesc"], skip_kb())
    elif kind == "newdesc":
        if not text:
            raise ValueError
        ask_photo(chat, dict(args, desc=text[:700]))
    elif kind == "newphoto":
        media = pick_media(msg)
        if not media:
            raise ValueError
        create_product(chat, dict(args, photo=media))
    elif kind == "pphoto":
        media = None if text == "-" else pick_media(msg)
        if text != "-" and not media:
            raise ValueError
        db["products"][args[0]]["photo"] = media
        clear_state(chat)
        admin_product(chat, None, args[0])
    elif kind == "bcpart":
        draft = bc_draft(chat)
        draft["parts"].append(msg["message_id"])
        clear_state(chat)
        bc_panel(chat)
    elif kind == "bclink":
        new = []
        for line in filter(None, (x.strip() for x in text.splitlines())):
            label, link = [x.strip() for x in line.split("|", 1)]
            if link.startswith("t.me/"):
                link = "https://" + link
            if not label or not re.fullmatch(r"https?://[^\s/]+\.[^\s]+", link):
                raise ValueError
            new.append([label[:60], link])
        if not new:
            raise ValueError
        draft = bc_draft(chat)
        draft["links"] = (draft["links"] + new)[:8]
        clear_state(chat)
        bc_panel(chat)
    elif kind == "edit":
        field, pid = args
        p = db["products"][pid]
        if field == "emoji_id":
            value = pick_emoji(msg)
            if not value:
                raise ValueError
        elif field in NUMBERS:
            value = number(text, allow_zero=field != "max_qty")
            if field == "max_qty":
                value = max(1, int(value))
        else:
            value = "" if text == "-" and field != "name" else text[:800]
        p[field] = value
        clear_state(chat)
        admin_product(chat, None, pid)
    elif kind in ("newcat", "catname", "catemoji"):
        with LOCK:
            if kind == "newcat":
                db["categories"][new_id("CAT")] = {"name": text[:50]}
            elif kind == "catname":
                db["categories"][args[0]]["name"] = text[:50]
            else:
                eid = pick_emoji(msg)
                if not eid:
                    raise ValueError
                db["categories"][args[0]]["emoji_id"] = eid
        clear_state(chat)
        admin_cats(chat, None)
    elif kind == "stock":
        if doc:
            raw = download(doc["file_id"]) if doc.get("file_name", "").lower().endswith(".txt") else None
            raw = raw.decode("utf-8-sig") if raw else ""
        else:
            raw = text
        items = parse_stock(raw)
        if not items:
            raise ValueError
        with LOCK:
            db["products"][args[0]]["data"] += items
            db["products"][args[0]]["delivery_type"] = "auto"
        clear_state(chat)
        send(chat, f"✅ {len(items)} টি stock add হয়েছে।")
        admin_product(chat, None, args[0])
    elif kind == "pfile":
        if doc:
            entry = {"file_id": doc["file_id"], "file_type": "document"}
        elif msg.get("photo"):
            entry = {"file_id": msg["photo"][-1]["file_id"], "file_type": "photo"}
        else:
            raise ValueError
        db["products"][args[0]].setdefault("file_ids", []).append(entry)
        clear_state(chat)
        admin_product(chat, None, args[0])
    elif kind == "flash":
        price, hours = text.split()
        db["flash_sales"][args[0]] = {"sale_price": number(price),
                                      "ends_at": int(time.time() + number(hours, False) * 3600)}
        clear_state(chat)
        admin_product(chat, None, args[0])
    elif kind == "find":
        q = text.lstrip("@").lower()
        hits = [k for k, u in db["users"].items()
                if q == k or q in u.get("username", "").lower() or q in u.get("name", "").lower()][:20]
        if not hits:
            raise ValueError
        clear_state(chat)
        send(chat, "🔍 <b>Result</b>", kb(*[[btn(f"👤 {user(k)['name'] or k}", "A:user:" + k)] for k in hits]))
    elif kind == "bal":
        mode, uid = args
        amount = number(text, mode == "set")
        with LOCK:
            if mode == "cut":
                amount = -min(amount, user(uid)["balance"])
            elif mode == "set":
                amount -= user(uid)["balance"]
            bal = add_balance(uid, amount, "Admin " + mode)
        send(int(uid), f"💰 Admin আপনার balance update করেছে।\n💎 Balance: {money(bal)}")
        clear_state(chat)
        admin_user(chat, None, uid)
    elif kind == "points":
        user(args[0])["points"] = int(number(text))
        clear_state(chat)
        admin_user(chat, None, args[0])
    elif kind == "banwhy":
        set_ban(args[0], True, "" if text == "-" else text[:200])
        clear_state(chat)
        admin_user(chat, None, args[0])
    elif kind == "giftall":
        amount = number(text, False)
        clear_state(chat)
        send(chat, card("🎁 <b>𝗚𝗜𝗙𝗧 𝗔𝗟𝗟</b>", f"👤 {len(db['users'])} জন × {money(amount)}",
                        foot="⚠️ Confirm করবেন?"),
             kb([btn("✅ Yes", f"A:gift:{amount}", "success"), btn("❌ No", "A:home", "danger")]))
    elif kind in ("cpcode", "cpvalue", "cpuses"):
        coupon_step(chat, kind, text, args)
    elif kind == "msg":
        res = api("copyMessage", chat_id=int(args[0]), from_chat_id=chat, message_id=msg["message_id"])
        clear_state(chat)
        send(chat, "✅ পাঠানো হয়েছে" if res.get("ok") else "❌ পাঠানো যায়নি", main_menu(chat))
    elif kind == "deliver":
        deliver_manual(chat, msg, args[0])
    elif kind == "newpm":
        name, num, minimum = [x.strip() for x in text.split("|")]
        S()["payment_methods"][new_id("PM")] = {"name": name[:30], "number": num, "note": "",
                                                "min_topup": number(minimum), "rate": 1, "enabled": True}
        done()
    elif kind == "set" and args[0] == "join_force_channel" and text != "-":
        origin = msg.get("forward_from_chat") or msg.get("forward_origin", {}).get("chat") or {}
        ref = str(origin.get("id") or "") or channel_ref(text)
        problem = check_channel(ref)
        if problem:
            send(chat, "❌ " + problem)
            raise ValueError
        S()["join_force_channel"] = ref
        if ref.startswith("-100") and not S()["join_force_link"]:
            send(chat, "📌 Private channel: এখন <b>Join Link</b>-ও দিন।")
        done()
    elif kind in ("pm", "pv", "set"):
        field = args[0]
        if field in NUMBERS:
            value = number(text, allow_zero=field != "rate")
        else:
            value = "" if text == "-" else text[:800]
        if field in ("callback_url", "support_link", "join_force_link") and value \
                and not value.startswith("https://"):
            raise ValueError
        if field in ("buy_label", "bot_name", "currency", "name") and (not value or value in MENU.values()):
            raise ValueError
        target = S()["payvora"] if kind == "pv" else S()["payment_methods"][args[1]] if kind == "pm" else S()
        target[field] = value
        done()
    elif kind == "bn":
        field = args[0]
        if field in ("api_key", "secret"):
            api("deleteMessage", chat_id=chat, message_id=msg["message_id"])
            if chat != OWNER_ID or not re.fullmatch(r"[A-Za-z0-9]{30,100}", text):
                raise ValueError
            value = text
        elif field == "uid":
            if not re.fullmatch(r"\d{5,15}", text):
                raise ValueError
            value = text
        else:
            value = number(text, False)
        S()["binance"][field] = value
        bn_cache["at"] = 0
        clear_state(chat)
        send(chat, "✅ <b>Saved!</b>", main_menu(chat))
        admin_binance(chat)
    elif kind == "vip":
        spent, disc = text.split()
        if number(disc) > 100:
            raise ValueError
        S()["vip_tiers"][args[0]].update(min_spent=number(spent), discount=number(disc))
        done()
    elif kind == "addadmin" and chat == OWNER_ID:
        S()["admins"] = list(dict.fromkeys(admins() + [int(text)]))
        done()
    elif kind == "restore":
        raw = download(doc["file_id"]) if doc else None
        data = json.loads(raw.decode("utf-8-sig")) if raw else None
        if not isinstance(data, dict) or not all(isinstance(data.get(k), dict)
                                                 for k in ("settings", "users", "products", "orders")):
            raise ValueError
        with LOCK:
            send_file(chat, "before_restore.json", safe_dump(), "🛡 আগের data")
            old = dict(S()["binance"])
            db.clear()
            db.update(data)
            migrate()
            new = S()["binance"]
            for k in ("api_key", "secret"):
                new[k] = new[k] or old[k]
        load_emoji()
        send(chat, "✅ Restore সফল হয়েছে!", main_menu(chat))
    save_db()


def coupon_step(chat, kind, text, args):
    if kind == "cpcode":
        code = text.upper()
        if not re.fullmatch(r"[A-Z0-9_\-]{3,20}", code):
            raise ValueError
        set_state(chat, "A_cptype", code=code)
        send(chat, card(f"🎁 <b>{code}</b>", "2️⃣ ছাড়ের ধরন বেছে নিন"),
             kb([btn("📊 Percent %", "A:cptype:percent", "success"), btn("💵 Flat Amount", "A:cptype:flat")],
                [btn("❌ Cancel", "cancel:A:home", "danger")]))
    elif kind == "cpvalue":
        code, ctype = args
        value = number(text, False)
        if ctype == "percent" and value > 100:
            raise ValueError
        set_state(chat, "A_cpuses", args=[code, ctype, value])
        send(chat, ex("মোট কতবার ব্যবহার হবে", "50"))
    else:
        code, ctype, value = args
        uses = int(number(text, False))
        if uses < 1:
            raise ValueError
        db["coupons"][code] = {"type": ctype, "value": value, "uses_left": uses, "active": True}
        clear_state(chat)
        coupon_view(chat, None, code)


def coupon_view(chat, mid, code):
    c = db["coupons"].get(code)
    if not c:
        return coupon_list(chat, mid)
    on = c.get("active", True)
    show(chat, mid, card("🎁 <b>𝗖𝗢𝗨𝗣𝗢𝗡</b>", f"🔖 Code: <code>{esc(code)}</code>",
                         f"💸 ছাড়: <b>{c['value']}{'%' if c['type'] == 'percent' else ' ' + S()['currency']}</b>",
                         f"📊 বাকি ব্যবহার: {c['uses_left']}", "🟢 Active" if on else "🔴 Off"),
         kb([btn("🔴 Turn Off" if on else "🟢 Turn On", "A:cptog:" + code, "primary" if on else "success"),
             btn("🗑 Delete", "A:sure:cpdel:" + code, "danger")], back("A:coupons")))


def coupon_list(chat, mid):
    rows = [[btn(f"{'🟢' if c.get('active', True) else '🔴'} {k} • {c['uses_left']} left", "A:cp:" + k)]
            for k, c in db["coupons"].items()]
    show(chat, mid, card("🎁 <b>𝗖𝗢𝗨𝗣𝗢𝗡𝗦</b>", f"📊 মোট: {len(rows)}", "📌 Edit করতে coupon চাপুন"),
         kb([btn("➕ Add Coupon", "A:in:cpcode", "success"), btn("❓ Guide", "A:guide:coupon")],
            *rows, back("A:home")))


def deliver_manual(chat, msg, oid):
    with LOCK:
        o = db["orders"].get(oid)
        if not o or o["status"] != "processing":
            clear_state(chat)
            return send(chat, "⚠️ এই order আর pending নেই।", main_menu(chat))
        o["status"] = "delivering"
    uid = int(o["user_id"])
    head = f"📝 Order: <code>{oid}</code>\n💎 {esc(o['prod_name'])}"
    if msg.get("text"):
        res = send(uid, f"✅ <b>𝗢𝗥𝗗𝗘𝗥 𝗗𝗘𝗟𝗜𝗩𝗘𝗥𝗘𝗗</b>\n{head}\n🔑 <code>{esc(msg['text'])}</code>\n"
                        f"🎉 {esc(S()['footer'])}")
    else:
        send(uid, f"✅ <b>𝗢𝗥𝗗𝗘𝗥 𝗗𝗘𝗟𝗜𝗩𝗘𝗥𝗘𝗗</b>\n{head}")
        res = api("copyMessage", chat_id=uid, from_chat_id=chat, message_id=msg["message_id"])
    with LOCK:
        o["status"] = "completed" if res.get("ok") else "processing"
        if res.get("ok"):
            o["delivery"] = msg.get("text") or "[File delivered in chat]"
        save_db()
    clear_state(chat)
    if res.get("ok"):
        send_product_files(uid, db["products"].get(o["prod_id"], {}))
    send(chat, "✅ Delivered!" if res.get("ok") else "❌ User-কে পাঠানো যায়নি।", main_menu(chat))


def refund(chat, mid, oid):
    with LOCK:
        o = db["orders"].get(oid)
        if not o or o["status"] != "processing":
            return show(chat, mid, "⚠️ এই order আর pending নেই।", kb(back("A:orders")))
        o["status"] = "refunded"
        u = user(o["user_id"])
        u["total_spent"] = max(0, round(u["total_spent"] - o["price"], 2))
        u["points"] = max(0, u["points"] - o.get("points", 0))
        add_balance(o["user_id"], o["price"], "Refund " + oid)
    send(int(o["user_id"]), f"💸 Order <code>{oid}</code> refund হয়েছে: +{money(o['price'])}")
    admin_order(chat, mid, oid)


def skip_kb():
    return kb([btn("➡️ Skip", "A:skip", "primary"), btn("❌ Cancel", "cancel:A:prods", "danger")])


def pick_media(msg):
    if msg.get("photo"):
        return {"type": "photo", "file_id": msg["photo"][-1]["file_id"]}
    if msg.get("video"):
        return {"type": "video", "file_id": msg["video"]["file_id"]}
    return None


def ask_photo(chat, data):
    set_state(chat, "A_newphoto", **data)
    send(chat, PROMPTS["newphoto"], skip_kb())


def create_product(chat, data):
    pid = new_id("PRD")
    with LOCK:
        db["products"][pid] = {"name": data["name"], "price": data["price"], "desc": data.get("desc", ""),
                               "photo": data.get("photo"), "validity": "", "max_qty": 100,
                               "cat_id": None, "delivery_type": "auto", "data": []}
    clear_state(chat)
    send(chat, "✅ <b>Product add হয়েছে!</b> এখন stock upload করুন।", main_menu(chat))
    admin_product(chat, None, pid)
    if S()["auto_announce"]:
        announce(chat, pid)


def targets():
    banned = set(map(str, db["banned_users"]))
    return [int(u) for u in list(db["users"]) if u not in banned]


def deliver_one(method, payload):
    """Send to one user; wait and retry once if Telegram says slow down."""
    res = call(method, **payload)
    if res.get("error_code") == 429:
        time.sleep(res.get("parameters", {}).get("retry_after", 3) + 1)
        res = call(method, **payload)
    return bool(res.get("ok"))


def mass_send(admin, jobs_for, title):
    users = targets()
    send(admin, f"⏳ <b>{title} শুরু হয়েছে</b> — {len(users)} জন")

    def run():
        ok = 0
        for uid in users:
            try:
                results = []
                for method, payload in jobs_for(uid):
                    results.append(deliver_one(method, payload))
                    time.sleep(0.05)
                ok += all(results)
            except Exception:
                traceback.print_exc()
        send(admin, card(f"📣 <b>{title} শেষ</b>", f"✅ Sent: <b>{ok}</b>",
                         f"❌ Failed: <b>{len(users) - ok}</b>"))

    threading.Thread(target=run, daemon=True).start()


def announce(admin, pid):
    p = db["products"].get(pid)
    if not p or p.get("hidden"):
        return send(admin, "⚠️ Hidden product announce করা যায় না।")
    flash = db["flash_sales"].get(pid, {})
    price = flash["sale_price"] if flash.get("ends_at", 0) > time.time() else p["price"]
    text = card("🆕 <b>𝗡𝗘𝗪 𝗣𝗥𝗢𝗗𝗨𝗖𝗧</b>", f"💎 <b>{esc(p['name'])}</b>",
                f"📝 {esc(p['desc'][:700])}" if p.get("desc") else "",
                f"🗓 Validity: {esc(p['validity'][:60])}" if p.get("validity") else "",
                f"💵 দাম: <b>{money(price)}</b>", foot="🚀 নিচের button চেপে এখনই কিনুন")
    second = [btn("🛍 All Products", "nshop", "primary")]
    if S()["support_link"]:
        second.append(btn("💬 Support", url=S()["support_link"], style="primary"))
    markup = kb([btn("🛒 Buy Now", "np:" + pid, "success")], second)
    media = p.get("photo")
    base = {"parse_mode": "HTML", "reply_markup": markup}
    if media:
        method = "sendPhoto" if media["type"] == "photo" else "sendVideo"
        base.update({media["type"]: media["file_id"], "caption": R(text)})
    else:
        method = "sendMessage"
        base["text"] = R(text)
    mass_send(admin, lambda uid: [(method, dict(base, chat_id=uid))], "Product announcement")


def bc_draft(chat):
    return db["temp"].setdefault(f"bc{chat}", {"parts": [], "links": [], "shop": False})


def bc_markup(draft):
    rows = [[btn(label, url=link, style="primary")] for label, link in draft["links"]]
    if draft["shop"]:
        rows.append([btn("🛒 Shop Now", "nshop", "success")])
    return kb(*rows) if rows else None


def bc_jobs(admin, draft, uid):
    """All parts in order; the buttons go under the last one."""
    jobs = [("copyMessage", {"chat_id": uid, "from_chat_id": admin, "message_id": m})
            for m in draft["parts"]]
    markup = bc_markup(draft)
    if markup and jobs:
        jobs[-1][1]["reply_markup"] = markup
    return jobs


def bc_panel(chat, mid=None):
    d = bc_draft(chat)
    show(chat, mid, card("📣 <b>𝗕𝗥𝗢𝗔𝗗𝗖𝗔𝗦𝗧 𝗦𝗧𝗨𝗗𝗜𝗢</b>", f"📎 Content: <b>{len(d['parts'])}</b>",
                         f"🔗 Link button: <b>{len(d['links'])}</b>",
                         f"🛒 Shop button: <b>{'ON' if d['shop'] else 'OFF'}</b>",
                         f"👤 পাবে: <b>{len(targets())}</b> জন", foot="📌 আগে Preview দেখে তারপর Send করুন"), kb(
        [btn("➕ Add Content", "A:bc:add"), btn("🔗 Add Link", "A:bc:link")],
        [btn(f"🛒 Shop Button: {'ON' if d['shop'] else 'OFF'}", "A:bc:shop",
             "success" if d["shop"] else "primary"), btn("🗑 Clear Links", "A:bc:nolink", "danger")],
        [btn("🔍 Preview", "A:bc:preview")],
        [btn("🚀 Send To All", "A:bc:send", "success")],
        [btn("❌ Discard", "A:bc:drop", "danger")]))


def bc_action(chat, mid, action):
    key = f"bc{chat}"
    if action == "new":
        db["temp"].pop(key, None)
        bc_draft(chat)
        return ask(chat, mid, "A_bcpart", PROMPTS["bcpart"], cancel="A:home", args=[])
    if action == "drop":
        db["temp"].pop(key, None)
        return admin_panel(chat, mid)
    d = db["temp"].get(key)
    if not d:
        return show(chat, mid, "ℹ️ এই draft আর নেই।", kb(back("A:home")))
    if action in ("add", "link"):
        state = "bcpart" if action == "add" else "bclink"
        return ask(chat, mid, "A_" + state, PROMPTS[state], cancel="A:home", args=[])
    if action == "shop":
        d["shop"] = not d["shop"]
    elif action == "nolink":
        d["links"] = []
    elif not d["parts"]:
        return send(chat, "⚠️ আগে content add করুন।")
    elif action == "preview":
        for method, payload in bc_jobs(chat, d, chat):
            call(method, **payload)
        return bc_panel(chat)  # new panel below the preview
    elif action == "send":
        with LOCK:
            d = db["temp"].pop(key, None)  # a double tap cannot send twice
        if d:
            show(chat, mid, "🚀 <b>Broadcast queue হয়েছে</b>")
            mass_send(chat, lambda uid: bc_jobs(chat, d, uid), "Broadcast")
        return
    save_db()
    bc_panel(chat, mid)


def admin_callback(chat, mid, data):
    parts = data.split(":")
    cmd, args = parts[1], parts[2:]
    arg = args[0] if args else ""
    if cmd not in ("in", "cptype", "skip"):
        clear_state(chat)
    simple = {"home": admin_panel, "prods": admin_products, "cats": admin_cats,
              "pay": admin_pay, "settings": admin_settings}
    if cmd in simple:
        simple[cmd](chat, mid)
    elif cmd == "bc":
        bc_action(chat, mid, arg)
    elif cmd == "ann":
        announce(chat, arg)
    elif cmd == "skip":
        state = db["states"].get(str(chat))
        data = dict(db["temp"].get(str(chat), {}))
        if state == "A_newdesc":
            ask_photo(chat, data)
        elif state == "A_newphoto":
            create_product(chat, data)
    elif cmd == "in":
        kind = args[0]
        if kind in ("addadmin", "restore") and chat != OWNER_ID:
            return
        ask(chat, mid, "A_" + kind, prompt_for(kind, args[1:]), cancel="A:home", args=args[1:])
    elif cmd == "prod":
        admin_product(chat, mid, arg)
    elif cmd == "pcat":
        if len(args) == 2:
            db["products"][arg]["cat_id"] = None if args[1] == "none" else args[1]
            save_db()
            return admin_product(chat, mid, arg)
        rows = [[btn(c["name"], f"A:pcat:{arg}:{k}", eid=c.get("emoji_id"))]
                for k, c in db["categories"].items()]
        show(chat, mid, "🛍 Category বেছে নিন:",
             kb(*rows, [btn("❌ No Category", f"A:pcat:{arg}:none", "danger")], back("A:prod:" + arg)))
    elif cmd in ("ptype", "phide"):
        p = db["products"][arg]
        if cmd == "ptype":
            p["delivery_type"] = "manual" if p["delivery_type"] == "auto" else "auto"
        else:
            p["hidden"] = not p.get("hidden")
        save_db()
        admin_product(chat, mid, arg)
    elif cmd == "pdl":
        stock = db["products"][arg]["data"]
        if stock:
            sep = "\n---\n" if any("\n" in x for x in stock) else "\n"
            send_file(chat, "stock.txt", sep.join(stock))
        else:
            send(chat, "❌ Stock খালি।")
    elif cmd == "fstop":
        db["flash_sales"].pop(arg, None)
        save_db()
        admin_product(chat, mid, arg)
    elif cmd == "sure":
        show(chat, mid, "⚠️ <b>আপনি কি নিশ্চিত?</b>",
             kb([btn("✅ Yes", f"A:do:{args[0]}:{args[1]}", "danger"),
                 btn("❌ No", "A:home", "success")]))
    elif cmd == "do":
        action, key = args
        if action == "refund":
            return refund(chat, mid, key)
        with LOCK:
            if action == "pdel":
                db["products"].pop(key, None)
                db["flash_sales"].pop(key, None)
            elif action == "pclear":
                db["products"][key]["data"] = []
            elif action == "pfclear":
                db["products"][key]["file_ids"] = []
            elif action == "cdel":
                db["categories"].pop(key, None)
            elif action == "pmdel":
                S()["payment_methods"].pop(key, None)
            elif action == "cpdel":
                db["coupons"].pop(key, None)
            elif action == "admdel" and chat == OWNER_ID:
                S()["admins"] = [a for a in S()["admins"] if str(a) != key]
            save_db()
        if action in ("pclear", "pfclear"):
            admin_product(chat, mid, key)
        else:
            {"pdel": admin_products, "cdel": admin_cats, "pmdel": admin_pay}.get(action, admin_panel)(chat, mid)
    elif cmd == "orders":
        pend = [(k, o) for k, o in db["orders"].items() if o["status"] == "processing"]
        rows = [[btn(f"⏳ {o['prod_name']} • {k}", "A:order:" + k)] for k, o in pend[:40]]
        show(chat, mid, f"⏳ <b>Pending orders: {len(pend)}</b>", kb(*rows, back("A:home")))
    elif cmd == "order":
        admin_order(chat, mid, arg)
    elif cmd == "deps":
        pend = [(k, r) for k, r in db["topup_requests"].items()
                if r["status"] == "pending" and r.get("method") != "payvora"]
        rows = [[btn(f"💵 {money(r.get('credit', r['amount']))} • {r.get('txn_num', '')}", "A:dep:" + k)]
                for k, r in pend[:40]]
        show(chat, mid, f"💵 <b>Pending deposits: {len(pend)}</b>", kb(*rows, back("A:home")))
    elif cmd == "dep":
        r = db["topup_requests"].get(arg)
        if not r:
            return admin_panel(chat, mid)
        r.setdefault("credit", r["amount"])
        show(chat, mid, deposit_text(r), review_kb(arg))
    elif cmd in ("approve", "reject"):
        manual_review(chat, mid, arg, cmd == "approve")
    elif cmd == "users":
        admin_users(chat, mid, int(arg), args[1] if len(args) > 1 else "all")
    elif cmd == "user":
        admin_user(chat, mid, arg)
    elif cmd == "uorders":
        orders_view(chat, mid, uid=arg, back_cb="A:user:" + arg)
    elif cmd == "ban":
        set_ban(arg, False)
        admin_user(chat, mid, arg)
    elif cmd == "export":
        head = (f"{S()['bot_name']} — ALL USERS\nGenerated: {when(time.time())}\nTotal: {len(db['users'])}\n"
                f"Total balance: {money(sum(u.get('balance', 0) for u in db['users'].values()))}\n")
        send_file(chat, "all_users.txt", head + "\n".join(user_report(k) for k in list(db["users"])),
                  "📎 <b>সব user-এর পূর্ণ details</b>")
    elif cmd == "bn":
        admin_binance(chat, mid)
    elif cmd == "bntog":
        c = S()["binance"]
        if not c["enabled"] and not bn_ready():
            send(chat, "⚠️ আগে UID, API Key ও Secret Key দিন।")
        else:
            c["enabled"] = not c["enabled"]
            if c["enabled"] and not c["since"]:
                c["since"] = int(time.time())  # older payments can't be claimed
            save_db()
        admin_binance(chat, mid)
    elif cmd == "bntest" and chat == OWNER_ID:
        if not bn_ready():
            send(chat, "⚠️ আগে UID, API Key ও Secret Key দিন।")
        else:
            data, error = bn_history(fresh=True)
            send(chat, f"❌ <b>API Error:</b> {esc(error[:200])}" if error
                 else f"✅ <b>API কাজ করছে!</b> শেষ ২৪ ঘণ্টায় {len(data)} টি lenden")
    elif cmd == "bnclear" and chat == OWNER_ID:
        S()["binance"].update(api_key="", secret="", enabled=False)
        save_db()
        admin_binance(chat, mid)
    elif cmd == "pm":
        admin_method(chat, mid, arg)
    elif cmd == "pmtog":
        m = S()["payment_methods"][arg]
        m["enabled"] = not m["enabled"]
        save_db()
        admin_method(chat, mid, arg)
    elif cmd == "tog":
        s = S()
        if arg == "auto":
            pv = s["payvora"]
            if not pv["enabled"] and not (pv["api_key"] and pv["callback_url"]):
                send(chat, "⚠️ আগে API Key ও Callback URL দিন।")
            else:
                pv["enabled"] = not pv["enabled"]
            admin_pay(chat, mid)
        elif arg == "manual":
            s["manual_deposit"] = not s["manual_deposit"]
            admin_pay(chat, mid)
        elif arg == "announce":
            s["auto_announce"] = not s["auto_announce"]
            admin_settings(chat, mid)
        else:
            problem = ""
            if not s["join_force_enabled"]:
                problem = check_channel(channel_ref(s["join_force_channel"]))
                if not problem and not join_url():
                    problem = "Private channel-এর জন্য আগে Join Link দিন।"
            if problem:
                send(chat, "⚠️ " + problem)
            else:
                s["join_force_enabled"] = not s["join_force_enabled"]
            admin_settings(chat, mid)
        save_db()
    elif cmd == "coupons":
        coupon_list(chat, mid)
    elif cmd == "cp":
        coupon_view(chat, mid, arg)
    elif cmd == "cptog" and arg in db["coupons"]:
        db["coupons"][arg]["active"] = not db["coupons"][arg].get("active", True)
        save_db()
        coupon_view(chat, mid, arg)
    elif cmd == "cptype":
        code = db["temp"].get(str(chat), {}).get("code")
        if code:
            ask(chat, mid, "A_cpvalue", ex("কত ছাড় দেবেন", "10", "শুধু সংখ্যা"), cancel="A:home", args=[code, arg])
        else:
            coupon_list(chat, mid)
    elif cmd == "guide":
        guide_view(chat, mid, arg)
    elif cmd == "ureport" and arg in db["users"]:
        send_file(chat, f"user_{arg}.txt", user_report(arg, True), "📎 <b>Full user report</b>")
    elif cmd == "gift":
        with LOCK:
            key = f"gift{chat}"
            if db["temp"].get(key) == mid:
                return
            db["temp"][key] = mid
        ids = [k for k in db["users"] if k not in map(str, db["banned_users"])]
        for k in ids:
            add_balance(k, float(arg), "Gift")
        show(chat, mid, f"🎁 <b>{len(ids)} জনকে {money(arg)} দেওয়া হয়েছে।</b>", kb(back("A:users:0")))
        threading.Thread(target=lambda: [(send(int(k), f"🎁 <b>Gift!</b> আপনার balance-এ +{money(arg)}"),
                                          time.sleep(0.05)) for k in ids], daemon=True).start()
    elif cmd == "report":
        done = [o for o in db["orders"].values() if o["status"] == "completed"]
        top = {}
        for o in done:
            top[o["prod_name"]] = top.get(o["prod_name"], 0) + o.get("qty", 1)
        lines = []
        for label, secs in (("Today", None), ("7 days", 7), ("30 days", 30), ("All time", 0)):
            if secs is None:
                since = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
            else:
                since = time.time() - secs * 86400 if secs else 0
            chosen = [o for o in done if o["time"] >= since]
            lines.append(f"🗓 {label}: {len(chosen)} orders • {money(sum(o['price'] for o in chosen))}")
        best = "\n".join(f"🔥 {esc(k)} — {v}" for k, v in sorted(top.items(), key=lambda x: -x[1])[:5])
        show(chat, mid, "📊 <b>𝗦𝗔𝗟𝗘𝗦 𝗥𝗘𝗣𝗢𝗥𝗧</b>\n" + "\n".join(lines) + "\n\n" + best, kb(back("A:home")))
    elif cmd == "admins":
        rows = [[btn(f"🗑 {a}", f"A:sure:admdel:{a}", "danger")] for a in admins() if a != OWNER_ID]
        if chat != OWNER_ID:
            rows = []
        else:
            rows.insert(0, [btn("➕ Add Admin", "A:in:addadmin", "success")])
        show(chat, mid, f"🛡 <b>Admins</b>\n👑 Owner: <code>{OWNER_ID}</code>\n" +
             "\n".join(f"👤 <code>{a}</code>" for a in admins()[1:]), kb(*rows, back("A:home")))
    elif cmd == "backup" and chat == OWNER_ID:
        send_file(chat, f"backup_{datetime.now():%Y%m%d_%H%M}.json",
                  safe_dump(indent=1), "✅ Complete backup (গোপন রাখুন)")
        show(chat, mid, "⬇️ Backup পাঠানো হয়েছে।",
             kb([btn("🔄 Restore Backup", "A:in:restore", "danger")], back("A:home")))


# ═════════════════════════ HANDLERS ═══════════════════════
def deposit_text(r):
    u = user(r["user_id"])
    return (f"💵 <b>Manual Deposit</b>\n👤 {esc(u['name'])} (<code>{r['user_id']}</code>)\n"
            f"💳 {esc(r.get('method_name', r.get('method', '')))}\n💰 Sent: {r['amount']}\n"
            f"✅ Credit: {money(r['credit'])}\n🔖 TrxID: <code>{esc(r.get('txn_num', ''))}</code>")


def review_kb(rid):
    return kb([btn("✅ Approve", "A:approve:" + rid, "success"),
               btn("❌ Reject", "A:reject:" + rid, "danger")], back("A:deps"))


def user_input(chat, msg, state, data):
    text = msg.get("text", "").strip()
    cancel = kb([btn("❌ Cancel", "cancel:close", "danger")])
    if state == "search":
        clear_state(chat)
        hits = [product_button(chat, k, p) for k, p in visible().items()
                if text and text.lower() in p["name"].lower()][:20]
        send(chat, "🔍 <b>Result</b>" if hits else "❌ কিছু পাওয়া যায়নি।", kb(*hits) if hits else None)
    elif state == "custom_qty":
        if not text.isdecimal() or int(text) < 1:
            return send(chat, "❌ শুধু সংখ্যা লিখুন।", cancel)
        clear_state(chat)
        product_view(chat, None, data["pid"], int(text))
    elif state == "coupon":
        code = text.upper()
        c = db["coupons"].get(code)
        clear_state(chat)
        if c and c.get("active", True) and c.get("uses_left", 0) > 0:
            db["temp"][f"c{chat}"] = code
            save_db()
        else:
            send(chat, "❌ Coupon সঠিক নয়।")
        product_view(chat, None, data["pid"])
    elif state == "bn_id":
        if not bn_on():
            clear_state(chat)
            return send(chat, "❌ এই method এখন বন্ধ।", main_menu(chat))
        if not re.fullmatch(r"[A-Za-z0-9_]{8,64}", text):
            return send(chat, "❌ সঠিক Order ID পাঠান।", cancel)
        if time.time() - bn_last_try.get(chat, 0) < 15:
            return send(chat, "⏳ ১৫ সেকেন্ড পর আবার পাঠান।", cancel)
        bn_last_try[chat] = time.time()
        ok, reply = bn_verify(chat, text)
        if ok:
            clear_state(chat)
        send(chat, reply, main_menu(chat) if ok else cancel)
    elif state == "auto_amount":
        try:
            amount = number(text, False)
            assert amount >= S()["payvora"]["min_topup"] and auto_on()
        except (ValueError, AssertionError):
            return send(chat, f"❌ Minimum {money(S()['payvora']['min_topup'])}, শুধু number লিখুন।", cancel)
        start_auto(chat, amount)
    elif state in ("man_amount", "man_trx"):
        m = S()["payment_methods"].get(data["method"])
        if not m or not m["enabled"] or not S()["manual_deposit"]:
            clear_state(chat)
            return send(chat, "❌ এই method এখন বন্ধ।", main_menu(chat))
        if state == "man_amount":
            try:
                amount = number(text, False)
                assert amount >= m["min_topup"]
            except (ValueError, AssertionError):
                return send(chat, f"❌ Minimum {m['min_topup']}, শুধু number লিখুন।", cancel)
            set_state(chat, "man_trx", method=data["method"], amount=amount)
            return send(chat, card(f"💵 <b>{esc(m['name'])} — MANUAL PAY</b>",
                                   f"📌 Number: <code>{esc(m['number'])}</code>", f"💸 পাঠাবেন: <b>{amount}</b>",
                                   f"💰 পাবেন: <b>{money(amount * m['rate'])}</b>",
                                   f"📝 {esc(m['note'])}" if m["note"] else "",
                                   foot="1️⃣ Number চেপে copy করুন\n2️⃣ টাকা পাঠান\n3️⃣ <b>Transaction ID</b> লিখে পাঠান"), cancel)
        trx = text.upper()
        if not re.fullmatch(r"[A-Z0-9\-_]{5,80}", trx):
            return send(chat, "❌ সঠিক Transaction ID লিখুন।", cancel)
        with LOCK:
            used = trx in db["transactions"] or any(
                r.get("txn_num") == trx and r["status"] != "rejected" for r in db["topup_requests"].values())
            if used:
                return send(chat, "❌ এই Transaction ID আগেই ব্যবহার হয়েছে।", cancel)
            rid = new_id("MD")
            db["topup_requests"][rid] = r = {
                "user_id": str(chat), "amount": data["amount"], "method": data["method"],
                "method_name": m["name"], "credit": round(data["amount"] * m["rate"], 2),
                "txn_num": trx, "status": "pending", "time": int(time.time())}
            clear_state(chat)
        send(chat, "⏳ <b>Request পাঠানো হয়েছে।</b> Admin verify করে balance add করবে।", main_menu(chat))
        notify_admins(deposit_text(r), review_kb(rid))


def on_message(msg):
    if msg.get("chat", {}).get("type") != "private":
        return
    chat, f, text = msg["chat"]["id"], msg.get("from", {}), msg.get("text", "")
    new = str(chat) not in db["users"]
    u = user(chat)
    u["name"] = f"{f.get('first_name', '')} {f.get('last_name', '')}".strip()
    u["username"] = f.get("username", "")
    if str(chat) in map(str, db["banned_users"]) and not is_admin(chat):
        return send(chat, "🚫 আপনাকে ban করা হয়েছে।")
    if text.startswith("/start"):
        clear_state(chat)
        m = re.search(r"ref(\d+)", text)
        if new and m and m.group(1) != str(chat) and m.group(1) in db["users"]:
            u["referred_by"], u["ref_pending"] = m.group(1), True  # paid after join
            save_db()
    if not joined(chat):
        return ask_join(chat)
    reward_referrer(chat)
    if text.startswith("/start"):
        return welcome(chat)
    buy_label = S()["buy_label"]
    match = lambda label: text in (label, key_btn(label, "primary")["text"])
    pressed = "buy" if match(buy_label) else next((k for k, v in MENU.items() if match(v)), None)
    if pressed or text == "/cancel":
        clear_state(chat)
    if pressed == "buy":
        return shop(chat)
    if pressed == "search":
        return ask(chat, None, "search", "🔍 Product-এর নাম লিখুন:")
    if pressed == "support":
        link = S()["support_link"]
        return send(chat, "💬 <b>𝗦𝗨𝗣𝗣𝗢𝗥𝗧</b>\n📌 যেকোনো সমস্যায় যোগাযোগ করুন।",
                    kb([btn("💬 Contact Support", url=link, style="success")]) if link else None)
    if pressed == "admin":
        return admin_panel(chat) if is_admin(chat) else None
    if pressed:
        return {"deposit": deposit_view, "balance": balance_view, "orders": orders_view,
                "refer": refer_view, "wish": wish_view,
                "profile": profile_view, "help": help_view}[pressed](chat)
    state = db["states"].get(str(chat))
    data = db["temp"].get(str(chat), {})
    if state and state.startswith("A_"):
        if not is_admin(chat):
            return clear_state(chat)
        kind = state[2:]
        try:
            admin_input(chat, msg, kind, data if kind in ("newprice", "newdesc", "newphoto") else data.get("args", []))
        except (ValueError, KeyError, IndexError, UnicodeError):
            hint = ""
            if kind in PROMPTS or kind in ("edit", "set", "pm", "pv", "bal", "vip", "bn"):
                hint = "\n\n" + prompt_for(kind, data.get("args", []))
            send(chat, "❌ <b>ভুল input, আবার দিন।</b>" + hint, kb([btn("❌ Cancel", "cancel:A:home", "danger")]))
    elif state:
        user_input(chat, msg, state, data)
    else:
        welcome(chat)


def reward_referrer(chat):
    with LOCK:
        u = user(chat)
        if not u.pop("ref_pending", False) or u.get("referred_by") not in db["users"]:
            return
        ref = u["referred_by"]
        user(ref)["refers"] += 1
        add_balance(ref, S()["refer_reward"], "Referral reward")
    send(int(ref), f"🎁 <b>Referral reward!</b> +{money(S()['refer_reward'])}")


def on_callback(q):
    chat, data = q["from"]["id"], q.get("data", "")
    msg = q.get("message", {})
    mid = msg.get("message_id")
    api("answerCallbackQuery", callback_query_id=q["id"])
    if msg.get("chat", {}).get("type") != "private":
        return
    if str(chat) in map(str, db["banned_users"]) and not is_admin(chat):
        return
    if data.startswith("A:"):
        return admin_callback(chat, mid, data) if is_admin(chat) else None
    if not joined(chat):
        if data == "joined":
            return send(chat, "❌ <b>এখনো join পাওয়া যায়নি।</b> Join করে আবার Verify চাপুন।",
                        kb([btn("✅ Verify", "joined", "success")]))
        return ask_join(chat)
    cmd, _, arg = data.partition(":")
    if cmd == "close":
        clear_state(chat)
        api("deleteMessage", chat_id=chat, message_id=mid)
    elif cmd == "cancel":
        clear_state(chat)
        if arg.startswith("A:") and is_admin(chat):
            admin_ca