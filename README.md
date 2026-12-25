# Ilina-v-plugin-frame

一个**以插件为单位的 HTTP + MCP 服务端骨架**。

你写一个文件夹，里面导出一个类，声明几条路由；框架就把它挂成 HTTP 接口，
顺便把指定函数暴露成 MCP 工具。没有 ORM、没有模板引擎、插件不需要前端构建链——
只有 FastAPI 的路由、fastmcp 的工具，和一层很薄的插件装载器。

（框架自己有一个首页前端，源码在 `frontend/`、产物在 `assets/home/`，都已入库，
跑起来不需要 `npm`。写插件时完全不必碰它。）

```
plugins/            ← 你的所有功能都在这里，一个文件夹一个插件
├── ciallo/         ← 示例插件（演示 页面 / MCP 工具 / 请求体）
│   ├── __init__.py
│   ├── index.py
│   └── static/     ← 自动挂到 /ciallo/static/*，示例页的 HTML / CSS / JS 就放这
└── ...
frontend/           ← 首页前端的源码（React + MUI + Vite），产物落到 assets/home/
assets/             ← 公共静态资源，自动挂到 /assets/*；首页产物在 assets/home/
server.py           ← 扫插件、挂路由、挂 MCP，外加 /、/index、/plugins 三条内建路由
plugin_loader.py    ← 插件扫描与实例化
plugin_base.py      ← 插件基类 + 插件编写说明
mcp_hub.py          ← 全局 MCP 单例
global_config.py    ← 全局配置模型
utils.py            ← 路径、时间、UUID、常见 Content-Type
PLUGINS.md          ← 插件编写文档（写插件前先看这个）
```

## 特性

- **插件即文件夹**：丢进 `plugins/` 就能用，不需要注册、不需要改任何中心文件
- **自带首页**：`GET /` 是框架自己的插件导航页，卡片由各插件的 `entries` 自动汇总，
  加插件不用改前端、不用重新构建
- **一份代码两种出口**：同一个函数既是 HTTP 接口，也能登记成 MCP 工具
- **参数全自动**：按函数签名解析 query / path / body，不用手写解析
- **静态资源自动挂载**：`plugins/<名>/static/` → `/<名>/static/*`
- **配置即模型**：pydantic 定义配置结构，文件缺失就用默认值

## 快速开始

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt      # Windows: .venv\Scripts\pip

.venv/bin/python main.py
```

打开 <http://127.0.0.1:23535/> 是**首页**——列出所有在类上声明了 `entries` 的插件。
没声明 `entries` 的插件不会出现（这是默认，纯接口插件本来就该这样）；
示例插件 `ciallo` 就没声明，所以只看它的话首页是空的。写法见 `PLUGINS.md`。

示例页在 <http://127.0.0.1:23535/ciallo>（闪烁的彩虹问候）；
纯文本版在 <http://127.0.0.1:23535/ciallo/text>。接口地图在 <http://127.0.0.1:23535/docs>。

## 写一个插件

一个插件 = `plugins/` 下的一个文件夹。**文件夹名就是模块名**，里面要有一个
`__init__.py`（内容就一行，把 `index.py` 里的 `Index` 提上来），
`index.py` 里导出继承 `plugin_base.Plugin` 的 `Index` 类。

```python
# plugins/hello/__init__.py
from .index import Index
```

```python
# plugins/hello/index.py
from plugin_base import Plugin, PageData, Methods


class Index(Plugin):
    def __init__(self) -> None:
        super().__init__()
        self.pages = [
            PageData(
                path='/hello',
                func=self.say_hi,
                method=Methods.GET,
                content_type='text/plain; charset=utf-8',
            )
        ]

    def say_hi(self, name: str = 'world') -> str:
        return f'hello, {name}'
