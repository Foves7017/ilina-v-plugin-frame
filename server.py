# -*- coding: utf-8 -*-
"""HTTP 服务器：基于 FastAPI + uvicorn。

插件通过 PluginLoader 注册页面（PageData），本模块将它们挂载到 FastAPI 应用上。
页面函数的参数由 FastAPI 按签名自动解析（query / body / path 均可）。
页面函数的返回值约定：
- bytes  → 原样作为响应体，Content-Type 用 PageData.content_type
- str    → 以 utf-8 编码后作为响应体
- 其他   → 交给 FastAPI 序列化为 JSON（返回 application/json）

框架自己还带三条内建路由（不属于任何插件）：
- GET /         首页，直出 frontend/ 的构建产物
- GET /index    老首页地址，重定向到 /
- GET /plugins  插件发现：首页卡片清单
"""
import inspect

from logging import getLogger
from pathlib import Path

from fastapi import FastAPI
from FovesConfig import ConfigLoader
from fastapi.responses import JSONResponse, Response, RedirectResponse
from fastapi.staticfiles import StaticFiles

from global_config import GLOBAL_CONFIG_PATH, GlobalConfig
from mcp_hub import mcp_app
from plugin_base import Methods
from plugin_loader import get_plugin_loader
from utils import REQUEST_USER, REQUEST_DEVICE, MissingIdentity, app_dir, HTML

# 首页产物缺失时给人看的解释，别直接抛 500
_HOME_MISSING_TPL = """<!DOCTYPE html>
<meta charset="utf-8">
<title>首页还没构建</title>
<h1>首页还没构建</h1>
<p>框架在 <code>{path}</code> 找不到首页产物。</p>
<p>在 <code>frontend/</code> 下跑 <code>npm install &amp;&amp; npm run build</code>，
产物会落到 <code>assets/home/</code>。</p>
"""


def load_global_config() -> GlobalConfig:
    """读全局配置；文件不存在就先写一份默认的"""
    if GLOBAL_CONFIG_PATH.exists():
        return ConfigLoader(GLOBAL_CONFIG_PATH, GlobalConfig).readonly()
    return ConfigLoader(GLOBAL_CONFIG_PATH, GlobalConfig).overwrite(GlobalConfig())


class RequestUserMiddleware:
    """把 Nginx 注入的 `X-Ilina-Username` / `X-Ilina-DeviceName`
    分别放进 `utils.REQUEST_USER` / `utils.REQUEST_DEVICE`

    插件靠这个上下文知道「这次请求是谁」，以便按用户分文件存数据。
    MCP 工具也能读到——`get_http_headers()` 那条路只在 MCP 请求里有值，
    HTTP 路由下返回空字典，所以两边共用这一份 ContextVar 才统一。

    写成纯 ASGI 而不是 `BaseHTTPMiddleware`：不缓冲响应体，MCP 的 SSE 长连接安全，
    而且能覆盖 `mount` 进来的子应用（`/mcp` 就是 mount 的）。

    ⚠️ 它只写 ContextVar，**不拦人**。请求没有这个头也照常往下走，
       身份是 None。要不要拒绝由路由函数自己决定（见 `create_app` 里的 `guard_identity`）。

    `X-Ilina-DeviceName` 同理：没有就是 None。但它是**元信息**不是归属依据，
    取不到**不该**拒请求，用它的插件自己回退（`REQUEST_DEVICE.get() or DEVICE_NAME`）。
    """

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope['type'] != 'http':
            await self.app(scope, receive, send)
            return
        raw = dict(scope.get('headers') or [])
        user = raw.get(b'x-ilina-username')
        device = raw.get(b'x-ilina-devicename')
        user_token = REQUEST_USER.set(user.decode('latin-1') if user else None)
        device_token = REQUEST_DEVICE.set(device.decode('latin-1') if device else None)
        try:
            await self.app(scope, receive, send)
        finally:
            REQUEST_USER.reset(user_token)
            REQUEST_DEVICE.reset(device_token)

# Methods 中各标志对应的 HTTP 方法名（用于 add_api_route）
_METHOD_NAMES: dict[Methods, str] = {
    Methods.GET: 'GET',
    Methods.POST: 'POST',
    Methods.PUT: 'PUT',
    Methods.DELETE: 'DELETE',
    Methods.PATCH: 'PATCH',
    Methods.HEAD: 'HEAD',
    Methods.OPTIONS: 'OPTIONS',
}


