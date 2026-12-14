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
import websockets

HUB_URL = os.environ.get("RC_HUB_URL", "ws://127.0.0.1:8090/ws/agent")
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


async def main():
    name = sys.argv[1] if len(sys.argv) > 1 else socket.gethostname()
    token = load_token()
    url = f"{HUB_URL}?token={token}"
    histories: dict[str, list] = {}
    while True:
        try:
            async with websockets.connect(url, max_size=None) as ws:
                await ws.send(json.dumps({"type": "register", "name": name}))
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
                    if msg.get("type") == "task":
                        asyncio.create_task(
                            run_task(ws, msg["session"], msg["prompt"], histories, model)
                        )
        except Exception as e:
            print(f"[agent] 断线({e}),5 秒后重连...", flush=True)
            await asyncio.sleep(5)


if __name__ == "__main__":
    asyncio.run(main())