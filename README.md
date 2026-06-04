# feishu-bridge — 飞书 ↔ CodeWhale 双向通信桥接

使用飞书官方 SDK `lark_oapi`，WebSocket 长连接模式，无需公网 URL / 内网穿透。

## 快速开始

### 1. 创建飞书应用

1. [飞书开放平台](https://open.feishu.cn) → 创建企业自建应用
2. 记下 **App ID** 和 **App Secret**
3. 应用功能 → 开启 **机器人**
4. 权限管理 → 添加 `im:message` 和 `im:message:send_as_bot`
5. 发布应用

### 2. 安装

```bash
cd feishu-bridge
pip install -r requirements.txt
```

### 3. 配置

```bash
cp .env.example .env
# 编辑 .env 填入 App ID 和 App Secret
```

### 4. 启动

```bash
start.bat
```

日志显示 `[WS] SDK WebSocket 客户端已构建` 后即开始接收事件。

### 5. 使用

在飞书中找到你的应用，发消息，CodeWhale 自动回复。

## 目录结构

```
feishu-bridge/
├── server.py           # 主服务器（lark_oapi SDK）
├── requirements.txt    # lark-oapi, flask
├── .env.example        # 配置模板
├── start.bat / start.ps1
└── README.md
```
