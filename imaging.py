# -*- coding: utf-8 -*-
"""
凭证截图取证（纯标准库，不依赖 Pillow）

能做：
- 格式 / 尺寸识别
- EXIF、PNG 文本块里的软件指纹（Photoshop、美图、剪辑软件等）
- JPEG 量化表估算压缩质量（二次保存痕迹）
- 多 APP 段（编辑器二次保存常出现）
- 文件哈希（同一张图重复提交直接拒绝）

做不到的（必须人工确认）：
- 像素级 P 图（克隆修复、局部涂抹）的精确识别
"""
import hashlib
import struct

SUSPECT_SOFTWARE = [
    "photoshop", "adobe", "lightroom", "gimp", "affinity", "pixlr",
    "美图", "meitu", "snapseed", "picsart", "canva", "稿定", "创客贴",
    "剪映", "jianying", "capcut", "paint", "画图", "screenshot", "截图工具",
]


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def sniff(data):
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return "unknown"


# ---------------------------------------------------------------- JPEG
def _jpeg_parse(data):
    i = 2
    w = h = 0
    dqt = []
    apps = []
    quality = None
    ifd_text = ""
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7 or marker == 0xFF:
            i += 2
            continue
        if marker == 0xDA:  # 进入压缩数据
            break
        seglen = int.from_bytes(data[i + 2:i + 4], "big")
        if seglen < 2:
            break
        seg = data[i + 4:i + 2 + seglen]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3):
            if len(seg) >= 5:
                h = int.from_bytes(seg[1:3], "big")
                w = int.from_bytes(seg[3:5], "big")
        elif marker == 0xDB:
            dqt.extend(seg)
        elif 0xE0 <= marker <= 0xEF:
            apps.append(seg)
            if marker == 0xE1:
                ifd_text += _exif_text(seg)
        i += 2 + seglen
    if dqt:
        vals = [b for b in dqt if b > 0]
        if vals:
            avg = sum(vals) / float(len(vals))
            # 经验映射：质量越高，量化值越小
            quality = max(1, min(100, int(round(100 - avg * 5.5))))
    return {"width": w, "height": h, "quality": quality, "app_count": len(apps), "exif": ifd_text}


def _exif_text(seg):
    """从 APP1(EXIF) 里抓 Software / DateTime / Make / Model 文本"""
    try:
        if not seg.startswith(b"Exif\x00\x00"):
            return ""
        tiff = seg[6:]
        endian = "<" if tiff[:2] == b"II" else ">"
        ifdoff = struct.unpack(endian + "I", tiff[4:8])[0]
        count = struct.unpack(endian + "H", tiff[ifdoff:ifdoff + 2])[0]
        out = []
        for n in range(count):
            base = ifdoff + 2 + n * 12
            if base + 12 > len(tiff):
                break
            tag = struct.unpack(endian + "H", tiff[base:base + 2])[0]
            if tag not in (0x010F, 0x0110, 0x0131, 0x0132):
                continue
            typ = struct.unpack(endian + "H", tiff[base + 2:base + 4])[0]
            cnt = struct.unpack(endian + "I", tiff[base + 4:base + 8])[0]
            if typ != 2 or cnt == 0:
                continue
            if cnt <= 4:
                raw = tiff[base + 8:base + 8 + cnt]
            else:
                off = struct.unpack(endian + "I", tiff[base + 8:base + 12])[0]
                raw = tiff[off:off + cnt]
            try:
                out.append(raw.rstrip(b"\x00").decode("utf-8", "ignore"))
            except Exception:
                pass
        return " | ".join(out)
    except Exception:
        return ""


# ---------------------------------------------------------------- PNG
def _png_parse(data):
    w = h = 0
    texts = []
    i = 8
    chunks = 0
    while i + 8 <= len(data):
        length = int.from_bytes(data[i:i + 4], "big")
        ctype = data[i + 4:i + 8]
        body = data[i + 8:i + 8 + length]
        chunks += 1
        if ctype == b"IHDR" and len(body) >= 8:
            w = int.from_bytes(body[0:4], "big")
            h = int.from_bytes(body[4:8], "big")
        elif ctype in (b"tEXt", b"iTXt", b"zTXt"):
            try:
                texts.append(body.split(b"\x00", 1)[1].decode("utf-8", "ignore")[:80])
            except Exception:
                pass
        elif ctype == b"IEND":
            break
        i += 12 + length
    return {"width": w, "height": h, "quality": None, "app_count": chunks, "exif": " | ".join(texts)}


# ---------------------------------------------------------------- 综合判断
def analyze(data):
    fmt = sniff(data)
    info = {"width": 0, "height": 0, "quality": None, "app_count": 0, "exif": ""}
    if fmt == "jpeg":
        info = _jpeg_parse(data)
    elif fmt == "png":
        info = _png_parse(data)
    elif fmt == "webp":
        try:
            info["width"] = int.from_bytes(data[30:32], "little") & 0x3FFF
            info["height"] = int.from_bytes(data[32:34], "little") & 0x3FFF
        except Exception:
            pass

    w, h = info["width"], info["height"]
    exif = info["exif"] or ""
    low = exif.lower()

    score = 0
    flags = []

    hit = [s for s in SUSPECT_SOFTWARE if s in low]
    if hit:
        score += 55
        flags.append("截图里带编辑软件信息：" + "、".join(sorted(set(hit))[:3]))

    if fmt == "jpeg" and info["quality"] is not None and info["quality"] < 70:
        score += 25
        flags.append("图片压缩质量偏低（约 %d%%），可能经过二次保存" % info["quality"])

    if w and h:
        if w < 600 or h < 700:
            score += 20
            flags.append("分辨率偏低（%dx%d），和正常手机截图不符" % (w, h))
        ratio = h / float(w)
        if ratio < 0.8 or ratio > 3.2:
            score += 15
            flags.append("长宽比异常（%.2f），疑似裁剪或拼接" % ratio)
    else:
        score += 10
        flags.append("无法解析图片尺寸")

    if fmt == "jpeg" and info["app_count"] >= 4:
        score += 10
        flags.append("JPEG 附加段偏多（%d 段），常见于编辑器二次保存" % info["app_count"])

    score = min(99, score)
    level = "low" if score < 20 else ("mid" if score < 50 else "high")

    return {
        "format": fmt,
        "width": w,
        "height": h,
        "quality": info["quality"],
        "exif": exif[:300],
        "score": score,
        "level": level,
        "flags": flags,
        "sha256": sha256(data),
        "size": len(data),
    }