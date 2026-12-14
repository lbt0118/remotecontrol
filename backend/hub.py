"""RemoteControl Hub — 反重力 Remote Control 自托管复刻的中枢。

- Agent 实例(命名机器)出站连 /ws/agent 注册,领任务,回传流式事件
- 浏览器(手机/电脑)连 /ws/browser?token=...,选实例 → 开会话 → 聊天
- token 首次启动自动生成在 backend/data/token.json
"""
import asyncio
import ipaddress
import json
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
WEB_DIR = BASE_DIR.parent / "web"
TOKEN_FILE = DATA_DIR / "token.json"


DEFAULT_KEY = "lbt0118"
CC_NAME = "Claude Code"


def load_token() -> str:
    DATA_DIR.mkdir(exist_ok=True)
    if TOKEN_FILE.exists():
        return json.loads(TOKEN_FILE.read_text(encoding="utf-8"))["token"]
    TOKEN_FILE.write_text(json.dumps({"token": DEFAULT_KEY}), encoding="utf-8")
    return DEFAULT_KEY


TOKEN = load_token()

# tailnet/局域网内免密钥:Tailscale 本身就是第一层门禁
TRUSTED_NETS = [
    ipaddress.ip_network(n)
    for n in ("100.64.0.0/10", "192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12", "127.0.0.0/8")
]


def is_trusted(ws) -> bool:
    try:
        ip = ipaddress.ip_address(ws.client.host)
    except ValueError:
        return False
    return any(ip in net for net in TRUSTED_NETS)

app = FastAPI(title="RemoteControl Hub")

# instances: name -> {"ws": WebSocket, "online": bool}
# sessions: id -> {"instance": str, "title": str, "created": float, "messages": [{"role","content"}]}
instances: dict[str, dict] = {}
sessions: dict[str, dict] = {}
browsers: list[WebSocket] = []

SESSIONS_FILE = DATA_DIR / "sessions.json"


def load_sessions():
    if SESSIONS_FILE.exists():
        for sid, s in json.loads(SESSIONS_FILE.read_text(encoding="utf-8")).items():
            sessions[sid] = s


def save_sessions():
    SESSIONS_FILE.write_text(
        json.dumps(sessions, ensure_ascii=False), encoding="utf-8")


load_sessions()


async def broadcast(payload: dict):
    dead = []
    for ws in browsers:
        try:
            await ws.send_json(payload)
        except Exception:
            dead.append(ws)
    for ws in dead:
        browsers.remove(ws)


def instance_list_payload():
    return {
        "type": "instances",
        "items": [n for n, v in instances.items() if v["online"]],
    }


app.mount("/web", StaticFiles(directory=WEB_DIR), name="web")


@app.get("/manifest.json")
async def manifest():
    return FileResponse(WEB_DIR / "manifest.json", media_type="application/manifest+json")


@app.get("/sw.js")
async def sw():
    return FileResponse(WEB_DIR / "sw.js", media_type="application/javascript")


@app.post("/api/upload")
async def upload(request: Request):
    name = Path(request.query_params.get("name", "upload.bin")).name
    data = await request.body()
    if not data:
        return JSONResponse({"error": "empty"}, status_code=400)
    out = DATA_DIR / "uploads" / f"{int(time.time())}_{name}"
    out.parent.mkdir(exist_ok=True)
    out.write_bytes(data)
    return {"path": str(out), "size": len(data)}


@app.get("/api/token")
async def get_token():
    return {"token": TOKEN}


UPDATES_DIR = DATA_DIR / "updates"


@app.get("/api/app/version")
async def app_version():
    f = UPDATES_DIR / "version.json"
    if not f.exists():
        return JSONResponse({"version_code": 0, "version_name": "0", "changelog": "", "force": False})
    return FileResponse(f, media_type="application/json")


@app.get("/api/app/apk")
async def app_apk():
    f = UPDATES_DIR / "RemoteControl.apk"
    if not f.exists():
        return JSONResponse({"error": "apk not published"}, status_code=404)
    return FileResponse(f, media_type="application/vnd.android.package-archive", filename="RemoteControl.apk")


@app.get("/")
async def index():
    return FileResponse(WEB_DIR / "index.html")


