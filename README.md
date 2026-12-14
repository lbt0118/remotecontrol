# RemoteControl — 反重力 Remote Control 自托管复刻

复刻 Google Antigravity 的远程控制形态:被控机跑 agent 实例,任意浏览器(手机可装主屏)
打开 Dashboard,选机器实例 → 开会话 → 下发任务 → 实时看流式输出。

## 架构

```
手机/电脑浏览器 ──ws──> Hub (FastAPI, 0.0.0.0:8090) <──ws── Agent (被控机 daemon)
                                                  Agent ──http──> Strata (127.0.0.1:8080, OpenAI 兼容)
```

- `backend/hub.py` — 中枢:注册实例、转发任务、广播流式事件、唯一密钥鉴权(8 位无混淆字符,生成在 `backend/data/token.json`)
- `backend/agent.py` — 被控机实例:注册机器名,收任务调本地 LLM 流式回传,断线自动重连
- `web/index.html` — 移动端优先的单文件 Dashboard,已带 PWA(manifest+sw),浏览器「添加到主屏」即成 App
- `android/` — 安卓壳 App(WebView):首输「服务器地址 + 唯一密钥」,之后直连;`build_apk.bat` 用
  D:\Dev\Android\Sdk(34)+ JDK17 手工工具链构建,产物 `android/RemoteControl.apk`(debug 签名)

## 启动

1. `start_hub.bat` — 起 hub 并自动带密钥打开浏览器
2. `start_agent.bat` — 起 agent(机器名 workstation)
3. 手机同 Wi-Fi:装 `android/RemoteControl.apk`(或浏览器开 `http://<工作站IP>:8090`),
   输入服务器地址 `192.168.31.220:8090` + 唯一密钥(`backend/data/token.json`),一次输入永久记住

外网访问:hub 绑 0.0.0.0,套 frp 即可(可复用 D:\stzb-tunnel 的 ChmlFrp:hn.frp.one,
在面板新建一条 → 本机 8090 的 TCP 隧道后,把代理段抄进 frpc.ini 重启 frpc),密钥就是唯一门禁。

## 环境变量(agent.py)

- `RC_HUB_URL` 默认 `ws://127.0.0.1:8090/ws/agent`
- `RC_LLM_BASE` 默认 `http://127.0.0.1:8080/v1`(自动取第一个模型)

## 后续(对照反重力)

- PWA manifest + 推送通知(任务完成/需要输入时提醒)
- 多实例管理、会话持久化(现在纯内存)
- 工具执行(shell/文件)与审批流,而不只是聊天
- 前端换 React/Vite