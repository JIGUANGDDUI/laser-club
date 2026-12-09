# Laser 俱乐部 · 点单系统

纯 Python 标准库 + SQLite + 原生前端，无第三方依赖。

- 后端：`server.py`（订单、支付、派单、会员、凭证审核）
- 截图取证：`imaging.py`
- 状态同步：`statesync.py`（可选，接阿里云 OSS 做备份）
- 前端：`web/`

## 部署

见 `部署说明.md`。容器方式：

```
docker build -t laser-club .
docker run -p 3000:3000 laser-club
```

默认管理员 `admin` / `admin888`，**上线后请立刻修改**。

## 环境变量

| 变量 | 作用 |
|---|---|
| `PORT` | 监听端口，默认 8000，容器里用 3000 |
| `CLUB_DATA_DIR` | 数据目录，默认 `./data` |
| `CLUB_OSS_*` | 可选，对象存储备份 |
