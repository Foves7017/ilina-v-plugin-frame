import sys
from pathlib import Path
from datetime import datetime
from uuid import UUID, uuid7
from contextvars import ContextVar
from pydantic import BaseModel
from FovesConfig import ConfigLoader

def format_time(timestamp: float) -> str:
    """ 把时间戳格式化成 `2026-11-23 18:09:12,216`（毫秒三位、逗号分隔、不含中括号）。

    先按毫秒四舍五入取整，再把「秒」和「毫秒」分开拼——直接用 strftime 的 %f 再截断
    会因为浮点误差把 216 显示成 215，而且 .9999 这种进位也进不去。
    """
    total_ms = round(timestamp * 1000)
    seconds, ms = divmod(total_ms, 1000)
    return datetime.fromtimestamp(seconds).strftime('%Y-%m-%d %H:%M:%S,') + f'{ms:03d}'

def get_time() -> str:
    """ 返回当前时间的格式化字符串：`2026-11-23 18:09:12,216`（同 format_time） """
    return format_time(datetime.now().timestamp())

NULL_UUID = UUID('00000000-0000-0000-0000-000000000000')

def get_uuid() -> UUID:
    """ 生成 UUID，仅保证与 NULL_UUID 不同，不保证唯一 """
    uuid = NULL_UUID
    while uuid == NULL_UUID:
        uuid = uuid7()
    return uuid

def app_dir() -> Path:
    """ 获取运行目录 """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path('.')

CONFIG_PATH = app_dir()/'config'
CONFIG_LOCAL_PATH = app_dir()/'config_local'

JSON = 'application/json'
HTML = 'text/html; charset=utf-8'
TEXT = 'text/plain; charset=utf-8'
MARKDOWN = 'text/markdown; charset=utf-8'

class LocalData(BaseModel):
    # 本机标识。给默认值是为了让"刚 clone 下来、还没有 config_local/ 的新人"能直接跑起来
    DEVICE_NAME: str = 'dev'

cfg = ConfigLoader(CONFIG_LOCAL_PATH/'local_data.json', LocalData).readonly()
DEVICE_NAME = cfg.DEVICE_NAME


# ─────────────────────────── 请求身份 ───────────────────────────

REQUEST_USER: ContextVar[str | None] = ContextVar('ilina_request_user', default=None)
""" 当前请求的用户名（Nginx 注入的 `X-Ilina-Username`）

由 `server.py` 的 `RequestUserMiddleware` 在每个 HTTP 请求进来时写入，
请求结束时复位。MCP 工具（同步函数跑在 anyio 线程池里）同样读得到——
实测 200 并发各自拿到自己的值，不串味。

⚠️ 全进程只能有这一份。要是某个插件自己再 `ContextVar('ilina_request_user')`
   建一个同名的，写和读就不是同一个对象，下游永远读到 None（而且不报错）。
"""


# ─────────────────────────── 请求无效 ───────────────────────────

class MissingIdentity(Exception):
    """请求没带 `X-Ilina-Username`，无法确定数据归属

    由 `server.py` 转成 401，插件里一旦拿不到身份就直接抛它，**什么都不做**。

    ⚠️ 不做兜底。回退到某个固定身份看似方便，实际是把「这个请求无效」悄悄
       变成「所有请求都归同一个人」——并发下所有人的数据合流进一个文件，
       而 `ConfigLoader` 的读改写在没有锁时实测丢失率 93%。宁可当场 401。
    """


# ─────────────────────────── 请求设备 ───────────────────────────

REQUEST_DEVICE: ContextVar[str | None] = ContextVar('ilina_request_device', default=None)
"""当前请求的设备名（Nginx 注入的 `X-Ilina-DeviceName`）

由 `server.py` 的 `RequestUserMiddleware` 与 `REQUEST_USER` **一起写入、一起复位**。

值来自鉴权服务（`verify_nginx.py`）注入的第二个头：
- 走 API-Key：真实设备名
- 走 Cookie 会话：占位符 `browser`（常量 `BROWSER_DEVICE_NAME`）——
  它**不是**设备名，别拿它去查设备表

⚠️ 它只是元信息，不是数据归属。取不到时**不要**像 `MissingIdentity` 那样拒服务，
   由用它的人回退到一个默认值即可（例如 `DEVICE_NAME`）。

典型用法（写进数据的「是谁产生的」字段，而不是决定数据存哪里）：

    device = REQUEST_DEVICE.get() or DEVICE_NAME

⚠️ 与 `REQUEST_USER` 同理：全进程只能有这一份，插件别自己再建一个同名的。
"""
