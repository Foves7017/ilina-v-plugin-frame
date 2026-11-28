# 插件编写

这份文档只讲**怎么写一个插件**。框架是什么、怎么跑起来，看 [README](README.md)。

这里的结论都是**对着源码核过、并且真跑过**的，不是看着代码推的。
下面每一句"必须 / 不能"，背后都有一个实际踩到的报错或 404。

- [三十秒版本](#三十秒版本)
- [目录与命名规则](#目录与命名规则)
- [启动时到底发生了什么](#启动时到底发生了什么)
- [声明一条路由：PageData](#声明一条路由pagedata)
- [参数从哪来](#参数从哪来)
- [当前请求是谁：REQUEST_USER](#当前请求是谁request_user)
- [返回值往哪去](#返回值往哪去)
- [同一个函数当 MCP 工具](#同一个函数当-mcp-工具)
- [让插件出现在首页：entries](#让插件出现在首页entries)
- [静态资源与前端](#静态资源与前端)
- [配置](#配置)
- [插件内部拆文件](#插件内部拆文件)
- [插件写挂了会怎样](#插件写挂了会怎样)
- [完整例子](#完整例子)
- [常见坑](#常见坑)
- [交活前自查](#交活前自查)

## 三十秒版本

一个插件 = `plugins/` 下一个文件夹，两个文件：

```
plugins/hello/
├── __init__.py     ← 就一行：from .index import Index
└── index.py        ← 导出一个叫 Index 的类，继承 plugin_base.Plugin
```

```python
# plugins/hello/__init__.py
from .index import Index
```

```python
# plugins/hello/index.py
from plugin_base import Plugin, PageData, Methods
from utils import TEXT


class Index(Plugin):
    def __init__(self) -> None:
        super().__init__()
        self.pages = [
            PageData(
                path='/hello',
                func=self.say_hi,
                method=Methods.GET,
                content_type=TEXT,
            )
        ]

    def say_hi(self, name: str = 'world') -> str:
        return f'hello, {name}'
```

重启服务，`GET /hello?name=四叶` 就通了。**没有注册表、没有装饰器、没有任何中心文件要改。**

首页也是同一套逻辑：在类上写一句 `entries = [Entry(title='…', path='/hello')]`，
`/` 上就自动多一张卡；不写就不出现（默认空 = 不上首页）。

> ⚠️ **`__init__.py` 不能是空的。** 加载器 import 的是**包**，然后取 `getattr(包, 'Index')`，
> 它根本不会去看 `index.py`。所以必须由 `__init__.py` 把 `Index` 提上来。
> 留空的结果是：插件不报错、日志里也没有任何失败、端口照样通，**但一条路由都没有**。
> 这是这份文档里最容易踩空的一条。

## 目录与命名规则

| 规则 | 说明 |
|---|---|
| 文件夹名 = 模块名 | 它就是 Python 包名，**同时**是静态资源的前缀（`/hello/static/*`） |
| `__init__.py` 写 `from .index import Index` | 加载器只认包上的 `Index`（见上） |
| 只认 `Index` 这一个名字 | 文件夹里可以有别的类，但加载器只找 `Index` |
| `Index` 必须继承 `Plugin` | 否则 `self.pages` 不会被初始化 |
| 以 `_` 或 `.` 开头的文件夹会被跳过 | `__pycache__` 就是这么排除的；也能拿来当"临时停用" |
| 一个文件夹 = 一个插件 | 想拆功能就拆成多个插件，别在一个插件里塞两套路由前缀 |

> ⚠️ **别把插件文件夹命名成 `utils` / `server` / `json` / `logging` 这类名字。**
> 加载器会把 `plugins/` 插到 `sys.path` 的**最前面**（`sys.path.insert(0, ...)`），
> 所以 `plugins/utils/` 会以最高优先级盖掉框架自己的 `utils.py`，症状会非常难查。

## 启动时到底发生了什么

`server.py` 末尾有一句 `app = create_app()`，也就是说 **`import server` 的那一刻**就开始装插件了：

1. **扫描** `plugin_path`（默认 `./plugins`）下所有文件夹，`_` 开头的跳过
2. 顺带记下每个插件有没有 `static/` 子目录（一会儿要挂载）
3. `import_module(文件夹名)` —— 即 import 这个**包**，`__init__.py` 在这里执行
4. 取包上的 `Index`，**实例化**（`Index()`）—— 你的 `__init__` 在这里跑
5. 收集所有实例的 `self.pages`，按「方法 → 路径」建索引，同时记下每条路由属于哪个插件
6. 汇总所有实例的 `entries`，算出排序后的首页卡片清单（详见「让插件出现在首页」）
7. 先注册框架内建路由（`/`、`/index`、`/plugins`），再逐条 `app.add_api_route(...)`
   挂插件路由，最后挂 `assets/`、各插件的 `static/`、`/mcp`

结论：

- **`__init__` 里不要干重活**（拉网络、读大文件、开线程都会拖慢启动）。
  真要后台跑，在 `__init__` 末尾起一个 `threading.Thread(daemon=True)`。
- **改任何 Python 代码都必须重启**，框架没有热重载。改 **静态文件（HTML/CSS/JS）不用**，
  那部分是每次请求现读盘的。
- `app` 是模块级的，所以 `uvicorn server:app` 也能起，跟 `python main.py` 等价。

## 声明一条路由：PageData

```python
PageData(
    path='/hello',        # 必须以 / 开头；可以带 {占位符}
    func=self.say_hi,     # 绑定方法（注意是 self.xxx，不是类名.xxx）
    method=Methods.GET,   # 一个方法一个值，不能组合（见下）
    content_type=TEXT,    # 只在返回 bytes / str 时起作用
)
```

**必须用关键字传参。** `PageData` 是 pydantic 模型，位置传参会直接炸：

```
BaseModel.__init__() takes 1 positional argument but 5 were given
```

这个报错出现在 `实例化 <class '...Index'> 时失败` 后面，**插件会整只被跳过**，
所以症状其实是"插件没生效"，不是"参数写错"——看到这句就回来检查 `PageData` 的写法。

`content_type` 建议直接用 `utils.py` 里的常量：

| 常量 | 值 |
|---|---|
| `JSON` | `application/json` |
| `HTML` | `text/html; charset=utf-8` |
| `TEXT` | `text/plain; charset=utf-8` |
| `MARKDOWN` | `text/markdown; charset=utf-8` |

### ⚠️ 一条 PageData 只能挂一个方法

`Methods` 是 `IntFlag`，看起来可以写 `Methods.GET | Methods.POST`，
**但加载器不支持**：`parse_pages` 是按单个方法逐个比对的，组合出来的值哪个都比不上，
于是这条 `PageData` 谁都不认——**404，而且没有任何日志**。

`plugin_base.py` 里 `Methods` 的注释写的就是这一条（早先那版误写"可用按位或组合"，已改掉）。

```python
# ✗ 这样写 /both 是 404
PageData(path='/both', func=self.both, method=Methods.GET | Methods.POST, content_type=TEXT)

# ✓ 要多个方法就写多条，func 复用同一个
PageData(path='/both', func=self.both, method=Methods.GET, content_type=TEXT),
PageData(path='/both', func=self.both, method=Methods.POST, content_type=TEXT),
```

## 参数从哪来

**不用碰 request**。`server.py` 把你函数的签名原样交给 FastAPI（`handler.__signature__ = inspect.signature(func)`），
FastAPI 按类型注解自己决定去哪儿取值：

| 参数长什么样 | 从哪来 |
|---|---|
| 普通标量：`int` / `str` / `bool` / `float` / `UUID` | **query string** |
| 名字和路径里的 `{占位符}` 一样 | **路径段**（类型不符 → 422） |
| 注解成 pydantic 模型 | **请求体**（JSON） |
| 注解成 `dict` / `list[...]` | **请求体**（JSON） |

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
            PageData(path='/items', func=self.search,
                     method=Methods.GET, content_type=JSON),
        ]

    def get_item(self, item_id: UUID) -> dict:           # 路径段
        return {'id': str(item_id)}

    def add_item(self, body: ItemBody) -> dict:          # 请求体
        return {'ok': True, 'title': body.title}

    def search(self, q: str = '', limit: int = 20) -> list:   # query，都有默认值
        return []
```

想给 query 参数加约束和描述，用 FastAPI 的 `Query`：

```python
from fastapi import Query

def search(self, q: str = Query('', max_length=64, description='搜索词')) -> list:
    ...
```

**有默认值 = 可不传；没默认值 = 必填**，缺了 FastAPI 返回 422，这是 FastAPI 自己的规矩。

## 当前请求是谁：REQUEST_USER

有些插件要按「谁在访问」分数据，比如每人一份清单。用户名由前面的反向代理在鉴权
通过后注入请求头 `X-Ilina-Username`，`server.py` 的 `RequestUserMiddleware` 把它
放进 `utils.REQUEST_USER`，插件里直接读：

```python
from FovesConfig import ConfigLoader
from utils import REQUEST_USER, CONFIG_PATH, MissingIdentity


class Index(Plugin):
    def _get_loader(self) -> ConfigLoader[NotesData]:
        username = REQUEST_USER.get()
        if username is None:
            raise MissingIdentity('请求没带 X-Ilina-Username')
        return ConfigLoader(CONFIG_PATH / username / 'notes.json', NotesData)
```

| 约定 | 说明 |
|---|---|
| HTTP 路由和 MCP 工具都读得到 | 中间件是纯 ASGI，`mount` 进来的 `/mcp` 也在覆盖范围内 |
| 拿不到身份 = 请求无效 | 抛 `MissingIdentity`，`server.py` 统一转 **401**；框架**不提供兜底** |
| 用户名会拼进文件路径 | 自己校验字符集（如 `^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$`），绕过反代直连时可以伪造 |
| 进程级只有这一份 | 插件里**不要**再 `ContextVar('ilina_request_user')` 建同名的——写和读是两个对象，下游永远 `None` 而且不报错 |

并发是安全的：`ContextVar` 的值属于当前 task 自己的 context 副本，`await` 期间别的
请求写入不影响你（PEP 567）。但**别把身份存进模块级变量或实例属性**（`self.user = ...`），
插件实例全进程只有一个，那样就退化成全局变量了。

### ⚠️ 不要给页面函数加 `request: Request` 参数

看着最直观，实际是死路。同一个函数还要交给 `mcp.tool()`，而 fastmcp 会为
`starlette.requests.Request` 生成 JSON schema，直接抛：

```
pydantic.errors.PydanticSchemaGenerationError:
Unable to generate pydantic-core schema for <class 'starlette.requests.Request'>
```

`mcp.tool()` 是在你的 `__init__` 里循环调的，这个异常会被 `plugin_loader` 的
`try/except` 吞掉、只留一行 `log.info` —— **整个插件静默消失**：路由全没、
`static/` 照挂、端口照通，看着像一切正常。

`ctx: Context` 也不行：它只对 MCP 有效，FastAPI 会把它当成必填的 query 参数。
两条通道共用同一个签名，所以身份只能走 `REQUEST_USER`。

### 设备名：REQUEST_DEVICE

`X-Ilina-DeviceName` 是鉴权服务注入的第二个头，落在 `utils.REQUEST_DEVICE`（`ContextVar[str | None]`，内部名 `ilina_request_device`），与 `REQUEST_USER` 一起写入、一起复位。

它有两个来源，值不一样：

- 走 API-Key：真实设备名
- 走 Cookie 会话：占位符 `browser` —— 它**不是**设备名，别拿它去查设备表

典型用法是把它写进数据的「是谁产生的」字段，而不是用来决定数据存哪里：

```python
device = REQUEST_DEVICE.get() or DEVICE_NAME
```

⚠️ **它只是元信息，不是数据归属依据。** 取不到时**不要**抛 `MissingIdentity`——那会让所有没带这个头的请求（本机直连、健康检查、curl）全部 401。回退到默认值即可。这条和 `REQUEST_USER` 的「没头就 401」正好相反，别写混。

⚠️ 与 `REQUEST_USER` 同理：全进程只能有这一份 ContextVar，插件别自己再建一个同名的。

## 返回值往哪去

`server.py` 里的 `make_handler` 只认三种：

| 你返回 | 变成什么 |
|---|---|
| `bytes` | 原样作响应体，Content-Type 取 `PageData.content_type` |
| `str` | UTF-8 编码后作响应体，Content-Type 取 `PageData.content_type` |
| 其它（`dict` / `list` / pydantic 模型 / `None`） | 交给 FastAPI 序列化成 JSON，**`content_type` 被忽略**（`None` 会变成 `null`） |

> ⚠️ 最容易误会的一条：`PageData(content_type=HTML)` 配一个返回 `str` 的函数，
> 浏览器会按 HTML 渲染；但同一个函数如果返回 `dict`，出去的必定是 `application/json`，
> 你填的 `content_type` 不参与。**要 HTML 就返回 `str` 或 `bytes`。**

还有一个白送的用法：直接返回 Starlette 的 `Response` 子类（`FileResponse` /
`StreamingResponse` / `JSONResponse` …），FastAPI 会原样透出去，不经过上面三种处理。
下载文件和 SSE 都靠它：

```python
from fastapi.responses import FileResponse

def download(self) -> FileResponse:
    return FileResponse(CONFIG_PATH / 'export.zip', filename='export.zip')
```

## 同一个函数当 MCP 工具

```python
from mcp_hub import mcp


class Index(Plugin):
    def __init__(self) -> None:
        super().__init__()
        self.pages = [PageData(path='/hello', func=self.say_hi,
                               method=Methods.GET, content_type=TEXT)]
        # ⚠️ 必须在 __init__ 里注册「绑定方法」；
        #    fastmcp 不接受类体里带 self 的 @mcp.tool 装饰器
        mcp.tool(self.say_hi)

    def say_hi(self, name: str = 'world') -> str:
        """ 跟某人打个招呼，name 不给就默认为 world。 """
        return f'hello, {name}'
```

要点：

- **函数签名就是工具签名**：`name: str = 'world'` → 一个可选参数 `name`。
  所以**类型注解要写全**，不写的话参数会退化成 `Any`，调用方不知道填什么。
- **docstring 会原样变成工具的 description**。不写就是空的——客户端那边看到的是一个
  没有任何说明的工具。写清楚"干什么、什么时候该用"。
- 参数是 pydantic 模型时，工具的参数就是一个**以形参名命名的对象**：
  上面的 `add_note(self, body: NoteIn)` 在 MCP 里是 `{"body": {"title": "...", "body": ""}}`。
- **返回值必须能 JSON 序列化**（`str` / `dict` / `list` / 数字）。返回 `dict` 时，
  客户端收到的是一段 JSON 文本。
- 想换工具名：`mcp.tool(self.say_hi, name='hello_world')`。默认用函数名。
- 一个函数可以**同时**是 HTTP 路由和 MCP 工具——这就是"一份代码两种出口"。

端点：`http://127.0.0.1:23535/mcp`，走 **streamable-http**。
客户端连 `http://127.0.0.1:23535/mcp` 会先收到一个 **307** 跳到 `/mcp/`（Starlette 的 `Mount` 行为），
正常 MCP 客户端会自动跟随；自己写请求的话直接连 `/mcp/` 少一次往返。

用 fastmcp 自带的客户端验一下装没装上：

```python
import asyncio
from fastmcp import Client

async def main():
    async with Client('http://127.0.0.1:23535/mcp/') as c:
        for tool in await c.list_tools():
            print(tool.name, tool.description)

asyncio.run(main())
```

## 让插件出现在首页：entries

框架自带一个首页（`/`），内容是「所有插件的入口卡片」。卡片**不是写死在前端的**，
而是每个插件自己声明的——插件文件夹放进 `plugins/`，首页就自动多一张卡。
声明方式是 `Plugin` 上的类属性 `entries`：

```python
from plugin_base import Plugin, PageData, Methods, Entry


class Index(Plugin):
    # 类属性，直接写，不用进 __init__
    entries = [
        Entry(
            title='待办事件',
            description='项目 / 事件 / 子任务 三层级的待办列表',
            tag='list',
            order=10,
            path='/events',
        ),
    ]
```

| 字段 | 默认 | 说明 |
|---|---|---|
| `title` | 必填 | 卡片标题 |
| `description` | `''` | 卡片描述，一行话 |
| `tag` | `''` | 卡片角标；留空就用插件文件夹名 |
| `order` | `100` | 排序，小的在前；同序号按插件名、再按标题排 |
| `path` | `None` | 卡片点进去去哪。**留空 = 自动取本插件第一条 `text/html` 的 GET 路由** |
| `hidden` | `False` | 临时从首页下架（不删代码）；在后端就滤掉，前端拿不到 |

**不写 `entries` 的插件不会出现在首页。** 这是默认状态，所以示例插件、纯接口插件
（`memory`、`ilina-context-insert`）什么都不用做就自动消失，不需要维护黑名单。
一个插件可以写多条 `entries`，首页就出多张卡。

首页怎么拿到这份清单：前端（`frontend/`，React + MUI）启动后调 `GET /plugins`：

```json
{"entries": [{"plugin": "list", "title": "待办事件", "description": "…", "tag": "list", "order": 10, "path": "/events"}]}
```

`plugin` 字段是框架补的（插件文件夹名），一个插件挂多张卡时靠它区分来源。

`/`、`/index`、`/plugins` 是**保留路径**，在 `server.py` 里先于插件路由注册；
插件自己再注册同名路由不会生效。`/index` 只是 307 跳到 `/`，给老链接留的。

启动时会校验一遍，两种异常都只 warning、不影响服务起来：

- `path` 没写、又猜不出默认页（插件压根没有 `text/html` 的 GET 路由）→ **这张卡跳过**
- `path` 写了、但没有任何 GET 路由注册在这个路径上 → **卡片仍保留**（可能是外部链接）

所以「卡片没出现」先翻 `logs/latest.log` 找 `入口`。

首页前端源码在工程根的 `frontend/`，产物落 `assets/home/`（`base: '/assets/home/'`）。
**产物要一起提交**，部署侧不跑 `npm run build`。

## 静态资源与前端

两条自动挂载，**都不需要注册**：

| 目录 | URL |
|---|---|
| `plugins/<插件名>/static/` | `/<插件名>/static/*` |
| `<工作区根>/assets/` | `/assets/*`（目录不存在就跳过） |

页面里用**绝对路径**引用：

```html
<link rel="stylesheet" href="/hello/static/app.css">
<script src="/hello/static/app.js"></script>
```

`plugins/ciallo` 里的示例页就是这么写的：`static/` 下 `index.html` / `style.css` / `app.js`
三件分开放，`GET /ciallo` 那条路由把 HTML 读出来返回。不用模板引擎，不用打包，改完刷新就是。

想塞一个正经前端进去：把 Vite 的 `outDir` 指向 `plugins/<名>/static/`，
`base` 设成 `/<名>/static/`，构建产物就是现成的。

## 配置

三层，按"跟着谁走"分：

| 位置 | 谁维护 | 典型内容 |
|---|---|---|
| `./global_config.json` | 全局，**不进仓库**（首次启动自建） | `ip` / `port` / `plugin_path` / `require_identity` |
| `./config/` | 插件的数据与配置，进仓库 | 待办数据、笔记…… |
| `./config_local/` | **本机私有，不进仓库** | 设备名、本机路径、密钥 |

插件里直接拿这两个目录（`utils.py` 提供）：

```python
from utils import CONFIG_PATH, CONFIG_LOCAL_PATH

SAVE_PATH = CONFIG_PATH / 'notes.json'          # → ./config/notes.json
```

要"有默认值、文件不在也能跑"，用 `FovesConfig` 的 `ConfigLoader`：

```python
from pydantic import BaseModel, Field
from FovesConfig import ConfigLoader
from utils import CONFIG_PATH


class NotesConfig(BaseModel):
    page_size: int = Field(default=20, ge=1, le=200)
    allow_delete: bool = False


CFG_PATH = CONFIG_PATH / 'notes.json'

# ① 只读：文件不存在就用默认值，不落盘
cfg = ConfigLoader(CFG_PATH, NotesConfig).readonly()
print(cfg.page_size)

# ② 读 → 改 → 退出时自动写回
with ConfigLoader(CFG_PATH, NotesConfig) as cfg:
    cfg.page_size = 50

# ③ 整个覆盖写
ConfigLoader(CFG_PATH, NotesConfig).overwrite(cfg)
```

> `readonly()` **不会**帮你在磁盘上生成配置文件——它就是"读，没有就算了"。
> 想让默认值落盘，用 `overwrite()` 或 `with` 写法。
> 写盘本身是原子替换 + 重试的（Windows 上文件被占用也不会写坏），可以放心并发读。

`config_local/local_data.json` 里目前只有一项 `DEVICE_NAME`，插件里直接 `from utils import DEVICE_NAME`。

## 插件内部拆文件

插件自己是个包，所以**用相对 import**：

```
plugins/notes/
├── __init__.py   ← from .index import Index
├── index.py      ← 只放路由和 MCP 注册
├── model.py      ← pydantic 数据模型
└── store.py      ← 读写逻辑
```

```python
# plugins/notes/index.py
from .model import Note
from .store import NoteStore
```

别写成 `from notes.model import ...`，也别指望别处能找到插件的子目录——
加载器只往 `sys.path` 加了 `plugins/` 这一层。

## 插件写挂了会怎样

加载器对每个插件都是 **try / except + 记日志 + 跳过**：

| 挂在哪 | 后果 | 日志里长什么样 |
|---|---|---|
| `import` 报错（语法错、缺依赖） | 整个插件跳过 | `导入插件 <名> 失败` + 完整 traceback |
| `Index()` 报错（`__init__` 抛异常） | 该插件跳过 | `实例化 <class '...'> 时失败，出现错误：...` |
| `__init__.py` 忘了导出 `Index` | **跳过，且什么日志都没有** | —— |
| 某条路由参数写错 | 不报错，到那次请求才 422 / 500 | —— |
| MCP 工具注册报错 | 该插件实例化失败 → 整只跳过 | 同"实例化失败" |

**服务永远能起来**，这既是好事也是坑：端口通 ≠ 插件在。
确认是否真的全加载了，翻 `logs/latest.log` 里这两句：

```
[PluginLoader] 任务 加载模块 完成，用时 ...
[PluginLoader] 任务 实例化模块 完成，用时 ...
```

以及**别出现** `导入插件 … 失败` / `实例化 … 时失败`。

日志用 `FovesLog`，跟框架一致：

```python
from FovesLog import getLogger, LoggedTask

class Index(Plugin):
    def __init__(self) -> None:
        super().__init__()
        self.log = getLogger('notes')
        with LoggedTask('加载笔记', self.log):
            ...
```

## 完整例子

一个「笔记」插件：拆文件、静态页、MCP 工具，以及**路由注册顺序**这个坑。

```
plugins/notes/
├── __init__.py     ← from .index import Index
├── model.py
├── index.py
└── static/
    └── index.html  ← 用 /notes/static/xxx.css 引用同目录资源
```

```python
# plugins/notes/model.py
from pydantic import BaseModel, Field


class Note(BaseModel):
    id: int
    title: str
    body: str = ''


class NoteIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    body: str = ''
```

```python
# plugins/notes/index.py
from itertools import count
from pathlib import Path

from plugin_base import Plugin, PageData, Methods
from mcp_hub import mcp
from utils import HTML, JSON

from .model import Note, NoteIn

STATIC_DIR = Path(__file__).parent / 'static'


class Index(Plugin):
    def __init__(self) -> None:
        super().__init__()
        self.notes: dict[int, Note] = {}
        self._ids = count(1)

        self.pages = [
            # ⚠️ 静态段必须排在 {占位符} 前面（见「常见坑」）
            PageData(path='/notes/panel', func=self.panel,
                     method=Methods.GET, content_type=HTML),
            PageData(path='/notes', func=self.list_notes,
                     method=Methods.GET, content_type=JSON),
            PageData(path='/notes', func=self.add_note,
                     method=Methods.POST, content_type=JSON),
            PageData(path='/notes/{note_id}', func=self.get_note,
                     method=Methods.GET, content_type=JSON),
            PageData(path='/notes/{note_id}', func=self.delete_note,
                     method=Methods.DELETE, content_type=JSON),
        ]

        # 一个函数两种出口：既有 HTTP 路由，也能被 MCP 客户端调
        mcp.tool(self.list_notes)
        mcp.tool(self.add_note)

    # ── HTTP ──────────────────────────────────────────

    def list_notes(self) -> list[Note]:
        """ 列出全部笔记。 """
        return list(self.notes.values())

    def add_note(self, body: NoteIn) -> Note:
        """ 新建一条笔记，返回带 id 的那条。 """
        note = Note(id=next(self._ids), title=body.title, body=body.body)
        self.notes[note.id] = note
        return note

    def get_note(self, note_id: int) -> dict:
        note = self.notes.get(note_id)
        return {'ok': False, 'reason': 'not found'} if note is None else note.model_dump()

    def delete_note(self, note_id: int) -> dict:
        return {'ok': self.notes.pop(note_id, None) is not None}

    def panel(self) -> str:
        """ 静态页；文件由 plugins/notes/static/ 自动挂载 """
        index = STATIC_DIR / 'index.html'
        try:
            return index.read_text('utf-8')
        except OSError:
            return f'<!DOCTYPE html><meta charset="utf-8"><h1>页面缺失</h1><p>{index}</p>'
```

实跑一遍的结果：

```
GET    /notes                    → []
POST   /notes  {"title":"第一条"}  → {"id":1,"title":"第一条","body":""}
GET    /notes                    → [{"id":1,...}]
GET    /notes/1                  → {"id":1,"title":"第一条","body":""}
GET    /notes/99                 → {"ok":false,"reason":"not found"}
GET    /notes/panel              → 页面 HTML
DELETE /notes/1                  → {"ok":true}
```

MCP 那边则能看到两个工具，走 HTTP 也能直接调：

```
- ciallo      参数=['name']
- list_notes  参数=[]      描述=列出全部笔记。
- add_note    参数=['body']  描述=新建一条笔记，返回带 id 的那条。
call add_note {"body":{"title":"MCP 写进来的"}} → {"id":1,"title":"MCP 写进来的","body":""}
```

## 常见坑

| 症状 | 原因 |
|---|---|
| 插件不生效，日志里**什么都没有** | `__init__.py` 是空的，没写 `from .index import Index` |
| 插件完全不生效，日志里也没有它 | 文件夹名以 `_` 开头 / 没继承 `Plugin` / 改了代码没重启 |
| 服务起得来，但少了一个插件 | 该插件 import 或实例化失败被跳过了，翻 `logs/latest.log` 找 `失败` |
| `BaseModel.__init__() takes 1 positional argument but N were given` | `PageData(...)` 用了位置参数，改成 `path=` / `func=` / `method=` / `content_type=` |
| 用 `Methods.GET \| Methods.POST` 挂的路由 404 | 组合值加载器不认；拆成两条 `PageData` |
| 404 | `path` 忘了写前导 `/`；或者路径被同名的覆盖了（见下一条） |
| 某条路由**静默**变成另一条函数 | 同一个 `path` + 同一个 `method` 声明了两次，**后者覆盖前者，没有任何警告** |
| `/notes/panel` 返回 422 | 注册顺序反了：`/notes/{note_id}` 先注册就会把 `panel` 当 `note_id` 吃掉。**静态段写在 `{}` 前面** |
| 返回的 HTML 变成 JSON | 函数返回了 `dict`，`content_type` 对 `dict` 无效 |
| 返回的文本变成 `"..."` 带引号 | 别手动 `json.dumps`，直接返回 `str` |
| MCP 客户端看不到工具 | 在类体里用了 `@mcp.tool`（必须 `__init__` 里注册绑定方法）；或者没重启 |
| MCP 工具的 description 是空的 | 函数没写 docstring |
| MCP 工具参数是 `Any` | 函数没写类型注解 |
| 一堆 422 说缺参数 | 参数没给默认值就是必填；不想必填就写 `x: str = ''` |
| 插件里 `from utils import ...` 拿到别的东西 | 有个插件文件夹叫 `utils` / `server` / `json`，抢了 `sys.path` 优先级 |
| 首页里没有我的插件 | 没在 `Index` 类上写 `entries`（默认空 = 不出现在首页，这是设计而非故障） |
| 写了 `entries`，首页还是没这张卡 | `path` 留空了、插件又没有 `text/html` 的 GET 路由 → 卡被跳过。翻 `logs/latest.log` 找 `入口` 那条 warning |

## 交活前自查

- [ ] `__init__.py` 里写了 `from .index import Index`（**不是空文件**）
- [ ] 目录名不是 `utils` / `server` / `json` 这类会和框架、标准库撞车的名字
- [ ] `Index` 继承了 `Plugin`，`__init__` 里调了 `super().__init__()` 并赋了 `self.pages`
- [ ] 每条 `PageData` 都用**关键字参数**，`path` 有前导 `/`，`func` 是 `self.xxx`
- [ ] 一个方法一条 `PageData`，没有用 `|` 组合
- [ ] 静态段（`/a/b`）排在占位符段（`/a/{id}`）前面
- [ ] 同一个 `path` + `method` 组合只出现一次
- [ ] 要 HTML 的那条，函数返回 `str` 或 `bytes`（不是 `dict`）
- [ ] 要进 MCP 的函数有 docstring、有类型注解，且在 `__init__` 里 `mcp.tool(self.xxx)`
- [ ] 想让插件上首页就在类上写 `entries = [Entry(title='…', path='…')]`；不想上就一个字都别写
- [ ] `__init__` 里没有慢操作
- [ ] 重启后翻一眼 `logs/latest.log`，没有 `导入插件 … 失败` / `实例化 … 时失败`
- [ ] 改完前端不用重启，改完 Python 必须重启
