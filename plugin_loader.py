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
        self.plugins: dict[str, list[Plugin]] = {}
        # 各插件自带的静态资源目录：{插件文件夹名: static 目录路径}
        self.static_dirs: dict[str, Path] = {}
        
        indexs = self.load()
        
        self.instances = self.init_plugin(indexs)
            
        with LoggedTask('解析网页调用', self.log):
            self.pages = self.parse_pages()

    def load(self) -> list[type[Plugin]]:
        with LoggedTask('加载模块', self.log) as task:
            """扫描插件目录，导入每个插件文件夹对应的模块"""
            plugin_path = str(self.cfg.plugin_path)
            # 确保插件目录在 sys.path 中，这样每个子文件夹都能当作模块按名字导入
            if plugin_path not in sys.path:
                sys.path.insert(0, plugin_path)

            indexs = []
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
                    indexs.append(index)
                    task.checkpoint(f'已导入 {index}')

            return indexs
    
    def init_plugin(self, plugins: list[type[Plugin]]) -> list[Plugin]:
        with LoggedTask('实例化模块', self.log) as task:
            instances = []
            for plugin in plugins:
                try:
                    instance = plugin()
                    instances.append(instance)
                    task.checkpoint(f'已实例化 {plugin}')
                except Exception as e:
                    self.log.info(f'实例化 {plugin} 时失败，出现错误：{e}')
            return instances
    
    def parse_pages(self) -> dict[Methods, dict[str, PageData]]:
        result = {m: {} for m in Methods}
        for instance in self.instances:
            for page in instance.pages:
                for key in result.keys():
                    if page.method in key:
                        result[key][page.path] = page
        return result 

instance = None

def get_plugin_loader() -> PluginLoader:
    global instance
    if instance:
        return instance
    else:
        instance = PluginLoader()
        return instance