def make_handler(page):
    """把 PageData 包装成 FastAPI 路由函数。

    - 将插件函数的签名透传给 FastAPI（通过 __signature__），
      使其按类型标注自动解析参数并回传给插件函数；
    - page 本身只存在于闭包里，不出现在函数签名中，避免被当作请求参数。
    """
    func = page.func

    def handler(**kwargs):
        result = func(**kwargs)
        if isinstance(result, bytes):
            return Response(content=result, media_type=page.content_type)
        if isinstance(result, str):
            return Response(content=result.encode('utf-8'), media_type=page.content_type)
        return result  # dict / pydantic model 等，由 FastAPI 序列化为 JSON

    handler.__signature__ = inspect.signature(func)
    return handler


def create_app() -> FastAPI:
    """创建 FastAPI 应用：先挂框架内建路由，再挂插件注册的页面。"""
    # MCP 子应用的 lifespan 必须接到主应用上，否则其会话管理器未启动、连接即报错
    app = FastAPI(lifespan=mcp_app.lifespan)
    # 身份中间件：必须最先装上，插件和 MCP 工具才读得到 REQUEST_USER
    app.add_middleware(RequestUserMiddleware)

    cfg = load_global_config()

    @app.exception_handler(MissingIdentity)
    async def _missing_identity(request, exc):
        """拿不到请求身份时抛的异常 → 401，不去碰任何数据

        不做兜底：没身份就是请求无效。详见 `utils.MissingIdentity` 的说明。
        """
        return JSONResponse({'error': str(exc)}, status_code=401)

    def guard_identity() -> None:
        """内建路由的身份检查

        中间件只写 ContextVar、不挡人，所以「要不要身份」必须由路由自己判断。
        插件各自怎么判是插件的事，这里只管框架自己的三条路由。
        """
        if not cfg.require_identity:
            return
        if REQUEST_USER.get() is None:
            raise MissingIdentity('请求未携带 X-Ilina-Username')

    loader = get_plugin_loader()

    # ────────── 框架内建路由（先注册，插件后注册就抢不走） ──────────
    # `/`、`/index`、`/plugins` 是保留路径，写进 PLUGINS.md。
    HOME_INDEX = app_dir() / 'assets' / 'home' / 'index.html'

    @app.get('/', include_in_schema=False)
    def framework_home() -> Response:
        """首页：直出前端构建产物 assets/home/index.html"""
        guard_identity()
        try:
            return Response(content=HOME_INDEX.read_bytes(), media_type=HTML)
        except OSError:
            return Response(
                content=_HOME_MISSING_TPL.replace('{path}', str(HOME_INDEX)).encode('utf-8'),
                media_type=HTML,
                status_code=503,
            )

    @app.get('/index', include_in_schema=False)
    def framework_index_redirect() -> RedirectResponse:
        """老首页地址：重定向到 /"""
        return RedirectResponse('/', status_code=307)

    @app.get('/plugins')
    def framework_plugins() -> dict:
        """插件发现：首页卡片清单

        每次请求都读 loader 汇总好的结果（启动时算一次，不随请求变化）。
        hidden 的条目在汇总阶段就被滤掉了，前端拿不到。
        """
        guard_identity()
        return {'entries': loader.entries}

    # ────────── 插件注册的路由 ──────────
    for method, name in _METHOD_NAMES.items():
        for path, page in loader.pages[method].items():
            handler = make_handler(page)
            # FastAPI 以函数名区分路由，同一 path 挂到不同 method 时需要唯一名字
            handler.__name__ = f'page_{path.strip("/").replace("/", "_")}_{name.lower()}'
            app.add_api_route(path, handler, methods=[name])

    # ────────── 静态资源 ──────────
    # 全局静态资源：工作区根 assets/ → /assets/*（公共资源；首页产物在 assets/home/ 下），不存在则跳过
    if Path('assets').is_dir():
        app.mount('/assets', StaticFiles(directory='assets'), name='assets')

    # 各插件自带的静态资源：plugins/<名>/static/ → /<插件名>/static/*
    for plugin_name, static_dir in loader.static_dirs.items():
        app.mount(f'/{plugin_name}/static',
                  StaticFiles(directory=static_dir),
                  name=f'static_{plugin_name}')

    # 挂载全局 MCP 单例（mcp_hub.py），端点为 /mcp
    app.mount('/mcp', mcp_app)

    return app


class Server:
    def __init__(self) -> None:
        self.log = getLogger('Server')
        self.cfg = load_global_config()
        self.app = app  # 模块级 ASGI 应用，见文件底部

    def run(self) -> None:
        import uvicorn

        self.log.info('启动服务器')
        # uvicorn 自带日志，关掉它的 log_config 以免和 FovesLog 的配置打架
        uvicorn.run(self.app, host=self.cfg.ip, port=self.cfg.port, log_config=None)


# 模块级 ASGI 应用：既供 Server.run 使用，也支持直接 `uvicorn server:app` 启动
app = create_app()
