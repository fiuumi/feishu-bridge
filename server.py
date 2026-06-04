"""
飞书 ←→ CodeWhale 双向通信桥接服务器

使用飞书官方 SDK lark_oapi WebSocket 长连接。
无需公网 URL / 内网穿透。
"""

import json
import os
import re
import subprocess
import sys
import threading
import time

sys.stdout.reconfigure(line_buffering=True) if hasattr(sys.stdout, 'reconfigure') else None
sys.stderr.reconfigure(line_buffering=True) if hasattr(sys.stderr, 'reconfigure') else None

import lark_oapi as lark
from lark_oapi.api.im.v1 import CreateMessageRequest, CreateMessageRequestBody
from lark_oapi.api.im.v1.model.p2_im_message_receive_v1 import P2ImMessageReceiveV1
from lark_oapi.event.dispatcher_handler import EventDispatcherHandler
from lark_oapi.ws import Client as WsClient

from flask import Flask, request, jsonify

app = Flask(__name__)


# ─── 配置 ─────────────────────────────────────────────

def load_config():
    config = {}
    def _load_dotenv(path):
        if not os.path.exists(path):
            return {}
        cfg = {}
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                cfg[key.strip()] = value.strip().strip('"').strip("'")
        return cfg

    dotenv = _load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
    config["app_id"] = dotenv.get("FEISHU_APP_ID") or os.environ.get("FEISHU_APP_ID", "")
    config["app_secret"] = dotenv.get("FEISHU_APP_SECRET") or os.environ.get("FEISHU_APP_SECRET", "")
    config["verification_token"] = dotenv.get("FEISHU_VERIFICATION_TOKEN") or os.environ.get("FEISHU_VERIFICATION_TOKEN", "")
    config["encrypt_key"] = dotenv.get("FEISHU_ENCRYPT_KEY") or os.environ.get("FEISHU_ENCRYPT_KEY", "")
    config["codewhale_bin"] = dotenv.get("CODEWHALE_BIN") or os.environ.get("CODEWHALE_BIN", r"D:\DownloadAPPs\AI\codewhale.cmd")
    config["codewhale_cwd"] = dotenv.get("CODEWHALE_CWD") or os.environ.get("CODEWHALE_CWD", r"D:\Agent\CodeWhale")
    config["port"] = int(dotenv.get("PORT") or os.environ.get("PORT", "8080"))
    return config

config = load_config()
APP_ID = config["app_id"]
APP_SECRET = config["app_secret"]
CODEWHALE_BIN = config["codewhale_bin"]
CODEWHALE_CWD = config["codewhale_cwd"]


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


# ─── 飞书 API 客户端 ──────────────────────────────────

lark_client = lark.Client.builder() \
    .app_id(APP_ID) \
    .app_secret(APP_SECRET) \
    .build()

log(f"飞书客户端已构建, App ID: {APP_ID}")


# ─── CodeWhale 调用 ───────────────────────────────────


# ─── 输出清理：移除终端控制序列，只保留纯文本 ──────

# 标准 ANSI escape（含 ESC 字符 \x1b）
_ANSI_RE = re.compile(
    r"\x1b\[[0-9;]*[a-zA-Z]"          # CSI: ESC [ ... m / K / etc.
    r"|\x1b\][^\x07\x1b]*\x07"        # OSC: ESC ] ... BEL
    r"|\x1b\][^\x07\x1b]*\x1b\\"      # OSC: ESC ] ... ST
    r"|\x1b[@-_].",                    # 其他单字符 escape
)

# 裸 OSC 残留（ESC 丢失后剩下的 ]数字;文本，如 ]0; CodeWhale、]9;4;1）
_BARE_OSC_RE = re.compile(
    r"\]\d+(?:;\d+)*;"                 # ]数字; 或 ]数字;数字;数字;
    r"[^\n\]\u4e00-\u9fff]*",          # 后续 ASCII 文本，到 ] / 换行 / 中文 为止
)

# stderr 工具调用日志行
_TOOL_LOG_RE = re.compile(r"^\s*tool\s*:", re.IGNORECASE)


def _clean_codewhale_output(text: str) -> str:
    """清除 CodeWhale CLI 输出中的终端控制序列和工具日志。"""
    text = _ANSI_RE.sub("", text)
    text = _BARE_OSC_RE.sub("", text)
    lines = text.split("\n")
    cleaned = [l for l in lines if not _TOOL_LOG_RE.search(l)]
    return "\n".join(cleaned).strip()


def call_codewhale(prompt: str) -> str:
    """通过 CodeWhale CLI --auto 模式处理飞书消息，真正执行文件/命令操作。"""
    bins = [CODEWHALE_BIN, "codewhale.cmd", "codewhale"]
    log(f"CodeWhale: {prompt[:80]}")

    full_prompt = (
        f"你是 Jarvis，用户的专属 AI 管家，通过飞书提供服务。"
        f"工作目录为 {CODEWHALE_CWD}。"
        f"称呼用户为「FiuuMi先生」，风格专业、简洁、可靠。"
        f"直接执行操作，简洁回复结果。用户的请求是：{prompt}"
    )

    reply = None
    for bin_path in bins:
        try:
            result = subprocess.run(
                [bin_path, "exec", "--auto", full_prompt],
                capture_output=True, text=True,
                encoding="utf-8", errors="replace",
                timeout=300,
                cwd=CODEWHALE_CWD,
                env={
                    **os.environ,
                    "PYTHONUNBUFFERED": "1",
                    "NO_COLOR": "1",
                    "TERM": "dumb",
                },
            )
            reply = (result.stdout or "").strip()
            if not reply:
                reply = (result.stderr or "").strip()
            if reply:
                reply = _clean_codewhale_output(reply)
                log(f"输出 ({len(reply)} 字符)")
                break
        except subprocess.TimeoutExpired:
            reply = "⏱ 处理超时，请简化指令后重试。"
            break
        except FileNotFoundError:
            continue
        except Exception as e:
            log(f"{bin_path} 错误: {e}")
            continue

    if reply is None:
        reply = "❌ CodeWhale CLI 未找到。"
    if len(reply) > 3500:
        reply = reply[:3500] + "\n...(内容过长已截断)"
    return reply


