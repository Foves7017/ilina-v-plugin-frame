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

from pathlib import Path
from logging import getLogger

from fastapi import FastAPI
from FovesLog import LoggedTask
from fastapi.responses import Response, RedirectResponse
from fastapi.staticfiles import StaticFiles

from utils import app_dir
from mcp_hub import mcp_app
from plugin_base import Methods, HTML
from request_user import RequestUserMiddleware, guard_identity, install_identity_handler
from plugin_loader import get_plugin_loader
from global_config import load_global_config

# 首页产物缺失时给人看的解释，别直接抛 500
_HOME_MISSING_TPL = """<!DOCTYPE html>
<meta charset="utf-8">
<title>首页还没构建</title>
<h1>首页还没构建</h1>
<p>框架在 <code>{path}</code> 找不到首页产物。</p>
<p>在 <code>frontend/</code> 下跑 <code>npm install &amp;&amp; npm run build</code>，
产物会落到 <code>assets/home/</code>。</p>
"""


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

    install_identity_handler(app)

    loader = get_plugin_loader()

    # ────────── 框架内建路由（先注册，插件后注册就抢不走） ──────────
    # `/`、`/index`、`/plugins` 是保留路径，写进 PLUGINS.md。
    HOME_INDEX = app_dir() / 'assets' / 'home' / 'index.html'

    @app.get('/', include_in_schema=False)
    def framework_home() -> Response:
        """首页：直出前端构建产物 assets/home/index.html"""
        guard_identity(cfg.require_identity)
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
        guard_identity(cfg.require_identity)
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
        loader = get_plugin_loader()
        with LoggedTask('进行启动调用', self.log) as task:
            for plugin, funcs in loader.startup_functions_dict.items():
                for func in funcs:
                    res = func()
                    if res:
                        append = f'，返回值为 {res}'
                    else:
                        append = ''
                    task.checkpoint(f'已调用 {plugin} 插件的 {func.__name__} 函数{append}')


        # uvicorn 自带日志，关掉它的 log_config 以免和 FovesLog 的配置打架
        uvicorn.run(self.app, host=self.cfg.ip, port=self.cfg.port, log_config=None, timeout_graceful_shutdown=self.cfg.uvicorn_timeout_graceful_shutdown)

        with LoggedTask('进行收尾调用', self.log) as task:
            for plugin, funcs in loader.shutdown_functions_dict.items():
                for func in funcs:
                    res = func()
                    if res:
                        append = f'，返回值为 {res}'
                    else:
                        append = ''
                    task.checkpoint(f'已调用 {plugin} 插件的 {func.__name__} 函数{append}')


# 模块级 ASGI 应用：既供 Server.run 使用，也支持直接 `uvicorn server:app` 启动
app = create_app()
