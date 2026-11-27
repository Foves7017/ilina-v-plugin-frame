# -*- coding: utf-8 -*-
"""HTTP 服务器：基于 FastAPI + uvicorn。

插件通过 PluginLoader 注册页面（PageData），本模块将它们挂载到 FastAPI 应用上。
页面函数的参数由 FastAPI 按签名自动解析（query / body / path 均可）。
页面函数的返回值约定：
- bytes  → 原样作为响应体，Content-Type 用 PageData.content_type
- str    → 以 utf-8 编码后作为响应体
- 其他   → 交给 FastAPI 序列化为 JSON（返回 application/json）
"""
import inspect

from logging import getLogger
from pathlib import Path

from fastapi import FastAPI
from FovesConfig import ConfigLoader
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

from global_config import GLOBAL_CONFIG_PATH, GlobalConfig
from mcp_hub import mcp_app
from plugin_base import Methods
from plugin_loader import get_plugin_loader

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
    """创建 FastAPI 应用，并将插件注册的页面挂载为路由。"""
    # MCP 子应用的 lifespan 必须接到主应用上，否则其会话管理器未启动、连接即报错
    app = FastAPI(lifespan=mcp_app.lifespan)
    loader = get_plugin_loader()

    for method, name in _METHOD_NAMES.items():
        for path, page in loader.pages[method].items():
            handler = make_handler(page)
            # FastAPI 以函数名区分路由，同一 path 挂到不同 method 时需要唯一名字
            handler.__name__ = f'page_{path.strip("/").replace("/", "_")}_{name.lower()}'
            app.add_api_route(path, handler, methods=[name])

    # 全局静态资源：工作区根 assets/ → /assets/*（公共资源，如 sashimi-ui），不存在则跳过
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
        if GLOBAL_CONFIG_PATH.exists():
            self.cfg = ConfigLoader(GLOBAL_CONFIG_PATH, GlobalConfig).readonly()
        else:
            self.cfg = ConfigLoader(GLOBAL_CONFIG_PATH, GlobalConfig).overwrite(GlobalConfig())
        self.app = app  # 模块级 ASGI 应用，见文件底部

    def run(self) -> None:
        import uvicorn

        self.log.info('启动服务器')
        # uvicorn 自带日志，关掉它的 log_config 以免和 FovesLog 的配置打架
        uvicorn.run(self.app, host=self.cfg.ip, port=self.cfg.port, log_config=None)


# 模块级 ASGI 应用：既供 Server.run 使用，也支持直接 `uvicorn server:app` 启动
app = create_app()
