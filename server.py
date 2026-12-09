# -*- coding: utf-8 -*-
"""
俱乐部系统 · 后端服务
纯 Python 标准库实现（无需 pip 安装任何依赖），数据存 SQLite。

启动：python server.py  或双击 启动服务器.bat
电脑访问：http://127.0.0.1:8000
手机访问：http://<本机局域网IP>:8000 （启动时会打印）
"""
import base64
import hashlib
import json
import mimetypes
import os
import random
import secrets
import socket
import sqlite3
import string
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

import imaging

BASE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(BASE, "web")
DATA = os.environ.get("CLUB_DATA_DIR") or os.path.join(BASE, "data")
PROOFS = os.path.join(DATA, "proofs")
DB_PATH = os.path.join(DATA, "club.db")
HOST = "0.0.0.0"
PORT = int(os.environ.get("PORT") or os.environ.get("CLUB_PORT") or "8000")

# 云函数等无盘环境：启动时先从对象存储还原，之后定时回传（见 statesync.py）
try:
    import statesync
    statesync.restore(DATA)
except Exception as _e:  # noqa
    print("[statesync] 还原跳过：%s" % _e)

os.makedirs(DATA, exist_ok=True)
os.makedirs(PROOFS, exist_ok=True)

_lock = threading.Lock()


# ---------------------------------------------------------------- 基础工具
def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def conn():
    c = sqlite3.connect(DB_PATH, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA foreign_keys=ON")
    return c


def q(sql, args=()):
    c = conn()
    try:
        cur = c.execute(sql, args)
        return [dict(r) for r in cur.fetchall()]
    finally:
        c.close()


def q1(sql, args=()):
    rows = q(sql, args)
    return rows[0] if rows else None


def x(sql, args=()):
    with _lock:
        c = conn()
        try:
            cur = c.execute(sql, args)
            c.commit()
            return cur.lastrowid
        finally:
            c.close()


def hash_pw(password, salt=None):
    salt = salt or secrets.token_hex(8)
    h = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120000)
    return salt + "$" + h.hex()


def check_pw(password, stored):
    try:
        salt, _ = stored.split("$", 1)
    except ValueError:
        return False
    return hash_pw(password, salt) == stored


def order_no():
    return time.strftime("%Y%m%d%H%M%S") + "".join(random.choices(string.digits, k=4))


def money(v):
    return round(float(v or 0) + 1e-9, 2)


# ---------------------------------------------------------------- 初始化
DEFAULT_SETTINGS = {
    "site_name": "星耀俱乐部",
    "site_slogan": "点单 · 支付 · 秒派单",
    "kefu_wechat": "",
    "kefu_qq": "",
    "pay_mode": "mock",            # mock = 模拟支付；epay = 聚合支付；需要密钥
    "epay_url": "https://pay.example.com/",
    "epay_pid": "",
    "epay_key": "",
    "epay_type_wx": "wxpay",
    "epay_type_ali": "alipay",
    "auto_dispatch": "1",          # 支付成功后自动生成派单任务
    "notify_webhook": "",          # 群机器人地址（企业微信/飞书/钉钉/自定义）
    "notify_type": "generic",      # wecom / feishu / dingtalk / generic
    "notify_keyword": "订单",       # 飞书自定义机器人关键词（文案里没有会自动补上）
    "afdian_user_id": "",
    "afdian_token": "",
    "afdian_url": "",
    "wx_qr": "",
    "wx_pay_name": "",
    "verify_auto_pass": "0",
    "wx_mch_id": "",
    "wx_appid": "",
    "wx_apiv3_key": "",
    "ali_appid": "",
    "ali_private_key": "",
    "ali_public_key": "",
}


def get_settings():
    rows = q("SELECT k, v FROM settings")
    s = dict(DEFAULT_SETTINGS)
    for r in rows:
        s[r["k"]] = r["v"]
    return s


