import sys
from pathlib import Path
from datetime import datetime
from uuid import UUID, uuid7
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