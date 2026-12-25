# 插件加载器：扫描插件目录，每个子文件夹视作一个插件模块（包），导入并收集其中的 Plugin 实例
import os
import sys

from typing import Callable
from pathlib import Path
from logging import getLogger
from FovesLog import LoggedTask
from importlib import import_module
from FovesConfig import ConfigLoader
from global_config import GLOBAL_CONFIG_PATH, GlobalConfig
from plugin_base import Plugin, Methods, PageData

class PluginLoader:
    def __init__(self) -> None:
        self.log = getLogger('PluginLoader')
        self.cfg = ConfigLoader(GLOBAL_CONFIG_PATH, GlobalConfig).readonly()
        # 已加载的插件：{插件文件夹名: Plugin 实例列表}
        # 之前这个字典只声明、从来没被填过，插件名在 init_plugin 之后就丢了。
        # 首页要列出「哪个卡片来自哪个插件」，所以现在真的填上。
        self.plugins: dict[str, list[Plugin]] = {}
        # 各插件自带的静态资源目录：{插件文件夹名: static 目录路径}
        self.static_dirs: dict[str, Path] = {}
        # 每条路由属于哪个插件：{HTTP 方法: {路径: 插件名}}
        self.path_owner: dict[Methods, dict[str, str]] = {m: {} for m in Methods}
        # 全部路由：{HTTP 方法: {路径: PageData}}
        self.pages: dict[Methods, dict[str, PageData]] = {}
        # 首页入口卡片（已按 order 排好序，hidden 的不在里面）
        self.entries: list[dict] = []
        # 初始/结束函数
        self.startup_functions_dict: dict[str, list[Callable]] = {}
        self.shutdown_functions_dict: dict[str, list[Callable]] = {}

        indexs = self.load()

        self.init_plugin(indexs)

        with LoggedTask('解析网页调用', self.log):
            self.pages = self.parse_pages()
        with LoggedTask('汇总首页入口', self.log):
            self.entries = self.collect_entries()
        with LoggedTask('汇总生命周期函数', self.log):
            self.collect_lifecycle_functions()

    def load(self) -> dict[str, type[Plugin]]:
        """扫描插件目录，导入每个插件文件夹对应的模块，返回 {插件名: Index 类}"""
        indexs: dict[str, type[Plugin]] = {}
        with LoggedTask('加载模块', self.log) as task:
            plugin_path = str(self.cfg.plugin_path)
            # 确保插件目录在 sys.path 中，这样每个子文件夹都能当作模块按名字导入
            if plugin_path not in sys.path:
                sys.path.insert(0, plugin_path)

            for name in os.listdir(plugin_path):
                # 跳过非文件夹和以 _ 或 . 开头的目录（如 __pycache__）
                if name.startswith('_') or name.startswith('.'):
                    continue
                if not (Path(plugin_path) / name).is_dir():
                    continue

                # 收集插件自带的静态资源目录（约定 static/，由 server 挂到 /<插件名>/static/*）
                static_dir = Path(plugin_path) / name / 'static'
                if static_dir.is_dir():
                    self.static_dirs[name] = static_dir

                try:
                    mod = import_module(name)
                except Exception:
                    self.log.exception('导入插件 %s 失败', name)
                    continue

                index = getattr(mod, 'Index', None)
                if index:
                    indexs[name] = index
                    task.checkpoint(f'已导入 {index}')

            return indexs

    def init_plugin(self, indexs: dict[str, type[Plugin]]) -> None:
        """实例化每个 Index 类，按插件名登记到 self.plugins"""
        with LoggedTask('实例化模块', self.log) as task:
            for name, index in indexs.items():
                try:
                    instance = index()
                except Exception as e:
                    self.log.info(f'实例化 {index} 时失败，出现错误：{e}')
                    continue
                self.plugins.setdefault(name, []).append(instance)
                task.checkpoint(f'已实例化 {name}')

    def parse_pages(self) -> dict[Methods, dict[str, PageData]]:
        """按方法汇总全部路由，顺手记下每条路由属于哪个插件"""
        result: dict[Methods, dict[str, PageData]] = {m: {} for m in Methods}
        for name, instances in self.plugins.items():
            for instance in instances:
                for page in instance.pages:
                    for key in result.keys():
                        if page.method in key:
                            result[key][page.path] = page
                            self.path_owner[key][page.path] = name
        return result

    def collect_lifecycle_functions(self) -> None:
        """汇总各插件的 startup / shutdown 函数，按插件名合并：{插件名: [函数, ...]}"""
        for name, instances in self.plugins.items():
            self.startup_functions_dict[name] = [
                func for instance in instances for func in instance.startup_functions
            ]
            self.shutdown_functions_dict[name] = [
                func for instance in instances for func in instance.shutdown_functions
            ]

    def collect_entries(self) -> list[dict]:
        """汇总各插件声明的首页入口，按 (order, 插件名, 标题) 排序

        - hidden 的不进清单：前端连数据都拿不到，不靠前端配合隐藏
        - 写了 path 但对应 GET 路由不存在只 warning、卡片仍保留：
          可能是外部链接，也可能是别的服务在后面兜底
        """
        cards: list[dict] = []
        for name, instances in self.plugins.items():
            for instance in instances:
                for entry in instance.entries:
                    if entry.hidden:
                        continue
                    if entry.path not in self.pages[Methods.GET]:
                        self.log.warning(
                            '插件 %s 的入口 %r 指向 %s，但没有 GET 路由注册在这个路径上',
                            name, entry.title, entry.path)
                    cards.append({
                        'plugin': name,
                        'title': entry.title,
                        'description': entry.description,
                        'tag': entry.tag or name,
                        'order': entry.order,
                        'path': entry.path,
                    })
        cards.sort(key=lambda card: (card['order'], card['plugin'], card['title']))
        return cards

instance = None

def get_plugin_loader() -> PluginLoader:
    global instance
    if instance:
        return instance
    else:
        instance = PluginLoader()
        return instance
