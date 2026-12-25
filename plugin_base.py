# 所有插件的基类
from pydantic import BaseModel, Field
from typing import Callable
from enum import IntFlag

class Methods(IntFlag):
    """HTTP 方法枚举，使用位标志表示。

    ⚠️ 一条 PageData 只能挂一个方法。加载器是按单个方法逐个比对的，
    用 `Methods.GET | Methods.POST` 组合出来的值哪个方法都认不下，
    那条路由会静默 404（没有任何日志）。要一个路径支持多个方法，
    就给每个方法各写一条 PageData，func 复用同一个。
    """
    GET = 0b00000001
    POST = 0b00000010
    PUT = 0b00000100
    DELETE = 0b00001000
    PATCH = 0b00010000
    HEAD = 0b00100000
    OPTIONS = 0b01000000

JSON = 'application/json'
HTML = 'text/html; charset=utf-8'
TEXT = 'text/plain; charset=utf-8'
MARKDOWN = 'text/markdown; charset=utf-8'

class PageData(BaseModel):
    # 页面位置
    path: str
    # 内容生成函数
    func: Callable
    # 响应方法（一个值，不要用 | 组合）
    method: Methods
    # 内容种类
    content_type: str 

class Entry(BaseModel):
    """首页入口卡片：插件在这里声明「我要出现在首页，叫什么、排第几」

    不写就什么都不出现，所以不需要黑名单——示例插件、纯接口插件
    默认就从首页消失。
    """
    # 卡片标题
    title: str
    # 卡片描述，一行话
    description: str = ''
    # 卡片角标；留空时前端退回插件目录名
    tag: str = ''
    # 排序，小的在前；同序号按插件名排
    order: int = 100
    # 卡片指向的页面
    path: str
    # 临时从首页下架（不删代码）
    hidden: bool = False

class Plugin:
    # 首页入口卡片。直接写类属性，不用进 __init__：
    #     class Index(Plugin):
    #         entries = [Entry(title='待办事件', description='...', path='/events')]
    # 默认空列表 = 这个插件不出现在首页。
    entries: list[Entry] = []

    def __init__(self) -> None:
        # 页面导航，当访问对应的页面时，会调用对应的函数，并将返回值返回
        self.pages: list[PageData] = []
        # 从类属性拷一份给实例：基类的空列表是所有子类共享的，
        # 谁要是顺手写了 self.entries.append(...)，会把别人的首页也改了
        self.entries: list[Entry] = list(type(self).entries)
        # 在启动时/结束时会触发的函数，用于一些初始化/收尾工作
        self.startup_functions: list[Callable] = []
        self.shutdown_functions: list[Callable] = []

"""
═══════════════════════════════════════════════════════════════════
 插件编写说明
═══════════════════════════════════════════════════════════════════

一个插件 = plugins/ 下的一个文件夹（目录名 = 插件名 = 模块名），
其中必须导出一个名为 Index 的类，并继承 plugin_base.Plugin：

    # plugins/示例/index.py
    from plugin_base import Plugin, PageData, Methods

    class Index(Plugin):
        def __init__(self) -> None:
            super().__init__()
            self.pages = [
                PageData(
                    path='/示例',              # 访问路径
                    func=self.示例页,           # 处理函数（绑定方法）
                    method=Methods.GET,        # HTTP 方法，一个值；要多个就写多条 PageData
                    content_type='text/plain; charset=utf-8',
                )
            ]

宿主在启动时扫描 plugins/ 目录，导入每个插件模块，
实例化 module.Index 并汇总其 self.pages 注册为路由。

◆ 页面函数（PageData.func）
- 参数按函数签名自动解析：普通标量参数收 query，
  标注为 pydantic 模型 / dict 的参数收请求体，
  路径中的 {占位符} 对应同名参数。
- 返回值约定：bytes 按原样响应（Content-Type 用 PageData.content_type）；
  str 以 utf-8 编码后响应；dict / pydantic 模型序列化为 JSON。

◆ MCP 工具（可选）
插件可以通过全局单例把函数暴露为 MCP 工具，供 MCP 客户端调用：

    from mcp_hub import mcp

    class Index(Plugin):
        def __init__(self) -> None:
            super().__init__()
            mcp.tool(self.示例页)   # 注意：必须在 __init__ 里注册绑定方法，
            ...                    # fastmcp 不接受类体内 @mcp.tool 装饰实例方法

◆ 静态资源
- 插件目录下的 static/ 子目录会自动挂载到 /<插件名>/static/*：
      plugins/list/static/page.css → /list/static/page.css
- 工作区根的 assets/ 目录会挂载到 /assets/*，用于放公共资源（如 sashimi-ui）
- 页面里直接用上面的绝对路径引用即可，无需注册任何路由

"""
