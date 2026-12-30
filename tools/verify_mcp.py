"""协议级验证：以 stdio 启动华为运动健康 MCP 服务端，真实跑一遍 MCP 握手。

不依赖 mcp/fastmcp 客户端 API，直接按 MCP stdio 传输规范发送
换行分隔的 JSON-RPC 2.0 消息，因此能独立证明服务端协议实现正确。

验证内容：
  1. initialize           -> 协商协议版本与 tools 能力
  2. notifications/initialized
  3. tools/list           -> 工具清单与输入 schema
  4. tools/call health_check        -> 不触网工具，应当成功
  5. tools/call get_recent_activities -> 无凭证时应给明确报错（而非静默/崩溃）

用法：
    python verify_mcp.py [--python <venv python>] [--cwd <upstream>]
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

# 默认从本脚本所在位置推导包内路径（Windows 虚拟环境）；也可用 --python / --cwd 覆盖。
MCP_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CWD = str(MCP_ROOT / "upstream")
DEFAULT_PYTHON = str(Path(DEFAULT_CWD) / ".venv" / "Scripts" / "python.exe")

class StdioProbe:
    """按 MCP stdio 规范与子进程对话的最小探针。"""

    def __init__(self, argv: list[str], cwd: str, env: dict[str, str]):
        self.proc = subprocess.Popen(
            argv,
            cwd=cwd,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        self._lines: queue.Queue[str | None] = queue.Queue()
        threading.Thread(target=self._pump, daemon=True).start()
        self._err_lines: list[str] = []
        threading.Thread(target=self._pump_err, daemon=True).start()

    def _pump(self) -> None:
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            self._lines.put(line)
        self._lines.put(None)

    def _pump_err(self) -> None:
        assert self.proc.stderr is not None
        for line in self.proc.stderr:
            self._err_lines.append(line.rstrip("\n"))

    def send(self, message: dict) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def read(self, timeout: float = 60.0) -> dict | None:
        deadline = time.time() + timeout
        while True:
            remaining = deadline - time.time()
            if remaining <= 0:
                raise TimeoutError("等待服务端响应超时")
            try:
                line = self._lines.get(timeout=remaining)
            except queue.Empty:
                raise TimeoutError("等待服务端响应超时") from None
            if line is None:
                return None
            line = line.strip()
            if not line:
                continue
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                # 非协议输出（例如第三方库打印的日志）忽略，继续读
                print(f"  [stdout 非 JSON，已忽略] {line[:200]}")
                continue

    def wait_for_id(self, want_id: int, timeout: float = 60.0) -> dict | None:
        deadline = time.time() + timeout
        while True:
            remaining = deadline - time.time()
            if remaining <= 0:
                raise TimeoutError(f"等待 id={want_id} 的响应超时")
            msg = self.read(timeout=remaining)
            if msg is None:
                return None
            if msg.get("id") == want_id:
                return msg
            print(f"  [跳过服务端通知] {json.dumps(msg, ensure_ascii=False)[:160]}")

    def stderr_tail(self, n: int = 25) -> str:
        return "\n".join(self._err_lines[-n:])

    def close(self) -> None:
        try:
            if self.proc.stdin:
                self.proc.stdin.close()
        except Exception:  # noqa: BLE001 - 关闭失败不影响结论
            pass
        try:
            self.proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self.proc.kill()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--python", default=DEFAULT_PYTHON)
    ap.add_argument("--cwd", default=DEFAULT_CWD)
    args = ap.parse_args()

    env = dict(os.environ)
    # Force a fresh, empty, private test location, even when already signed in.
    import uuid
    env["DSH_HW_AUTH_MODE"]="community-dpapi"
    env["LOCALAPPDATA"]=str(Path(args.cwd).resolve()/("absent-"+uuid.uuid4().hex))
    env["DSH_HW_PROBE_OFFLINE"]="1"
    env["FASTMCP_CHECK_FOR_UPDATES"]="off"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    # 明确清空凭证：本验证脚本只证明「无凭证时行为正确」
    for name in ("HTC_AUTHORIZATION", "HTC_CLIENT_ID", "HTC_COOKIE", "HTC_VERSION"):
        env.pop(name, None)

    failures: list[str] = []
    probe = StdioProbe([args.python, "-m", "src.huawei_health_mcp.server"], args.cwd, env)
    try:
        print("[1/5] initialize")
        probe.send({
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "dsh-probe", "version": "1.0.0"},
            },
        })
        init = probe.wait_for_id(1, timeout=90)
        if init is None:
            failures.append("initialize 无响应（服务端提前退出）")
            raise SystemExit(1)
        if "error" in init:
            failures.append(f"initialize 返回错误：{init['error']}")
        else:
            res = init.get("result", {})
            print(f"  协议版本 = {res.get('protocolVersion')}")
            print(f"  服务端信息 = {res.get('serverInfo')}")
            print(f"  能力 = {json.dumps(res.get('capabilities', {}), ensure_ascii=False)}")
            if "tools" not in (res.get("capabilities") or {}):
                failures.append("initialize 未声明 tools 能力")

        print("[2/5] notifications/initialized")
        probe.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

        print("[3/5] tools/list")
        probe.send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        listed = probe.wait_for_id(2, timeout=60)
        tools = []
        if listed is None or "error" in (listed or {}):
            failures.append(f"tools/list 失败：{listed}")
        else:
            tools = listed.get("result", {}).get("tools", [])
            print(f"  工具数量 = {len(tools)}")
            for t in tools:
                props = list(((t.get("inputSchema") or {}).get("properties") or {}).keys())
                print(f"    - {t['name']}({', '.join(props)})")
            expected = {"get_connector_info","check_auth_storage","diagnose_connection","open_auth_manager","get_auth_progress",
                "health_check", "get_recent_activities", "get_activity_detail",
                "auth_status", "get_training_coverage", "get_activity_quality", "get_activity_splits",
                "get_training_summary", "get_session_metrics",
                "get_training_period_summary", "get_training_period_comparison",
                "get_training_weekly_trend", "get_training_weekly_trend_delta",
                "get_sleep_records", "get_resting_heart_rate", "get_hrv_stats",
                "get_athletic_performance", "get_personal_bests",
            }
            missing = expected - {t["name"] for t in tools}
            if missing:
                failures.append(f"缺少预期工具：{sorted(missing)}")
            extra = {t["name"] for t in tools} - expected
            if len(tools)!=23 or extra:
                failures.append("工具数量或列表与 2.1.0 不符")
            if extra:
                print(f"  [提示] 额外工具：{sorted(extra)}")

        print("[4/5] tools/call health_check（不触网）")
        probe.send({
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "health_check", "arguments": {}},
        })
        call = probe.wait_for_id(3, timeout=60)
        if call is None or "error" in (call or {}):
            failures.append(f"health_check 调用失败：{call}")
        else:
            content = call.get("result", {}).get("content", [])
            text = "".join(c.get("text", "") for c in content if c.get("type") == "text")
            print(f"  返回 = {text}")
            if call.get("result", {}).get("isError"):
                failures.append("health_check 被标记为错误")

        probe.send({"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"auth_status","arguments":{}}})
        auth = probe.wait_for_id(5, timeout=30)
        if not auth or "missing" not in json.dumps(auth.get("result", {})) or auth.get("result", {}).get("isError"):
            failures.append("auth_status 未正确报告缺失授权")
        for i,(tool,expected_state) in enumerate([("get_connector_info","2.1.0"),("get_auth_progress","idle"),("open_auth_manager","confirmation_required"),("diagnose_connection","missing"),("check_auth_storage","offline_test")],6):
            probe.send({"jsonrpc":"2.0","id":i,"method":"tools/call","params":{"name":tool,"arguments":{}}})
            reply=(probe.wait_for_id(i,timeout=30) or {}).get("result",{})
            if reply.get("isError") or expected_state not in json.dumps(reply):
                failures.append(tool+" 离线响应不符合预期")
        print("[5/5] tools/call get_recent_activities（无凭证，应给出明确报错）")
        probe.send({
            "jsonrpc": "2.0", "id": 4, "method": "tools/call",
            "params": {"name": "get_recent_activities", "arguments": {"limit": 1}},
        })
        call2 = probe.wait_for_id(4, timeout=90)
        if call2 is None:
            failures.append("get_recent_activities 无响应")
        elif "error" in call2:
            failures.append("未得到预期的工具级凭证错误")
            print(f"  JSON-RPC 错误 = {json.dumps(call2['error'], ensure_ascii=False)[:300]}")
        else:
            result = call2.get("result", {})
            text = "".join(c.get("text", "") for c in result.get("content", []) if c.get("type") == "text")
            print("  测试环境隔离真实授权，拒绝未登录查询是预期结果。")
            if not result.get("isError"):
                failures.append("无凭证时 get_recent_activities 未标记为错误")
            if "manage-auth.cmd" not in text:
                failures.append("未收到公开版预期授权提示")
    finally:
        probe.close()
        # Do not print server logs, arguments or credentials.

    print("\n" + "=" * 60)
    if failures:
        print("验证结果：失败")
        for f in failures:
            print("  - " + f)
        return 1
    print("验证结果：全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
