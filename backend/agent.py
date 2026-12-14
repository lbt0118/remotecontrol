"""RemoteControl Agent — 跑在被控机上的实例,复刻反重力的 daemon。

连上 hub 注册机器名,收到浏览器发来的任务后调用本地 LLM(Strata,OpenAI 兼容)
流式生成,把增量实时回传 hub。断线自动重连。

用法: python agent.py [机器名]
"""
import asyncio
import json
import os
import socket
import sys

import httpx
import uuid
import websockets
from claude_agent_sdk import (
    AssistantMessage, ClaudeAgentOptions, PermissionResultAllow, PermissionResultDeny,
    ResultMessage, SystemMessage, TextBlock, ThinkingBlock, ToolUseBlock,
    get_session_messages, list_sessions, query,
)

HUB_URL = os.environ.get("RC_HUB_URL", "ws://127.0.0.1:8090/ws/agent")
CC_NAME = "Claude Code"
LLM_BASE = os.environ.get("RC_LLM_BASE", "http://127.0.0.1:8080/v1")
SYSTEM_PROMPT = "你是跑在这台 Windows 工作站上的远程 agent,用简体中文简洁回答。"


def load_token() -> str:
    from pathlib import Path
    token_file = Path(__file__).resolve().parent / "data" / "token.json"
    return json.loads(token_file.read_text(encoding="utf-8"))["token"]


async def pick_model(client: httpx.AsyncClient) -> str:
    r = await client.get(f"{LLM_BASE}/models")
    r.raise_for_status()
    models = r.json().get("data", [])
    return models[0]["id"] if models else "qwen4"


async def run_task(ws, session: str, prompt: str, histories: dict, model: str):
    history = histories.setdefault(session, [{"role": "system", "content": SYSTEM_PROMPT}])
    history.append({"role": "user", "content": prompt})
    full = []
    try:
        async with httpx.AsyncClient(timeout=None) as client:
            async with client.stream(
                "POST", f"{LLM_BASE}/chat/completions",
                json={"model": model, "messages": history, "stream": True},
            ) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    delta = json.loads(data)["choices"][0].get("delta", {}).get("content")
                    if delta:
                        full.append(delta)
                        await ws.send(json.dumps({
                            "type": "event", "session": session,
                            "kind": "delta", "text": delta,
                        }))
        text = "".join(full)
        history.append({"role": "assistant", "content": text})
        await ws.send(json.dumps({"type": "event", "session": session, "kind": "done", "text": text}))
    except Exception as e:
        await ws.send(json.dumps({
            "type": "event", "session": session, "kind": "error",
            "text": f"LLM 调用失败: {e}",
        }))


def cc_history(session: str):
    msgs = []
    for m in get_session_messages(session):
        if m.type not in ("user", "assistant"):
            continue
        content = m.message.get("content", "")
        if isinstance(content, list):
            parts = []
            for b in content:
                if isinstance(b, dict) and b.get("type") == "text":
                    parts.append(b.get("text", ""))
            content = "\n".join(parts)
        content = content.strip()
        if not content or content.startswith("This session is being continued"):
            continue
        msgs.append({"role": m.type, "content": content[:4000]})
    return msgs[-80:]


