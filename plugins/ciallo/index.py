from pathlib import Path

from pydantic import BaseModel

from plugin_base import Plugin, PageData, Methods, HTML, JSON, TEXT
from mcp_hub import mcp

from utils import *

# 页面文件所在目录。server.py 会把 plugins/<插件名>/static/ 自动挂到 /<插件名>/static/*
STATIC_DIR = Path(__file__).parent / 'static'

class CialloBody(BaseModel):
    """POST /ciallo 的请求体"""
    name: str = 'Undef'
    times: int = 1

class Index(Plugin):
    def __init__(self) -> None:
        super().__init__()
        self.pages = [
            # 浏览器打开 /ciallo 看页面（HTML / CSS / JS 拆在 static/ 三件里）
            PageData(
                path='/ciallo',
                func=self.page,
                method=Methods.GET,
                content_type=HTML
            ),
            # 纯文本问候，脚本和 README 里演示的都是它
            PageData(
                path='/ciallo/text',
                func=self.ciallo,
                method=Methods.GET,
                content_type=TEXT
            ),
            PageData(
                path='/ciallo',
                func=self.ciallo_post,
                method=Methods.POST,
                content_type=JSON  # 返回 dict 时实际由 FastAPI 输出 JSON
            ),
        ]
        # MCP 工具要在实例化之后注册（绑定方法），fastmcp 不接受类体里带 self 的 @mcp.tool
        mcp.tool(self.ciallo)

    def page(self) -> bytes | str:
        """ 返回示例页；文件没了就给一句人话，别直接 500 """
        index = STATIC_DIR / 'index.html'
        try:
            return index.read_bytes()
        except OSError:
            return f'<!DOCTYPE html><meta charset="utf-8"><h1>页面文件缺失</h1><p>{index}</p>'

    def ciallo(self, name: str = 'Undef') -> str:
        return f'{name}, Ciallo～(∠・ω< )⌒☆'

    def ciallo_post(self, body: CialloBody) -> dict:
        msg = f'{body.name}, Ciallo～(∠・ω< )⌒☆' * body.times
        return {'msg': msg}