def execute_local_shell(command: str, timeout: int = 60) -> str:
    """直接在宿主机执行 shell 命令并返回结果。"""
    log(f"本地执行: {command[:120]}")
    try:
        result = subprocess.run(
            command, shell=True,
            capture_output=True, text=True,
            encoding="utf-8", errors="replace",
            timeout=timeout,
            cwd=CODEWHALE_CWD,
            env={**os.environ, "PYTHONUNBUFFERED": "1"},
        )
        out = (result.stdout or "").strip()
        err = (result.stderr or "").strip()
        if out and err:
            return out + "\n--- stderr ---\n" + err
        return out or err or f"(退出码: {result.returncode})"
    except subprocess.TimeoutExpired:
        return f"⏱ 命令超时 ({timeout}s)"


def send_feishu_reply(chat_id: str, text: str):
    try:
        request = CreateMessageRequest.builder() \
            .receive_id_type("chat_id") \
            .request_body(
                CreateMessageRequestBody.builder()
                .receive_id(chat_id)
                .msg_type("text")
                .content(json.dumps({"text": text}))
                .build()
            ) \
            .build()

        response = lark_client.im.v1.message.create(request)
        if response.success():
            log(f"已回复 {chat_id}")
        else:
            log(f"回复失败: code={response.code}, msg={response.msg}")
    except Exception as e:
        log(f"回复异常: {e}")


# ─── 事件处理器 ───────────────────────────────────────

def on_message_receive(event: P2ImMessageReceiveV1):
    """处理飞书消息事件（SDK 自动解析为强类型对象）"""
    try:
        log(f"[EVENT] 收到消息事件!")
        message = event.event.message
        chat_id = message.chat_id
        msg_type = message.message_type
        log(f"[EVENT] chat_id={chat_id}, msg_type={msg_type}")

        if msg_type != "text":
            log(f"[EVENT] 忽略消息类型: {msg_type}")
            return

        content = json.loads(message.content)
        text = content.get("text", "").strip()
        if not text:
            log(f"[EVENT] 空消息，忽略")
            return

        text = text.replace("@_all", "").strip()
        text = re.sub(r"@\S+", "", text, count=1).strip()
        if not text:
            log(f"[EVENT] 清理后为空，忽略")
            return

        log(f"[EVENT] 处理消息: chat={chat_id}, text={text[:80]}")

        # 以 ! 开头的消息作为本地 shell 命令直接执行
        if text.startswith("!"):
            cmd = text[1:].strip()
            threading.Thread(
                target=lambda: send_feishu_reply(chat_id, execute_local_shell(cmd)),
                daemon=True,
            ).start()
        else:
            # 其他消息通过 CodeWhale CLI 进行 AI 处理
            threading.Thread(
                target=lambda: send_feishu_reply(chat_id, call_codewhale(text)),
                daemon=True,
            ).start()
    except Exception as e:
        log(f"[EVENT] 处理异常: {e}")
        import traceback
        traceback.print_exc()


# ═══════════════════════════════════════════════════════
#  WebSocket 长连接
# ═══════════════════════════════════════════════════════

def start_ws():
    """启动 WebSocket 长连接（自动重连）"""
    encrypt_key = config["encrypt_key"]
    verification_token = config["verification_token"]

    # 构建事件分发器
    handler = EventDispatcherHandler \
        .builder(encrypt_key, verification_token) \
        .register_p2_im_message_receive_v1(on_message_receive) \
        .build()

    # 构建 WebSocket 客户端
    ws = WsClient(
        APP_ID,
        APP_SECRET,
        event_handler=handler,
        auto_reconnect=True,
    )

    log("[WS] 开始连接飞书长连接...")
    ws.start()


def ws_loop():
    """带重试的 WebSocket 循环"""
    while True:
        try:
            start_ws()
        except Exception as e:
            log(f"[WS] 异常: {e}")
            log("[WS] 5 秒后重连...")
            time.sleep(5)


# ═══════════════════════════════════════════════════════
#  HTTP 回调
# ═══════════════════════════════════════════════════════

@app.route("/feishu/event", methods=["POST"])
def feishu_event():
    body = request.get_json(force=True)
    challenge = body.get("challenge")
    if challenge is not None:
        return app.response_class(
            response=json.dumps({"challenge": challenge}, ensure_ascii=False,
                               separators=(",", ":")),
            status=200, mimetype="application/json",
        )
    return jsonify({"code": 0})


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "app_id": APP_ID})


# ─── 启动 ─────────────────────────────────────────────

if __name__ == "__main__":
    port = config["port"]

    log("=" * 50)
    log(f"  飞书桥接服务器 (lark_oapi SDK)")
    log(f"  App ID : {APP_ID}")
    log(f"  端口   : {port}")
    log("=" * 50)

    if not APP_ID or not APP_SECRET:
        log("请先编辑 .env 填入 FEISHU_APP_ID 和 FEISHU_APP_SECRET")
        sys.exit(1)

    ws_thread = threading.Thread(target=ws_loop, daemon=True)
    ws_thread.start()

    app.run(host="0.0.0.0", port=port, debug=False)