def set_setting(k, v):
    x("INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))


def init_db():
    c = conn()
    c.executescript(
        """
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            phone TEXT DEFAULT '',
            role TEXT DEFAULT 'user',
            member_level INTEGER DEFAULT 0,
            afdian_id TEXT DEFAULT '',
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS sessions(
            token TEXT PRIMARY KEY,
            user_id INTEGER,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS categories(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            sort INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS products(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category_id INTEGER,
            name TEXT NOT NULL,
            type TEXT DEFAULT 'service',
            price REAL DEFAULT 0,
            stock INTEGER DEFAULT -1,
            unit TEXT DEFAULT '',
            cover TEXT DEFAULT '',
            description TEXT DEFAULT '',
            options TEXT DEFAULT '[]',
            status INTEGER DEFAULT 1,
            sort INTEGER DEFAULT 0,
            sales INTEGER DEFAULT 0,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS orders(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_no TEXT UNIQUE NOT NULL,
            user_id INTEGER,
            items TEXT,
            total REAL,
            status TEXT DEFAULT 'pending',
            pay_method TEXT DEFAULT '',
            contact TEXT DEFAULT '',
            remark TEXT DEFAULT '',
            address TEXT DEFAULT '',
            worker TEXT DEFAULT '',
            created_at TEXT,
            paid_at TEXT,
            updated_at TEXT
        );
        CREATE TABLE IF NOT EXISTS dispatches(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_no TEXT,
            worker TEXT DEFAULT '',
            status TEXT DEFAULT 'waiting',
            note TEXT DEFAULT '',
            created_at TEXT,
            updated_at TEXT
        );
        CREATE TABLE IF NOT EXISTS announcements(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            content TEXT,
            pinned INTEGER DEFAULT 0,
            status INTEGER DEFAULT 1,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS afdian_orders(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            afdian_order_no TEXT UNIQUE,
            user_name TEXT DEFAULT '',
            user_id TEXT DEFAULT '',
            plan_title TEXT DEFAULT '',
            amount REAL DEFAULT 0,
            month INTEGER DEFAULT 1,
            remark TEXT DEFAULT '',
            raw TEXT DEFAULT '',
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS logs(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            action TEXT,
            detail TEXT,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS settings(
            k TEXT PRIMARY KEY,
            v TEXT
        );
        CREATE TABLE IF NOT EXISTS proofs(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_no TEXT,
            user_id INTEGER,
            pay_no TEXT,
            pay_time TEXT,
            pay_amount REAL DEFAULT 0,
            file TEXT,
            sha256 TEXT,
            format TEXT,
            width INTEGER DEFAULT 0,
            height INTEGER DEFAULT 0,
            quality INTEGER,
            exif TEXT DEFAULT '',
            score INTEGER DEFAULT 0,
            level TEXT DEFAULT 'low',
            flags TEXT DEFAULT '[]',
            size INTEGER DEFAULT 0,
            status TEXT DEFAULT 'pending',
            note TEXT DEFAULT '',
            created_at TEXT,
            reviewed_at TEXT
        );
        """
    )
    c.commit()
    c.close()

    # 老库补字段
    cols = [r["name"] for r in q("PRAGMA table_info(orders)")]
    for col, ddl in (("pay_no", "TEXT DEFAULT ''"), ("proof_status", "TEXT DEFAULT ''")):
        if col not in cols:
            x("ALTER TABLE orders ADD COLUMN %s %s" % (col, ddl))
    if not q1("SELECT name FROM sqlite_master WHERE type='index' AND name='idx_proof_sha'"):
        x("CREATE INDEX idx_proof_sha ON proofs(sha256)")
    pcols = [r["name"] for r in q("PRAGMA table_info(proofs)")]
    if "size" not in pcols:
        x("ALTER TABLE proofs ADD COLUMN size INTEGER DEFAULT 0")

    for k, v in DEFAULT_SETTINGS.items():
        if not q1("SELECT 1 FROM settings WHERE k=?", (k,)):
            set_setting(k, v)

    if not q1("SELECT 1 FROM users WHERE role='admin'"):
        x(
            "INSERT INTO users(username,password,phone,role,member_level,created_at) VALUES(?,?,?,?,?,?)",
            ("admin", hash_pw("admin888"), "", "admin", 99, now_str()),
        )

    if not q1("SELECT 1 FROM categories"):
        x("INSERT INTO categories(name,sort) VALUES(?,?)", ("上分陪玩", 1))
        cid1 = q1("SELECT id FROM categories WHERE name=?", ("上分陪玩",))["id"]
        x("INSERT INTO categories(name,sort) VALUES(?,?)", ("实物周边", 2))
        cid2 = q1("SELECT id FROM categories WHERE name=?", ("实物周边",))["id"]

        demo = [
            (cid1, "金牌打手 · 钻一段位", "service", 39, -1, "局", "星耀最强车队，胜率 90%+",
             json.dumps([{"name": "1 局", "price": 0}, {"name": "3 局", "price": 99}, {"name": "5 局", "price": 179}], ensure_ascii=False), 10),
            (cid1, "娱乐陪玩 · 一小时", "service", 25, -1, "小时", "声音好听会聊天，上不上分都能玩",
             json.dumps([{"name": "1 小时", "price": 0}, {"name": "3 小时", "price": 65}], ensure_ascii=False), 9),
            (cid1, "新人体验单 · 首单特惠", "service", 9.9, -1, "局", "第一次来玩，9.9 先试试手感",
             json.dumps([{"name": "1 局", "price": 0}], ensure_ascii=False), 8),
            (cid2, "俱乐部定制队服", "goods", 129, 50, "件", "速干面料，可印 ID",
             json.dumps([{"name": "M", "price": 0}, {"name": "L", "price": 0}, {"name": "XL", "price": 10}, {"name": "XXL", "price": 10}], ensure_ascii=False), 5),
            (cid2, "键鼠防滑贴套装", "goods", 29.9, 200, "套", "电竞级防滑，手感扎实",
             json.dumps([{"name": "黑色", "price": 0}, {"name": "白色", "price": 0}], ensure_ascii=False), 4),
        ]
        for d in demo:
            x(
                """INSERT INTO products(category_id,name,type,price,stock,unit,description,options,sort,created_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (d[0], d[1], d[2], d[3], d[4], d[5], d[6], d[7], d[8], now_str()),
            )

    if not q1("SELECT 1 FROM announcements"):
        x(
            "INSERT INTO announcements(title,content,pinned,status,created_at) VALUES(?,?,?,?,?)",
            (
                "🎉 俱乐部正式开业啦",
                "感谢各位老板支持！\n\n1. 全场下单后「付款即派单」，付款成功 3 分钟内安排打手；\n2. 首单体验价 9.9，每人限一次；\n3. 有问题直接找客服，售后 24 小时内处理；\n4. 爱发电赞助用户可享会员折扣，绑定后自动生效。",
                1,
                1,
                now_str(),
            ),
        )


# ---------------------------------------------------------------- 支付
def epay_sign(params, key):
    items = sorted(
        (str(k), str(v))
        for k, v in params.items()
        if k not in ("sign", "sign_type") and v not in ("", None)
    )
    raw = "&".join("%s=%s" % (k, v) for k, v in items)
    return hashlib.md5((raw + key).encode("utf-8")).hexdigest()


def build_epay_request(order, method, s):
    """返回 {action, params} 让前端提交表单；method: wx / ali"""
    base = s["epay_url"].rstrip("/") + "/"
    if not base.startswith("http"):
        base = "https://" + base
    pay_type = s["epay_type_wx"] if method == "wx" else s["epay_type_ali"]
    host = s.get("_host", "http://127.0.0.1:%d" % PORT)
    params = {
        "pid": s["epay_pid"],
        "type": pay_type,
        "out_trade_no": order["order_no"],
        "notify_url": host + "/api/pay/notify",
        "return_url": host + "/#/orders",
        "name": "订单" + order["order_no"][-6:],
        "money": "%.2f" % order["total"],
    }
    params["sign"] = epay_sign(params, s["epay_key"])
    params["sign_type"] = "MD5"
    return {"action": base + "submit.php", "params": params}


def http_post_json(url, payload, timeout=6):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore")


# ---------------------------------------------------------------- 通知
def push_notify(title, content):
    """推送到群机器人；失败静默（不阻塞业务）"""
    s = get_settings()
    hook = (s.get("notify_webhook") or "").strip()
    if not hook:
        return False
    ntype = s.get("notify_type", "generic")
    text = "%s\n%s" % (title, content)
    # 飞书自定义机器人常开「自定义关键词」校验，文案里没有关键词会被拒（19024）
    kw = (s.get("notify_keyword") or "订单").strip()
    if ntype == "feishu" and kw and kw not in text:
        text = kw + "｜" + text
    try:
        if ntype == "feishu":
            payload = {"msg_type": "text", "content": {"text": text}}
        elif ntype == "dingtalk":
            payload = {"msgtype": "text", "text": {"content": text}}
        elif ntype == "wecom":
            payload = {"msgtype": "text", "text": {"content": text}}
        else:
            payload = {"text": text, "title": title, "content": content}
        resp = http_post_json(hook, payload, timeout=5)
        # 飞书/钉钉返回 code!=0 说明被拒（如关键词不符），记录日志而不是假装成功
        try:
            j = json.loads(resp or "{}")
            code = j.get("code", j.get("errcode", 0))
            if code not in (0, None):
                log("notify_rejected", "%s %s" % (code, j.get("msg", "")))
                return False
        except Exception:
            pass
        return True
    except Exception as e:  # noqa
        log("notify_fail", str(e)[:200])
        return False


def notify_async(title, content):
    threading.Thread(target=push_notify, args=(title, content), daemon=True).start()


def log(action, detail=""):
    try:
        x("INSERT INTO logs(action,detail,created_at) VALUES(?,?,?)", (action, str(detail)[:500], now_str()))
    except Exception:
        pass


# ---------------------------------------------------------------- 业务
def user_by_token(token):
    if not token:
        return None
    row = q1("SELECT user_id FROM sessions WHERE token=?", (token,))
    if not row:
        return None
    return q1("SELECT id,username,phone,role,member_level,afdian_id,created_at FROM users WHERE id=?", (row["user_id"],))


def create_order(user, payload):
    items = payload.get("items") or []
    if not items:
        raise ValueError("购物车是空的")
    lines = []
    total = 0.0
    for it in items:
        pid = int(it.get("product_id"))
        qty = max(1, int(it.get("qty", 1)))
        p = q1("SELECT * FROM products WHERE id=? AND status=1", (pid,))
        if not p:
            raise ValueError("商品已下架")
        opt_name = it.get("option") or ""
        opt_price = 0.0
        try:
            opts = json.loads(p["options"] or "[]")
        except Exception:
            opts = []
        if opts:
            match = next((o for o in opts if o.get("name") == opt_name), None)
            if not match:
                match = opts[0]
            opt_name = match.get("name", "")
            opt_price = float(match.get("price", 0) or 0)
        unit_price = money(p["price"] + opt_price)
        if p["type"] == "goods":
            if p["stock"] >= 0 and p["stock"] < qty:
                raise ValueError("「%s」库存不足" % p["name"])
        lines.append(
            {
                "product_id": p["id"],
                "name": p["name"],
                "type": p["type"],
                "option": opt_name,
                "unit_price": unit_price,
                "qty": qty,
                "subtotal": money(unit_price * qty),
            }
        )
        total = money(total + unit_price * qty)

    no = order_no()
    oid = x(
        """INSERT INTO orders(order_no,user_id,items,total,status,pay_method,contact,remark,address,created_at,updated_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (
            no,
            user["id"],
            json.dumps(lines, ensure_ascii=False),
            total,
            "pending",
            "",
            str(payload.get("contact") or "")[:60],
            str(payload.get("remark") or "")[:300],
            str(payload.get("address") or "")[:200],
            now_str(),
            now_str(),
        ),
    )
    for ln in lines:
        if ln["type"] == "goods":
            x("UPDATE products SET stock=CASE WHEN stock>=0 THEN stock-? ELSE stock END WHERE id=?", (ln["qty"], ln["product_id"]))
    log("order_create", "%s ¥%.2f" % (no, total))
    notify_async("🆕 新订单待支付", "订单号 %s\n金额 ¥%.2f\n用户 %s" % (no, total, user["username"]))
    return get_order(no)


def get_order(no):
    o = q1("SELECT * FROM orders WHERE order_no=?", (no,))
    if o:
        o["items"] = json.loads(o["items"] or "[]")
    return o


def mark_paid(no, method, via=""):
    o = q1("SELECT * FROM orders WHERE order_no=?", (no,))
    if not o:
        return False
    if o["status"] != "pending":
        return True
    x(
        "UPDATE orders SET status='paid', pay_method=?, paid_at=?, updated_at=? WHERE order_no=?",
        (method, now_str(), now_str(), no),
    )
    for ln in json.loads(o["items"] or "[]"):
        x("UPDATE products SET sales=sales+? WHERE id=?", (ln["qty"], ln["product_id"]))
    s = get_settings()
    if s.get("auto_dispatch") == "1":
        x(
            "INSERT INTO dispatches(order_no,worker,status,note,created_at,updated_at) VALUES(?,?,?,?,?,?)",
            (no, "", "waiting", "支付成功自动生成，待分配打手", now_str(), now_str()),
        )
    log("order_paid", "%s %s %s" % (no, method, via))
    notify_async(
        "💰 支付成功 · 待派单",
        "订单号 %s\n金额 ¥%.2f\n支付方式 %s\n请尽快指派打手" % (no, o["total"], method),
    )
    return True


def refund_order(no, reason=""):
    o = q1("SELECT * FROM orders WHERE order_no=?", (no,))
    if not o:
        raise ValueError("订单不存在")
    if o["status"] in ("pending", "cancelled", "refunded"):
        raise ValueError("该订单状态不能退款")
    x("UPDATE orders SET status='refunded', updated_at=? WHERE order_no=?", (now_str(), no))
    for ln in json.loads(o["items"] or "[]"):
        if ln.get("type") == "goods":
            x("UPDATE products SET stock=CASE WHEN stock>=0 THEN stock+? ELSE stock END WHERE id=?", (ln["qty"], ln["product_id"]))
        x("UPDATE products SET sales=sales-? WHERE id=?", (ln["qty"], ln["product_id"]))
    log("order_refund", "%s %s" % (no, reason))
    notify_async("↩️ 订单已退款", "订单号 %s\n金额 ¥%.2f\n原因：%s" % (no, o["total"], reason or "未填写"))
    return True


# ---------------------------------------------------------------- 付款凭证
def submit_proof(user, order_no, payload):
    o = q1("SELECT * FROM orders WHERE order_no=?", (order_no,))
    if not o:
        raise ValueError("订单不存在")
    if o["user_id"] != user["id"]:
        raise ValueError("这不是你的订单")
    if o["status"] != "pending":
        raise ValueError("该订单不需要再提交凭证")
    if q1("SELECT 1 FROM proofs WHERE order_no=? AND status='pending'", (order_no,)):
        raise ValueError("已提交过凭证，等待审核中")

    pay_no = str(payload.get("pay_no") or "").strip().replace(" ", "")
    if not pay_no.isdigit() or not (15 <= len(pay_no) <= 32):
        raise ValueError("付款单号格式不对，应为微信支付凭证里的 18～28 位数字")
    if q1("SELECT 1 FROM proofs WHERE pay_no=?", (pay_no,)):
        raise ValueError("这个付款单号已经提交过，不能重复使用")

    pay_time = str(payload.get("pay_time") or "").strip().replace("T", " ")
    if len(pay_time) == 16:
        pay_time += ":00"
    try:
        pt = datetime.strptime(pay_time, "%Y-%m-%d %H:%M:%S")
    except Exception:
        raise ValueError("付款时间格式应为 2026-12-09 20:30")
    if pt.date() != datetime.now().date():
        raise ValueError("付款时间不是今天，不能用于本单核验")

    try:
        amount = round(float(payload.get("pay_amount") or 0), 2)
    except Exception:
        raise ValueError("付款金额不对")
    if abs(amount - float(o["total"])) > 0.01:
        raise ValueError("付款金额和订单金额不一致（应付 %.2f）" % float(o["total"]))

    raw = payload.get("image") or ""
    if "," in raw and raw.startswith("data:"):
        raw = raw.split(",", 1)[1]
    try:
        blob = base64.b64decode(raw)
    except Exception:
        raise ValueError("截图读取失败，请重新上传")
    if len(blob) < 2000:
        raise ValueError("截图太小或为空，请上传完整截图")
    if len(blob) > 8 * 1024 * 1024:
        raise ValueError("截图太大，请压缩后再传（8MB 以内）")

    info = imaging.analyze(blob)
    if info["format"] not in ("jpeg", "png", "webp"):
        raise ValueError("只支持 JPG / PNG 格式的截图")

    dup = q1("SELECT order_no FROM proofs WHERE sha256=?", (info["sha256"],))
    if dup:
        raise ValueError("这张截图已经提交过（订单 %s），同一张图不能用两次" % dup["order_no"])

    fname = "%s_%d.%s" % (order_no, int(time.time()), "png" if info["format"] == "png" else "jpg")
    with open(os.path.join(PROOFS, fname), "wb") as f:
        f.write(blob)

    s = get_settings()
    auto = s.get("verify_auto_pass") == "1" and info["level"] == "low"
    pid = x(
        """INSERT INTO proofs(order_no,user_id,pay_no,pay_time,pay_amount,file,sha256,format,width,height,
                              quality,exif,score,level,flags,size,status,created_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            order_no, user["id"], pay_no, pt.strftime("%Y-%m-%d %H:%M:%S"), amount, fname,
            info["sha256"], info["format"], info["width"], info["height"], info["quality"],
            info["exif"], info["score"], info["level"],
            json.dumps(info["flags"], ensure_ascii=False), info["size"],
            "passed" if auto else "pending", now_str(),
        ),
    )
    x("UPDATE orders SET pay_no=?, proof_status=?, updated_at=? WHERE order_no=?",
      (pay_no, "passed" if auto else "pending", now_str(), order_no))

    if auto:
        x("UPDATE proofs SET reviewed_at=?, note=? WHERE id=?", (now_str(), "自动通过（低风险）", pid))
        mark_paid(order_no, "wechat", "凭证自动核验")
    else:
        log("proof_submit", "%s 风险分 %d" % (order_no, info["score"]))
        notify_async(
            "🧾 收到付款凭证，待核验",
            "订单号 %s\n金额 ¥%.2f\n付款单号 %s\n风险分 %d（%s）"
            % (order_no, amount, pay_no, info["score"], "低" if info["level"] == "low" else ("中" if info["level"] == "mid" else "高")),
        )

    return {
        "status": "passed" if auto else "pending",
        "score": info["score"],
        "level": info["level"],
        "flags": info["flags"],
        "order": get_order(order_no),
    }


def review_proof(proof_id, action, note=""):
    p = q1("SELECT * FROM proofs WHERE id=?", (proof_id,))
    if not p:
        raise ValueError("凭证不存在")
    if p["status"] != "pending":
        raise ValueError("这条凭证已处理过")
    if action == "pass":
        x("UPDATE proofs SET status='passed', note=?, reviewed_at=? WHERE id=?", (note, now_str(), proof_id))
        x("UPDATE orders SET proof_status='passed' WHERE order_no=?", (p["order_no"],))
        mark_paid(p["order_no"], "wechat", "人工核验")
        log("proof_pass", p["order_no"])
    else:
        x("UPDATE proofs SET status='rejected', note=?, reviewed_at=? WHERE id=?", (note, now_str(), proof_id))
        x("UPDATE orders SET proof_status='rejected' WHERE order_no=?", (p["order_no"],))
        log("proof_reject", p["order_no"])
        notify_async("⚠️ 付款凭证被驳回", "订单号 %s\n原因：%s" % (p["order_no"], note or "截图存疑"))
    return True


# ---------------------------------------------------------------- 爱发电
def afdian_sign(s, ts):
    # 爱发电签名：token + "params" + params + "ts" + ts + "user_id" + user_id
    raw = s["afdian_token"] + "params" + "{}" + "ts" + str(ts) + "user_id" + s["afdian_user_id"]
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def afdian_query_orders(page=1):
    s = get_settings()
    if not s["afdian_user_id"] or not s["afdian_token"]:
        raise ValueError("还没配置爱发电的 user_id / token")
    ts = int(time.time())
    payload = {
        "user_id": s["afdian_user_id"],
        "params": json.dumps({"page": page}, separators=(",", ":")),
        "ts": ts,
        "sign": afdian_sign(s, ts),
    }
    resp = http_post_json("https://afdian.net/api/open/query-order", payload, timeout=10)
    data = json.loads(resp)
    if data.get("ec") != 200:
        raise ValueError(data.get("em") or "爱发电返回异常")
    lst = ((data.get("data") or {}).get("list")) or []
    for item in lst:
        ono = item.get("out_trade_no") or item.get("order_no") or ""
        if not ono:
            continue
        if q1("SELECT 1 FROM afdian_orders WHERE afdian_order_no=?", (ono,)):
            continue
        u = item.get("user") or {}
        x(
            """INSERT INTO afdian_orders(afdian_order_no,user_name,user_id,plan_title,amount,month,remark,raw,created_at)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            (
                ono,
                u.get("name", ""),
                u.get("user_id", ""),
                (item.get("plan") or {}).get("title", "") or item.get("sponsor_plan", ""),
                float(item.get("total_amount") or 0),
                int(item.get("month") or 1),
                item.get("remark", ""),
                json.dumps(item, ensure_ascii=False)[:2000],
                now_str(),
            ),
        )
        sync_afdian_member(u.get("user_id", ""), u.get("name", ""))
        if float(item.get("total_amount") or 0) > 0:
            match_afdian_order(item.get("total_amount"), item.get("remark", ""))
    return len(lst)


def match_afdian_order(amount, remark=""):
    """爱发电赞助到账后，按备注里的订单号或金额匹配待支付订单"""
    remark = remark or ""
    hit = None
    # 1) 备注里带订单号最可靠
    for o in q("SELECT * FROM orders WHERE status='pending' ORDER BY id DESC LIMIT 50"):
        if o["order_no"] in remark:
            hit = o
            break
    # 2) 退而求其次：金额一致 + 当天 + 唯一
    if not hit:
        today = datetime.now().strftime("%Y-%m-%d")
        cands = q(
            "SELECT * FROM orders WHERE status='pending' AND created_at LIKE ? AND ABS(total-?)<0.01",
            (today + "%", float(amount or 0)),
        )
        if len(cands) == 1:
            hit = cands[0]
    if hit:
        mark_paid(hit["order_no"], "afdian", "爱发电自动核销")
        log("afdian_match", "%s <- ¥%s" % (hit["order_no"], amount))
        return hit["order_no"]
    return None


def sync_afdian_member(afdian_id, name=""):
    """爱发电用户 → 系统会员：绑定过的用户升会员等级"""
    if not afdian_id:
        return
    row = q1("SELECT id FROM users WHERE afdian_id=?", (afdian_id,))
    if row:
        x("UPDATE users SET member_level=MAX(member_level,1) WHERE id=?", (row["id"],))
    # 也尝试按用户名匹配
    if name:
        row2 = q1("SELECT id FROM users WHERE username=?", (name,))
        if row2:
            x("UPDATE users SET member_level=MAX(member_level,1), afdian_id=? WHERE id=?", (afdian_id, row2["id"]))


def handle_afdian_webhook(body):
    """
    爱发电 Webhook(自动推送) 接收。在爱发电「开发者 → Webhook」里填：
    http://你的域名/api/afdian/webhook
    """
    try:
        data = json.loads(body or "{}")
    except Exception:
        return {"ec": 200, "em": ""}
    if data.get("type") == "test":
        return {"ec": 200, "em": ""}
    order = (data.get("data") or {}).get("order") or {}
    if order:
        ono = order.get("out_trade_no") or ""
        if ono and not q1("SELECT 1 FROM afdian_orders WHERE afdian_order_no=?", (ono,)):
            u = order.get("user") or {}
            x(
                """INSERT INTO afdian_orders(afdian_order_no,user_name,user_id,plan_title,amount,month,remark,raw,created_at)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (
                    ono,
                    u.get("name", ""),
                    u.get("user_id", ""),
                    (order.get("plan") or {}).get("title", ""),
                    float(order.get("total_amount") or 0),
                    int(order.get("month") or 1),
                    order.get("remark", ""),
                    json.dumps(order, ensure_ascii=False)[:2000],
                    now_str(),
                ),
            )
            sync_afdian_member(u.get("user_id", ""), u.get("name", ""))
            matched = match_afdian_order(order.get("total_amount"), order.get("remark", ""))
            notify_async(
                "💗 爱发电有新赞助",
                "%s 赞助 ¥%s\n方案：%s%s"
                % (
                    u.get("name", ""),
                    order.get("total_amount"),
                    (order.get("plan") or {}).get("title", ""),
                    ("\n已自动核销订单 " + matched) if matched else "",
                ),
            )
    return {"ec": 200, "em": ""}


# ---------------------------------------------------------------- HTTP
class Handler(BaseHTTPRequestHandler):
    server_version = "ClubServer/1.0"
    protocol_version = "HTTP/1.1"

    # ---------- 输出
    def _send(self, code, body=b"", ctype="application/json; charset=utf-8", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Token")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def json(self, data, code=200):
        self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"))

    def err(self, msg, code=400):
        self.json({"ok": False, "error": msg}, code)

    def ok(self, data=None):
        payload = {"ok": True}
        if data:
            payload.update(data)
        self.json(payload)

    def body_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return {}

    def body_form(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length).decode("utf-8", "ignore") if length else ""
        return {k: v[0] for k, v in urllib.parse.parse_qs(raw).items()}

    def token(self):
        t = self.headers.get("X-Token")
        if t:
            return t
        ck = self.headers.get("Cookie") or ""
        for part in ck.split(";"):
            if part.strip().startswith("token="):
                return part.strip()[6:]
        return ""

    def current_user(self):
        return user_by_token(self.token())

    def require_user(self):
        u = self.current_user()
        if not u:
            self.err("请先登录", 401)
        return u

    def require_admin(self):
        u = self.current_user()
        if not u or u["role"] != "admin":
            self.err("需要管理员权限", 403)
        return u

    # ---------- 入口
    def do_OPTIONS(self):
        self._send(204)

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_PUT(self):
        self.route("PUT")

    def do_DELETE(self):
        self.route("DELETE")

    def route(self, method):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = {k: v[0] for k, v in urllib.parse.parse_qs(parsed.query).items()}
        try:
            if path.startswith("/api/"):
                self.api(method, path, qs)
            elif path.startswith("/proofs/"):
                self.serve_proof(path, qs)
            else:
                self.static(path)
        except BrokenPipeError:
            pass
        except Exception as e:  # noqa
            log("error", "%s %s -> %s" % (method, path, e))
            try:
                self.err("服务器错误：%s" % e, 500)
            except Exception:
                pass

    # ---------- 凭证图片（仅管理员）
    def serve_proof(self, path, qs):
        tok = self.token() or qs.get("token", "")
        u = user_by_token(tok)
        if not u or u["role"] != "admin":
            self._send(403, b"forbidden", "text/plain; charset=utf-8")
            return
        name = os.path.basename(path)
        fp = os.path.join(PROOFS, name)
        if not os.path.isfile(fp):
            self._send(404, b"404", "text/plain; charset=utf-8")
            return
        ctype = "image/png" if name.lower().endswith(".png") else "image/jpeg"
        with open(fp, "rb") as f:
            data = f.read()
        self._send(200, data, ctype, {"Cache-Control": "private, max-age=600"})

    # ---------- 静态文件
    def static(self, path):
        if path in ("/", "", "/index.html"):
            fp = os.path.join(WEB, "index.html")
        else:
            rel = path.lstrip("/").replace("/", os.sep)
            fp = os.path.join(WEB, rel)
            if not os.path.isfile(fp):
                fp = os.path.join(WEB, "index.html")  # SPA 回退
        if not os.path.isfile(fp):
            self._send(404, b"404", "text/plain; charset=utf-8")
            return
        ctype = mimetypes.guess_type(fp)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        with open(fp, "rb") as f:
            data = f.read()
        self._send(200, data, ctype, {"Cache-Control": "no-cache"})

    # ---------- API
    def api(self, method, path, qs):
        s = get_settings()
        s["_host"] = "http://%s" % self.headers.get("Host", "127.0.0.1:%d" % PORT)
        parts = [p for p in path.split("/") if p]
        # 去掉开头的 api
        r = parts[1:]

        # ===== 公开：站点信息
        if r == ["site"] and method == "GET":
            return self.ok(
                {
                    "site_name": s["site_name"],
                    "slogan": s["site_slogan"],
                    "kefu": {"wechat": s["kefu_wechat"], "qq": s["kefu_qq"]},
                    "pay_mode": s["pay_mode"],
                }
            )

        # ===== 注册 / 登录
        if r == ["register"] and method == "POST":
            b = self.body_json()
            un = (b.get("username") or "").strip()
            pw = b.get("password") or ""
            if len(un) < 2:
                return self.err("用户名至少 2 位")
            if len(pw) < 6:
                return self.err("密码至少 6 位")
            if q1("SELECT 1 FROM users WHERE username=?", (un,)):
                return self.err("用户名已被占用")
            uid = x(
                "INSERT INTO users(username,password,phone,role,created_at) VALUES(?,?,?,?,?)",
                (un, hash_pw(pw), b.get("phone", ""), "user", now_str()),
            )
            tok = secrets.token_hex(16)
            x("INSERT INTO sessions(token,user_id,created_at) VALUES(?,?,?)", (tok, uid, now_str()))
            log("register", un)
            return self.ok({"token": tok, "user": user_by_token(tok)})

        if r == ["login"] and method == "POST":
            b = self.body_json()
            u = q1("SELECT * FROM users WHERE username=?", ((b.get("username") or "").strip(),))
            if not u or not check_pw(b.get("password") or "", u["password"]):
                return self.err("用户名或密码不对")
            tok = secrets.token_hex(16)
            x("INSERT INTO sessions(token,user_id,created_at) VALUES(?,?,?)", (tok, u["id"], now_str()))
            return self.ok({"token": tok, "user": user_by_token(tok)})

        if r == ["me"] and method == "GET":
            u = self.require_user()
            if not u:
                return
            stats = q1(
                "SELECT COUNT(*) c, COALESCE(SUM(CASE WHEN status IN ('paid','dispatched','done') THEN total ELSE 0 END),0) amt FROM orders WHERE user_id=?",
                (u["id"],),
            )
            return self.ok({"user": u, "stats": stats})

        if r == ["me"] and method == "PUT":
            u = self.require_user()
            if not u:
                return
            b = self.body_json()
            if b.get("phone") is not None:
                x("UPDATE users SET phone=? WHERE id=?", (str(b["phone"])[:20], u["id"]))
            if b.get("afdian_id") is not None:
                x("UPDATE users SET afdian_id=? WHERE id=?", (str(b["afdian_id"])[:40], u["id"]))
                sync_afdian_member(str(b["afdian_id"]), u["username"])
            if b.get("password"):
                if len(b["password"]) < 6:
                    return self.err("密码至少 6 位")
                x("UPDATE users SET password=? WHERE id=?", (hash_pw(b["password"]), u["id"]))
            return self.ok({"user": user_by_token(self.token())})

        # ===== 分类 / 商品
        if r == ["categories"] and method == "GET":
            return self.ok({"list": q("SELECT * FROM categories ORDER BY sort,id")})

        if r == ["products"] and method == "GET":
            cid = qs.get("category")
            sql = "SELECT * FROM products WHERE status=1"
            args = []
            if cid:
                sql += " AND category_id=?"
                args.append(int(cid))
            sql += " ORDER BY sort DESC, id ASC"
            rows = q(sql, args)
            for row in rows:
                row["options"] = json.loads(row["options"] or "[]")
            return self.ok({"list": rows})

        # ===== 公告
        if r == ["announcements"] and method == "GET":
            return self.ok({"list": q("SELECT * FROM announcements WHERE status=1 ORDER BY pinned DESC, id DESC")})

        # ===== 订单
        if r == ["orders"] and method == "POST":
            u = self.require_user()
            if not u:
                return
            try:
                o = create_order(u, self.body_json())
            except ValueError as e:
                return self.err(str(e))
            return self.ok({"order": o})

        if r == ["orders"] and method == "GET":
            u = self.require_user()
            if not u:
                return
            rows = q("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC", (u["id"],))
            for row in rows:
                row["items"] = json.loads(row["items"] or "[]")
            return self.ok({"list": rows})

        if len(r) == 2 and r[0] == "orders" and method == "GET":
            u = self.require_user()
            if not u:
                return
            o = get_order(r[1])
            if not o or (o["user_id"] != u["id"] and u["role"] != "admin"):
                return self.err("订单不存在", 404)
            return self.ok({"order": o})

        if len(r) == 3 and r[0] == "orders" and r[2] == "pay" and method == "POST":
            u = self.require_user()
            if not u:
                return
            b = self.body_json()
            method_ = b.get("method") or "wx"
            o = get_order(r[1])
            if not o or o["user_id"] != u["id"]:
                return self.err("订单不存在", 404)
            if o["status"] != "pending":
                return self.err("该订单不需要再支付")

            if method_ == "proof":
                return self.ok(
                    {
                        "mode": "proof",
                        "order": o,
                        "qr": s.get("wx_qr", ""),
                        "pay_name": s.get("wx_pay_name", ""),
                    }
                )

            if method_ == "afdian":
                return self.ok({"mode": "redirect", "url": s.get("afdian_url") or "https://afdian.net/", "order": o})

            if s["pay_mode"] == "epay" and s["epay_pid"] and s["epay_key"]:
                s["_host"] = "http://%s" % self.headers.get("Host", "127.0.0.1:%d" % PORT)
                req = build_epay_request(o, "wx" if method_ in ("wx", "wechat") else "ali", s)
                return self.ok({"mode": "form", "pay": req})

            # 模拟支付：直接成功，用于流程验证
            mark_paid(o["order_no"], "mock-" + method_, "模拟")
            return self.ok({"mode": "done", "order": get_order(o["order_no"])})

        if len(r) == 3 and r[0] == "orders" and r[2] == "proof" and method == "POST":
            u = self.require_user()
            if not u:
                return
            try:
                res = submit_proof(u, r[1], self.body_json())
            except ValueError as e:
                return self.err(str(e))
            return self.ok(res)

        if len(r) == 3 and r[0] == "orders" and r[2] == "cancel" and method == "POST":
            u = self.require_user()
            if not u:
                return
            o = get_order(r[1])
            if not o or (o["user_id"] != u["id"] and u["role"] != "admin"):
                return self.err("订单不存在", 404)
            if o["status"] != "pending":
                return self.err("只有待支付订单能取消")
            x("UPDATE orders SET status='cancelled', updated_at=? WHERE order_no=?", (now_str(), o["order_no"]))
            for ln in o["items"]:
                if ln.get("type") == "goods":
                    x("UPDATE products SET stock=CASE WHEN stock>=0 THEN stock+? ELSE stock END WHERE id=?", (ln["qty"], ln["product_id"]))
            return self.ok({"order": get_order(o["order_no"])})

        # ===== 支付回调（聚合支付异步通知，GET 或 POST 表单）
        if r == ["pay", "notify"]:
            params = qs if method == "GET" else self.body_form()
            sign = params.get("sign", "")
            calc = epay_sign(params, s["epay_key"])
            if s["epay_key"] and sign != calc:
                self._send(200, b"fail", "text/plain")
                return
            if params.get("trade_status") == "TRADE_SUCCESS":
                no = params.get("out_trade_no", "")
                mark_paid(no, params.get("type", "epay"), "回调")
            self._send(200, b"success", "text/plain")
            return

        # ===== 爱发电
        if r == ["afdian", "webhook"] and method == "POST":
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length).decode("utf-8", "ignore") if length else "{}"
            return self.json(handle_afdian_webhook(body))

        # ===== 后台
        if r and r[0] == "admin":
            admin = self.require_admin()
            if not admin:
                return
            return self.admin_api(method, r[1:], qs)

        return self.err("接口不存在：" + path, 404)

    # ---------- 后台接口
    def admin_api(self, method, r, qs):
        if r == ["overview"] and method == "GET":
            today = datetime.now().strftime("%Y-%m-%d")
            ov = {
                "order_total": q1("SELECT COUNT(*) c FROM orders")["c"],
                "order_today": q1("SELECT COUNT(*) c FROM orders WHERE created_at LIKE ?", (today + "%",))["c"],
                "revenue": q1("SELECT COALESCE(SUM(total),0) v FROM orders WHERE status IN ('paid','dispatched','done')")["v"],
                "revenue_today": q1(
                    "SELECT COALESCE(SUM(total),0) v FROM orders WHERE status IN ('paid','dispatched','done') AND created_at LIKE ?",
                    (today + "%",),
                )["v"],
                "wait_dispatch": q1("SELECT COUNT(*) c FROM orders WHERE status='paid'")["c"],
                "proof_pending": q1("SELECT COUNT(*) c FROM proofs WHERE status='pending'")["c"],
                "user_total": q1("SELECT COUNT(*) c FROM users WHERE role='user'")["c"],
                "product_total": q1("SELECT COUNT(*) c FROM products")["c"],
                "afdian_total": q1("SELECT COALESCE(SUM(amount),0) v FROM afdian_orders")["v"],
            }
            return self.ok({"overview": ov, "recent": q("SELECT order_no,status,total,created_at FROM orders ORDER BY id DESC LIMIT 8")})

        if r == ["orders"] and method == "GET":
            sql = "SELECT * FROM orders WHERE 1=1"
            args = []
            if qs.get("status"):
                sql += " AND status=?"
                args.append(qs["status"])
            if qs.get("kw"):
                sql += " AND (order_no LIKE ? OR contact LIKE ? OR remark LIKE ? OR worker LIKE ?)"
                kw = "%" + qs["kw"] + "%"
                args += [kw, kw, kw, kw]
            sql += " ORDER BY id DESC LIMIT 300"
            rows = q(sql, args)
            for row in rows:
                row["items"] = json.loads(row["items"] or "[]")
            return self.ok({"list": rows})

        if len(r) == 3 and r[0] == "orders" and r[2] == "status" and method == "POST":
            b = self.body_json()
            no, st = b.get("order_no") or r[1], b.get("status")
            if st not in ("pending", "paid", "dispatched", "done", "cancelled", "refunded"):
                return self.err("状态不合法")
            o = q1("SELECT * FROM orders WHERE order_no=?", (no,))
            if not o:
                return self.err("订单不存在", 404)
            if st in ("paid", "dispatched", "done") and not o["paid_at"]:
                return self.err("该订单还没付款，不能改到这个状态")
            x("UPDATE orders SET status=?, updated_at=? WHERE order_no=?", (st, now_str(), no))
            log("admin_order_status", "%s -> %s" % (no, st))
            return self.ok({"order": get_order(no)})

        if len(r) == 3 and r[0] == "orders" and r[2] == "dispatch" and method == "POST":
            b = self.body_json()
            no = b.get("order_no") or r[1]
            worker = (b.get("worker") or "").strip()
            o = q1("SELECT * FROM orders WHERE order_no=?", (no,))
            if not o:
                return self.err("订单不存在", 404)
            if not o["paid_at"]:
                return self.err("未付款的订单不能派单")
            if not worker:
                return self.err("请填写接单的打手")
            x("UPDATE orders SET worker=?, status='dispatched', updated_at=? WHERE order_no=?", (worker, now_str(), no))
            d = q1("SELECT id FROM dispatches WHERE order_no=?", (no,))
            if d:
                x("UPDATE dispatches SET worker=?, status='dispatched', updated_at=? WHERE order_no=?", (worker, now_str(), no))
            else:
                x(
                    "INSERT INTO dispatches(order_no,worker,status,created_at,updated_at) VALUES(?,?,?,?,?)",
                    (no, worker, "dispatched", now_str(), now_str()),
                )
            log("dispatch", "%s -> %s" % (no, worker))
            notify_async("🎯 订单已派单", "订单号 %s\n接单人 %s" % (no, worker))
            return self.ok({"order": get_order(no)})

        if len(r) == 3 and r[0] == "orders" and r[2] == "refund" and method == "POST":
            b = self.body_json()
            try:
                refund_order(b.get("order_no") or r[1], b.get("reason", ""))
            except ValueError as e:
                return self.err(str(e))
            return self.ok()

        if r == ["dispatches"] and method == "GET":
            return self.ok({"list": q("SELECT * FROM dispatches ORDER BY id DESC LIMIT 200")})

        # --- 付款凭证审核
        if r == ["proofs"] and method == "GET":
            st = qs.get("status") or ""
            sql = "SELECT * FROM proofs WHERE 1=1"
            args = []
            if st:
                sql += " AND status=?"
                args.append(st)
            sql += " ORDER BY id DESC LIMIT 200"
            rows = q(sql, args)
            for row in rows:
                row["flags"] = json.loads(row["flags"] or "[]")
            pend = q1("SELECT COUNT(*) c FROM proofs WHERE status='pending'")["c"]
            return self.ok({"list": rows, "pending": pend})

        if len(r) == 3 and r[0] == "proofs" and r[2] == "review" and method == "POST":
            b = self.body_json()
            try:
                review_proof(int(r[1]), b.get("action") or "pass", b.get("note", ""))
            except ValueError as e:
                return self.err(str(e))
            return self.ok()

        # --- 分类
        if r == ["categories"] and method == "GET":
            return self.ok({"list": q("SELECT * FROM categories ORDER BY sort,id")})
        if r == ["categories"] and method == "POST":
            b = self.body_json()
            if not (b.get("name") or "").strip():
                return self.err("分类名不能为空")
            cid = x("INSERT INTO categories(name,sort) VALUES(?,?)", (b["name"].strip(), int(b.get("sort") or 0)))
            return self.ok({"id": cid})
        if len(r) == 2 and r[0] == "categories" and method == "PUT":
            b = self.body_json()
            x("UPDATE categories SET name=?, sort=? WHERE id=?", (b.get("name"), int(b.get("sort") or 0), int(r[1])))
            return self.ok()
        if len(r) == 2 and r[0] == "categories" and method == "DELETE":
            x("DELETE FROM categories WHERE id=?", (int(r[1]),))
            return self.ok()

        # --- 商品
        if r == ["products"] and method == "GET":
            rows = q("SELECT * FROM products ORDER BY sort DESC, id DESC")
            for row in rows:
                row["options"] = json.loads(row["options"] or "[]")
            return self.ok({"list": rows, "categories": q("SELECT * FROM categories ORDER BY sort,id")})
        if r == ["products"] and method == "POST":
            b = self.body_json()
            if not (b.get("name") or "").strip():
                return self.err("商品名不能为空")
            opts = b.get("options")
            if isinstance(opts, str):
                try:
                    opts = json.loads(opts)
                except Exception:
                    opts = []
            pid = x(
                """INSERT INTO products(category_id,name,type,price,stock,unit,cover,description,options,status,sort,created_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    b.get("category_id") or None,
                    b["name"].strip(),
                    b.get("type") or "service",
                    money(b.get("price")),
                    int(b.get("stock", -1)),
                    b.get("unit", ""),
                    b.get("cover", ""),
                    b.get("description", ""),
                    json.dumps(opts or [], ensure_ascii=False),
                    1 if b.get("status", 1) else 0,
                    int(b.get("sort") or 0),
                    now_str(),
                ),
            )
            log("product_add", b["name"])
            return self.ok({"id": pid})
        if len(r) == 2 and r[0] == "products" and method == "PUT":
            b = self.body_json()
            opts = b.get("options", [])
            if isinstance(opts, str):
                try:
                    opts = json.loads(opts)
                except Exception:
                    opts = []
            x(
                """UPDATE products SET category_id=?,name=?,type=?,price=?,stock=?,unit=?,cover=?,description=?,options=?,status=?,sort=? WHERE id=?""",
                (
                    b.get("category_id") or None,
                    b.get("name"),
                    b.get("type") or "service",
                    money(b.get("price")),
                    int(b.get("stock", -1)),
                    b.get("unit", ""),
                    b.get("cover", ""),
                    b.get("description", ""),
                    json.dumps(opts or [], ensure_ascii=False),
                    1 if b.get("status", 1) else 0,
                    int(b.get("sort") or 0),
                    int(r[1]),
                ),
            )
            return self.ok()
        if len(r) == 2 and r[0] == "products" and method == "DELETE":
            x("DELETE FROM products WHERE id=?", (int(r[1]),))
            return self.ok()

        # --- 公告
        if r == ["announcements"] and method == "GET":
            return self.ok({"list": q("SELECT * FROM announcements ORDER BY pinned DESC, id DESC")})
        if r == ["announcements"] and method == "POST":
            b = self.body_json()
            if not (b.get("title") or "").strip():
                return self.err("标题不能为空")
            aid = x(
                "INSERT INTO announcements(title,content,pinned,status,created_at) VALUES(?,?,?,?,?)",
                (b["title"].strip(), b.get("content", ""), 1 if b.get("pinned") else 0, 1, now_str()),
            )
            if b.get("push"):
                notify_async("📢 " + b["title"], b.get("content", ""))
            return self.ok({"id": aid})
        if len(r) == 2 and r[0] == "announcements" and method == "PUT":
            b = self.body_json()
            x(
                "UPDATE announcements SET title=?, content=?, pinned=?, status=? WHERE id=?",
                (b.get("title"), b.get("content", ""), 1 if b.get("pinned") else 0, 1 if b.get("status", 1) else 0, int(r[1])),
            )
            return self.ok()
        if len(r) == 2 and r[0] == "announcements" and method == "DELETE":
            x("DELETE FROM announcements WHERE id=?", (int(r[1]),))
            return self.ok()

        # --- 用户
        if r == ["users"] and method == "GET":
            return self.ok(
                {
                    "list": q(
                        """SELECT u.id,u.username,u.phone,u.member_level,u.afdian_id,u.created_at,
                                  (SELECT COUNT(*) FROM orders o WHERE o.user_id=u.id) orders,
                                  (SELECT COALESCE(SUM(total),0) FROM orders o WHERE o.user_id=u.id AND o.status IN ('paid','dispatched','done')) spent
                           FROM users u WHERE u.role='user' ORDER BY u.id DESC"""
                    )
                }
            )

        # --- 爱发电
        if r == ["afdian"] and method == "GET":
            return self.ok(
                {
                    "list": q("SELECT * FROM afdian_orders ORDER BY id DESC LIMIT 200"),
                    "total": q1("SELECT COALESCE(SUM(amount),0) v FROM afdian_orders")["v"],
                }
            )
        if r == ["afdian", "sync"] and method == "POST":
            try:
                n = afdian_query_orders()
            except Exception as e:  # noqa
                return self.err(str(e))
            return self.ok({"count": n})

        # --- 设置
        if r == ["settings"] and method == "GET":
            s = get_settings()
            for k in ("epay_key", "wx_apiv3_key", "ali_private_key", "afdian_token"):
                if s.get(k):
                    s[k] = "******"
            return self.ok({"settings": s})
        if r == ["settings"] and method == "POST":
            b = self.body_json()
            allowed = set(DEFAULT_SETTINGS.keys())
            for k, v in b.items():
                if k in allowed and v != "******":
                    set_setting(k, v)
            log("settings_update", ",".join(b.keys()))
            return self.ok()

        # --- 通知推送
        if r == ["notify"] and method == "POST":
            b = self.body_json()
            title = (b.get("title") or "俱乐部通知").strip()
            content = (b.get("content") or "").strip()
            if not content:
                return self.err("通知内容不能为空")
            pushed = push_notify(title, content)
            if b.get("save"):
                x(
                    "INSERT INTO announcements(title,content,pinned,status,created_at) VALUES(?,?,?,?,?)",
                    (title, content, 1 if b.get("pinned") else 0, 1, now_str()),
                )
            return self.ok({"pushed": pushed})

        # --- 日志
        if r == ["logs"] and method == "GET":
            return self.ok({"list": q("SELECT * FROM logs ORDER BY id DESC LIMIT 200")})

        return self.err("后台接口不存在", 404)

    def log_message(self, fmt, *args):
        if os.environ.get("CLUB_VERBOSE"):
            sys.stderr.write("%s - %s\n" % (now_str(), fmt % args))


def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def main():
    init_db()
    ip = lan_ip()
    print("=" * 56)
    print("  俱乐部系统已启动")
    print("  电脑访问： http://127.0.0.1:%d" % PORT)
    print("  手机访问： http://%s:%d  （同一 WiFi 下）" % (ip, PORT))
    print("  后台入口： http://127.0.0.1:%d/#/admin   （admin / admin888）" % PORT)
    print("=" * 56)
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    srv.daemon_threads = True
    # 无盘环境（云函数）下定时把 data 打包回传对象存储
    try:
        import statesync
        statesync.start_autosave(DATA)
    except Exception as _e:  # noqa
        print("[statesync] 自动备份未启用：%s" % _e)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")


if __name__ == "__main__":
    main()