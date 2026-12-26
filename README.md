# Ilina-v-plugin-frame

一个**以插件为单位的 HTTP + MCP 服务端骨架**。

你写一个文件夹，里面导出一个类，声明几条路由；框架就把它挂成 HTTP 接口，
顺便把指定函数暴露成 MCP 工具。没有 ORM、没有模板引擎、插件不需要前端构建链——
只有 FastAPI 的路由、fastmcp 的工具，和一层很薄的插件装载器。

（框架自带一个导航页前端，源码在 `frontend/`、产物在 `assets/home/`，都已入库，
跑起来不需要 `npm`。写插件时完全不必碰它。）

## 文档

| 文件 | 内容 |
|---|---|
| [0 快速入门](docs/0-快速入门.md) | 三步跑起来：安装插件 → 启动服务器 → 在客户端配置 MCP |
| [1 插件](docs/1-插件.md) | 写一个插件：最小实现、MCP 工具、HTTP 端点、静态资源和页面、数据保存、启动和收尾函数 |
| [2 框架本身](docs/2-框架本身.md) | 身份鉴权、全局配置、导航页 |
| [3 常见问题](docs/3-常见问题.md) | 插件没加载、路由被覆盖、401、改了代码没生效…… |

## 特性

- **插件即文件夹**：丢进 `plugins/` 就能用，不需要注册、不需要改任何中心文件
- **自带导航页**：`GET /` 是框架自己的插件导航页，卡片由各插件的 `entries` 自动汇总，加插件不用改前端、不用重新构建
- **一份代码两种出口**：同一个函数既是 HTTP 接口，也能登记成 MCP 工具
- **参数全自动**：按函数签名解析 query / path / body，不用手写解析
- **静态资源自动挂载**：`plugins/<名>/static/` → `/<名>/static/*`
- **启动 / 收尾函数**：插件可以在服务启动前、结束后各跑一次自己的代码
- **配置即模型**：pydantic 定义配置结构，文件缺失就用默认值

## 快速开始

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt      # Windows: .venv\Scripts\pip

.venv/bin/python main.py
```

第一次启动会自动生成 `global_config.json`（默认 `127.0.0.1:23535`、`plugin_path: ./plugins`、`require_identity: true`）。

本机直连 <http://127.0.0.1:23535/> 会 401（没有 `X-Ilina-Username` 头）——把 `require_identity` 改成 `false`，或者让请求带上这个头。
示例插件 `ciallo` 的页面在 `/ciallo`、`/ciallo/text`。详见 [docs/0-快速入门.md](docs/0-快速入门.md)。

## 目录

```
plugins/            ← 你的功能都在这里，一个文件夹一个插件
├── ciallo/         ← 示例插件（演示 页面 / MCP 工具 / 请求体）
│   ├── __init__.py
│   ├── index.py
│   └── static/     ← 自动挂到 /ciallo/static/*，示例页的 HTML / CSS / JS 就放这
└── ...
docs/               ← 文档（0 快速入门 / 1 插件 / 2 框架本身 / 3 常见问题）
frontend/           ← 首页前端的源码（React + MUI + Vite），产物落到 assets/home/
assets/             ← 公共静态资源，自动挂到 /assets/*；首页产物在 assets/home/
server.py           ← 建 FastAPI 应用；内建 /、/index、/plugins 三条路由
plugin_loader.py    ← 插件扫描与实例化，汇总 routes / entries / 启动收尾函数
plugin_base.py      ← 插件基类：Plugin、PageData、Entry、Methods、Content-Type 常量
request_user.py     ← 请求身份：REQUEST_USER / REQUEST_DEVICE ContextVar、中间件、guard_identity
mcp_hub.py          ← 全局 MCP 单例
global_config.py    ← 全局配置模型与 load_global_config()
utils.py            ← 时间、UUID、app_dir、CONFIG_PATH
```

## 配置

`global_config.json`（放在工作目录下，不存在就自动写一份默认的）：

```json
{
  "ip": "127.0.0.1",
  "port": 23535,
  "plugin_path": "./plugins",
  "require_identity": true
}
```

| 键 | 默认 | 说明 |
|---|---|---|
| `ip` | `127.0.0.1` | 监听地址 |
| `port` | `23535` | 监听端口 |
| `plugin_path` | `./plugins` | 插件目录。**换这个值就能换一组插件**，不用删原目录 |
| `require_identity` | `true` | 框架内建路由（`/`、`/plugins`）是否要求请求带 `X-Ilina-Username`。本机直连调试时可以设 `false`；**它只管内建路由**，插件自己怎么判身份是插件的事 |

`global_config.json` 不进版本库。细节见 [docs/2.2-全局配置.md](docs/2.2-全局配置.md)。

## ⚠️ 这个骨架没有任何鉴权

**直接把它挂到公网等于把服务器交给所有人。**

框架本身不提供登录、会话、限流。`require_identity` 只是「要求请求带一个用户名头」，
**它不做任何验证**——头是客户端自己填的，直连端口就能随便伪造。它挡的是"忘了带头"，
不是"冒充别人"。

如果你要对外，至少做下面三件事中的前两件：

1. **只监听 `127.0.0.1`**，前面放 Nginx/Caddy 之类做 TLS 和访问控制；
2. **关掉 `/docs`、`/openapi.json`、`/redoc`**（在 `server.py` 里
   `FastAPI(docs_url=None, openapi_url=None, redoc_url=None)`），否则等于送给扫描器一张 API 地图；
3. 加一层鉴权。一种省事的做法是用反向代理的 **forward auth**（Nginx `auth_request`），
   让一个只有几百行的小程序专门回答"能不能过"，业务代码一行都不用改。

## 环境要求

Python **≥ 3.12**（依赖 `FovesConfig` 的下限；`FovesLog` 本身只要 3.10+）。

依赖：`fastapi`、`uvicorn`、`fastmcp`、`pydantic`、`FovesLog`、`FovesConfig`、`jsonschema`。
`FovesLog` / `FovesConfig` 是同一作者发在 PyPI 上的日志与配置小工具。

## 目录约定

| 路径 | 作用 |
|---|---|
| `plugins/<名>/` | 插件。**目录名 = 模块名**，以 `_` 开头的会被跳过 |
| `plugins/<名>/static/` | 自动挂载到 `/<名>/static/*` |
| `assets/` | 自动挂载到 `/assets/*`；首页产物在 `assets/home/`，**入库，别 gitignore 掉** |
| `frontend/` | 首页前端源码（React + MUI + Vite）。改完要 `npm run build`，产物进 `assets/home/` |
| `docs/` | 文档（见上方的表） |
| `global_config.json` | 全局配置（不进版本库，首次启动自建） |
| `config/` | 插件数据（`CONFIG_PATH`），不进版本库 |
| `logs/` | `FovesLog` 的输出目录 |

## 相关仓库

- [ilina-v-plugins](https://github.com/Foves7017/ilina-v-plugins) —— 可直接放进 `plugins/` 的插件合集（待办、记忆树、进度条等）

## 开源协议

本项目以 [MIT 协议](LICENSE) 开源，© 2026 Foves。