```

> ⚠️ `__init__.py` **不能留空**：加载器 import 的是包，再取包上的 `Index`，
> 它不会去看 `index.py`。留空的后果是插件一声不响地不生效（无报错、无日志）。

重启服务，`GET /hello?name=四叶` 就能用。更细的写法、参数规则、MCP 与踩坑清单见
[**PLUGINS.md**](PLUGINS.md)。

### 页面函数怎么收参数

由 FastAPI 按函数签名解析，**不用自己碰 request**：

| 参数长什么样 | 从哪里来 |
|---|---|
| 普通标量（`int` / `str` / `bool` / `UUID` / 带 `Query` 的） | query string |
| 标注成 pydantic 模型或 `dict` 的参数 | 请求体（JSON） |
| 和路径里 `{占位符}` 同名的参数 | 路径段 |

```python
from uuid import UUID
from pydantic import BaseModel

class ItemBody(BaseModel):
    title: str
    done: bool = False

class Index(Plugin):
    def __init__(self) -> None:
        super().__init__()
        self.pages = [
            PageData(path='/items/{item_id}', func=self.get_item,
                     method=Methods.GET, content_type=JSON),
            PageData(path='/items', func=self.add_item,
                     method=Methods.POST, content_type=JSON),
        ]

    def get_item(self, item_id: UUID) -> dict:      # 从路径取
        return {'id': str(item_id)}

    def add_item(self, body: ItemBody) -> dict:     # 从请求体取
        return {'ok': True, 'title': body.title}
```

### 返回值约定

| 返回什么 | 变成什么 |
|---|---|
| `bytes` | 原样作为响应体，Content-Type 用 `PageData.content_type` |
| `str` | 按 utf-8 编码后作为响应体 |
| `dict` / 列表 / pydantic 模型 | 序列化成 JSON |

`utils.py` 里有现成的 `JSON` / `HTML` / `TEXT` / `MARKDOWN` 常量可以直接用。

### 同一个函数也能当 MCP 工具

```python
from mcp_hub import mcp


class Index(Plugin):
    def __init__(self) -> None:
        super().__init__()
        self.pages = [PageData(path='/hello', func=self.say_hi,
                               method=Methods.GET, content_type=TEXT)]
        # ⚠️ 必须在 __init__ 里注册绑定方法；
        #    fastmcp 不接受类体内带 self 的 @mcp.tool 装饰器
        mcp.tool(self.say_hi)

    def say_hi(self, name: str = 'world') -> str:
        return f'hello, {name}'
```

MCP 端点是 `/mcp`（streamable-http）。

### 静态资源

- `plugins/<插件名>/static/*` → `/<插件名>/static/*`（自动挂载，无需注册）
- 工作区根的 `assets/*` → `/assets/*`（公共资源，目录不存在就跳过）

引用时直接用绝对路径，例如 `plugins/hello/static/app.css` 就写
`<link rel="stylesheet" href="/hello/static/app.css">`。

示例插件就是照这个写的：`plugins/ciallo/static/` 里 `index.html` / `style.css` / `app.js`
**三件分开放**，`GET /ciallo` 那条路由把 HTML 读出来返回，CSS 和 JS 由静态挂载直接供。
不用模板引擎，也不用打包，改完刷新就是。

想塞一个前端进去，把构建产物（Vite 的 `outDir`）指向 `plugins/<名>/static/`，
再把 `base` 设成 `/<名>/static/`，就完事了。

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
| `require_identity` | `true` | 框架内建路由（`/`、`/plugins`）是否要求请求带 `X-Ilina-Username`。本机直连调试时可以设 `false`；**它只管这三条内建路由**，插件自己怎么判身份是插件的事 |

`config_local/local_data.json` 存每台机器自己的东西（目前只有 `DEVICE_NAME`），
缺了就用默认值 `dev`。整个 `config_local/` 不进版本库。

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
| `global_config.json` | 全局配置（不进版本库，首次启动自建） |
| `config_local/` | 本机私有配置，不进版本库 |
| `logs/` | `FovesLog` 的输出目录 |

## 相关仓库

- [ilina-v-plugins](https://github.com/Foves7017/ilina-v-plugins) —— 可直接放进 `plugins/` 的插件合集（待办、记忆树、进度条等）

## 开源协议

本项目以 [MIT 协议](LICENSE) 开源，© 2026 Foves。
