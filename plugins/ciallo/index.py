from pydantic import BaseModel

from plugin_base import Plugin, PageData, Methods
from mcp_hub import mcp

class CialloBody(BaseModel):
    """POST /ciallo 的请求体"""
    name: str = 'Undef'
    times: int = 1

class Index(Plugin):
    def __init__(self) -> None:
        super().__init__()
        self.pages = [
            PageData(
                path='/ciallo',
                func=self.ciallo,
                method=Methods.GET,
                content_type='text/plain; charset=utf-8'
            ),
            PageData(
                path='/ciallo',
                func=self.ciallo_post,
                method=Methods.POST,
                content_type='application/json'  # 返回 dict 时实际由 FastAPI 输出 JSON
            ),
        ]
        # MCP 工具要在实例化之后注册（绑定方法），fastmcp 不接受类体里带 self 的 @mcp.tool
        mcp.tool(self.ciallo)

    def ciallo(self, name: str = 'Undef') -> str:
        return f'{name}, Ciallo～(∠・ω< )⌒☆'

    def ciallo_post(self, body: CialloBody) -> dict:
        msg = f'{body.name}, Ciallo～(∠・ω< )⌒☆' * body.times
        return {'msg': msg}