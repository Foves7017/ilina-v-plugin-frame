from pathlib import Path
from pydantic import BaseModel, Field
from FovesConfig import ConfigLoader


GLOBAL_CONFIG_PATH = Path('./global_config.json')

class GlobalConfig(BaseModel):
    ip: str = Field(default='127.0.0.1')
    port: int = Field(default=23535)
    
    plugin_path: Path = Field(default=Path('./plugins'))

    # 内建路由（`/` 首页、`/plugins` 插件清单）是否要求请求带 `X-Ilina-Username`
    # 默认 True：线上走 Nginx 的 auth_request，请求一定会带上这个头。
    # 本机直连 127.0.0.1 时没有这个头，调页面时可以临时改成 false——
    # 注意这只影响框架内建路由，各插件自己怎么判身份是插件的事。
    require_identity: bool = Field(default=True)

    # uvicorn 收到退出信号时，最多等待的链接时长
    uvicorn_timeout_graceful_shutdown: int|None = None

def load_global_config() -> GlobalConfig:
    """读全局配置；文件不存在就先写一份默认的"""
    if GLOBAL_CONFIG_PATH.exists():
        return ConfigLoader(GLOBAL_CONFIG_PATH, GlobalConfig).readonly()
    return ConfigLoader(GLOBAL_CONFIG_PATH, GlobalConfig).overwrite(GlobalConfig())