@app.websocket("/ws/agent")
async def agent_ws(ws: WebSocket):
    if not (is_trusted(ws) or ws.query_params.get("token") == TOKEN):
        await ws.close(code=4401)
        return
    await ws.accept()
    name = None
    try:
        while True:
            msg = await ws.receive_json()
            if msg.get("type") == "register":
                name = msg.get("name") or "unnamed"
                instances[name] = {"ws": ws, "online": True}
                await ws.send_json({"type": "registered", "name": name})
                await broadcast(instance_list_payload())
            elif msg.get("type") in ("cc_sessions", "cc_history"):
                await broadcast(msg)
            elif msg.get("type") == "event":
                # agent 回传: delta/tool/perm/done/error/newcc,转发给所有浏览器
                payload = {
                    "type": "event",
                    "session": msg.get("session"),
                    "kind": msg.get("kind", "delta"),
                    "text": msg.get("text", ""),
                }
                if msg.get("request_id"):
                    payload["request_id"] = msg["request_id"]
                if msg.get("new_session"):
                    payload["new_session"] = msg["new_session"]
                await broadcast(payload)
                if msg.get("kind") in ("done", "error") and msg.get("session") in sessions:
                    sess = sessions[msg["session"]]
                    role = "assistant" if msg.get("kind") == "done" else "system"
                    if msg.get("text"):
                        sess["messages"].append({"role": role, "content": msg["text"]})
                    save_sessions()
    except WebSocketDisconnect:
        pass
    finally:
        if name and instances.get(name, {}).get("ws") is ws:
            instances[name]["online"] = False
            await broadcast(instance_list_payload())


@app.websocket("/ws/browser")
async def browser_ws(ws: WebSocket):
    if not (is_trusted(ws) or ws.query_params.get("token") == TOKEN):
        await ws.close(code=4401)
        return
    await ws.accept()
    browsers.append(ws)
    await ws.send_json(instance_list_payload())
    try:
        while True:
            msg = await ws.receive_json()
            t = msg.get("type")
            if t == "list":
                await ws.send_json(instance_list_payload())
            elif t == "sessions":
                inst = msg.get("instance")
                if inst == CC_NAME:
                    agent = instances.get(CC_NAME, {}).get("ws")
                    if agent:
                        await agent.send_json({"type": "cc_sessions"})
                    else:
                        await ws.send_json({"type": "cc_sessions", "items": []})
                    continue
                items = [
                    {"id": sid, "title": s["title"], "created": s["created"]}
                    for sid, s in sessions.items() if s["instance"] == inst
                ]
                await ws.send_json({"type": "sessions", "instance": inst, "items": items})
            elif t in ("cc_history", "cc_send", "cc_approve"):
                agent = instances.get(CC_NAME, {}).get("ws")
                if agent:
                    await agent.send_json(msg)
            elif t == "create":
                inst = msg.get("instance")
                if inst not in instances or not instances[inst]["online"]:
                    await ws.send_json({"type": "error", "text": f"实例 {inst} 不在线"})
                    continue
                sid = uuid.uuid4().hex[:8]
                sessions[sid] = {
                    "instance": inst,
                    "title": msg.get("title") or f"会话 {time.strftime('%m-%d %H:%M')}",
                    "created": time.time(),
                    "messages": [],
                }
                save_sessions()
                await ws.send_json({
                    "type": "sessions", "instance": inst,
                    "items": [
                        {"id": k, "title": v["title"], "created": v["created"]}
                        for k, v in sessions.items() if v["instance"] == inst
                    ],
                })
                await ws.send_json({"type": "history", "session": sid, "messages": []})
            elif t == "history":
                sid = msg.get("session")
                sess = sessions.get(sid)
                await ws.send_json({
                    "type": "history", "session": sid,
                    "messages": sess["messages"] if sess else [],
                })
            elif t == "send":
                sid = msg.get("session")
                sess = sessions.get(sid)
                if not sess:
                    await ws.send_json({"type": "error", "text": "会话不存在"})
                    continue
                text = msg.get("text", "")
                sess["messages"].append({"role": "user", "content": text})
                agent = instances.get(sess["instance"], {}).get("ws")
                if agent is None:
                    sess["messages"].append({"role": "system", "content": "(实例已离线)"})
                    save_sessions()
                    continue
                save_sessions()
                await agent.send_json({"type": "task", "session": sid, "prompt": text})
    except WebSocketDisconnect:
        pass
    finally:
        if ws in browsers:
            browsers.remove(ws)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8090)