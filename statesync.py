"""把 data 目录同步到阿里云 OSS（云函数这类无盘环境用）。

不配环境变量就完全不启用，本地运行时零影响。
需要的环境变量：
    CLUB_OSS_ENDPOINT   oss-cn-hangzhou.aliyuncs.com
    CLUB_OSS_BUCKET     你的 bucket 名
    CLUB_OSS_AK         阿里云 AccessKey ID
    CLUB_OSS_SK         阿里云 AccessKey Secret
    CLUB_OSS_KEY        可选，默认 club_state.tar.gz
    CLUB_SYNC_INTERVAL  可选，自动回传间隔秒数，默认 120

设计取舍：整目录打成一个 tar.gz 传，冷启动时再拉回来解压。
对象存储只当"外挂硬盘"，代价是两次请求之间的新数据可能丢，
对日单量几十的俱乐部够用，真要严格一致请换云数据库。
"""

import base64
import hashlib
import hmac
import io
import os
import tarfile
import threading
import time
import urllib.request
from datetime import datetime
from email.utils import formatdate

ENDPOINT = (os.environ.get("CLUB_OSS_ENDPOINT") or "").strip().replace("https://", "").replace("http://", "")
BUCKET = (os.environ.get("CLUB_OSS_BUCKET") or "").strip()
AK = (os.environ.get("CLUB_OSS_AK") or "").strip()
SK = (os.environ.get("CLUB_OSS_SK") or "").strip()
KEY = (os.environ.get("CLUB_OSS_KEY") or "club_state.tar.gz").strip()
INTERVAL = int(os.environ.get("CLUB_SYNC_INTERVAL") or "120")

_last_hash = {"v": ""}


def enabled():
    return all([ENDPOINT, BUCKET, AK, SK])


def _sign(verb, content_type, date, resource):
    string_to_sign = "\n".join([verb, "", content_type or "", date, resource])
    digest = hmac.new(SK.encode(), string_to_sign.encode("utf-8"), hashlib.sha1).digest()
    return base64.b64encode(digest).decode()


def _url():
    return "https://%s.%s/%s" % (BUCKET, ENDPOINT, KEY)


def _resource():
    return "/%s/%s" % (BUCKET, KEY)


def _request(verb, data=None, content_type="application/octet-stream", timeout=20):
    date = formatdate(usegmt=True)
    headers = {
        "Date": date,
        "Authorization": "OSS %s:%s" % (AK, _sign(verb, content_type, date, _resource())),
    }
    if data is not None:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(_url(), data=data, headers=headers, method=verb)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _pack(data_dir):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name in ("club.db", "proofs"):
            path = os.path.join(data_dir, name)
            if os.path.exists(path):
                tar.add(path, arcname=name)
    return buf.getvalue()


def _unpack(data_dir, blob):
    os.makedirs(data_dir, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
        for m in tar.getmembers():
            # 只允许 club.db 和 proofs/ 下的内容，避免路径穿越
            top = m.name.split("/")[0]
            if top not in ("club.db", "proofs"):
                continue
            if ".." in m.name:
                continue
        tar.extractall(data_dir)


def restore(data_dir):
    """冷启动时把上次的状态拉回来；没有配置或没有备份就跳过。"""
    if not enabled():
        print("[statesync] 未配置 OSS，使用本地磁盘")
        return False
    if os.path.exists(os.path.join(data_dir, "club.db")):
        print("[statesync] 本地已有数据库，跳过还原")
        return False
    try:
        blob = _request("GET", timeout=20)
        if not blob:
            return False
        _unpack(data_dir, blob)
        print("[statesync] 已从 OSS 还原 (%d 字节)" % len(blob))
        return True
    except Exception as e:  # 首次部署时对象不存在是正常的
        print("[statesync] 还原失败（可能还没有备份）：%s" % e)
        return False


def save(data_dir):
    if not enabled():
        return False
    try:
        blob = _pack(data_dir)
        h = hashlib.sha256(blob).hexdigest()
        if h == _last_hash["v"]:
            return True
        _request("PUT", data=blob, content_type="application/gzip", timeout=30)
        _last_hash["v"] = h
        print("[statesync] 已回传 %d 字节" % len(blob))
        return True
    except Exception as e:
        print("[statesync] 回传失败：%s" % e)
        return False


def _loop(data_dir, interval):
    while True:
        time.sleep(interval)
        save(data_dir)


def start_autosave(data_dir):
    if not enabled():
        print("[statesync] 未配置 OSS，不启用自动备份")
        return False
    t = threading.Thread(target=_loop, args=(data_dir, INTERVAL), daemon=True)
    t.start()
    print("[statesync] 自动备份已启用，每 %d 秒一次" % INTERVAL)
    return True