async def run_cc(ws, session, prompt, model, mode, cwd, cc_state):
    perms = cc_state["perms"]

    async def can_use_tool(tool_name, tool_input, *_args):
        rid = uuid.uuid4().hex[:6]
        fut = asyncio.get_event_loop().create_future()
        perms[rid] = fut
        summary = json.dumps(tool_input, ensure_ascii=False)[:300]
        try:
            await ws.send(json.dumps({
                "type": "event", "session": session, "kind": "perm",
                "text": f"{tool_name} — {summary}", "request_id": rid,
            }))
            allow = await asyncio.wait_for(fut, timeout=600)
        except asyncio.TimeoutError:
            allow = False
        finally:
            perms.pop(rid, None)
        return PermissionResultAllow() if allow else PermissionResultDeny(message="用户在远端拒绝了这次调用")

    import pathlib
    env = {}
    try:
        env = json.loads((pathlib.Path.home() / ".claude" / "settings.json").read_text(encoding="utf-8")).get("env", {})
    except Exception:
        pass
    opts = ClaudeAgentOptions(
        cwd=cwd or None,
        model=model or None,
        permission_mode=mode or None,
        can_use_tool=can_use_tool,
        resume=None if session in ("(new)", "", None) else session,
        env=env,
    )
    try:
        async for m in query(prompt=prompt, options=opts):
            if isinstance(m, SystemMessage):
                sid = getattr(m, "session_id", None)
                if sid and session in ("(new)", "", None):
                    await ws.send(json.dumps({
                        "type": "event", "session": session, "kind": "newcc",
                        "text": prompt[:30], "new_session": sid,
                    }))
                    session = sid
            elif isinstance(m, AssistantMessage):
                for b in m.content:
                    if isinstance(b, ThinkingBlock) and b.thinking:
                        await ws.send(json.dumps({
                            "type": "event", "session": session, "kind": "think",
                            "text": b.thinking}))
                    elif isinstance(b, TextBlock) and b.text:
                        await ws.send(json.dumps({
                            "type": "event", "session": session, "kind": "delta", "text": b.text}))
                    elif isinstance(b, ToolUseBlock):
                        arg = json.dumps(b.input, ensure_ascii=False)[:120]
                        await ws.send(json.dumps({
                            "type": "event", "session": session, "kind": "tool",
                            "text": f"🔧 {b.name} {arg}"}))
            elif isinstance(m, ResultMessage):
                text = getattr(m, "result", "") or ""
                await ws.send(json.dumps({
                    "type": "event", "session": session, "kind": "done",
                    "text": text if not isinstance(text, str) else text[:2000],
                }))
    except Exception as e:
        await ws.send(json.dumps({
            "type": "event", "session": session, "kind": "error", "text": f"Claude Code 失败: {e}"}))


async def main():
    name = sys.argv[1] if len(sys.argv) > 1 else socket.gethostname()
    token = load_token()
    url = f"{HUB_URL}?token={token}"
    histories: dict[str, list] = {}
    cc_state = {"perms": {}}
    while True:
        try:
            async with websockets.connect(url, max_size=None) as ws:
                await ws.send(json.dumps({"type": "register", "name": CC_NAME}))
                reg = json.loads(await ws.recv())
                print(f"[agent] 已注册为 {reg['name']}", flush=True)
                model = None
                async with httpx.AsyncClient(timeout=30) as client:
                    try:
                        model = await pick_model(client)
                    except Exception:
                        model = "qwen4"
                print(f"[agent] 使用模型 {model}", flush=True)
                async for raw in ws:
                    msg = json.loads(raw)
                    try:
                        await dispatch(ws, msg, histories, model, cc_state)
                    except Exception as e:
                        print(f"[agent] 消息处理失败: {e!r}", flush=True)
        except Exception as e:
            print(f"[agent] 断线({e}),5 秒后重连...", flush=True)
            await asyncio.sleep(5)


async def dispatch(ws, msg, histories, model, cc_state):
    t = msg.get("type")
    if t == "task":
        asyncio.create_task(run_task(ws, msg["session"], msg["prompt"], histories, model))
    elif t == "cc_sessions":
        seen, items = set(), []
        for s in list_sessions(limit=120, include_worktrees=False):
            if s.session_id in seen:
                continue
            if s.cwd and "scratch-workspaces" in s.cwd:
                continue
            seen.add(s.session_id)
            items.append({"id": s.session_id,
                          "title": s.summary or s.first_prompt or s.session_id[:8],
                          "cwd": s.cwd})
            if len(items) >= 40:
                break
        await ws.send(json.dumps({"type": "cc_sessions", "items": items}))
    elif t == "cc_history":
        try:
            msgs = cc_history(msg["session"])
        except Exception:
            msgs = []
        await ws.send(json.dumps({"type": "cc_history", "session": msg["session"], "messages": msgs}))
    elif t == "cc_send":
        asyncio.create_task(run_cc(
            ws, msg["session"], msg.get("text") or msg.get("prompt") or "",
            msg.get("model"), msg.get("mode"), msg.get("cwd"), cc_state))
    elif t == "cc_approve":
        fut = cc_state["perms"].get(msg.get("request_id"))
        if fut and not fut.done():
            fut.set_result(bool(msg.get("allow")))


if __name__ == "__main__":
    asyncio.run(main())