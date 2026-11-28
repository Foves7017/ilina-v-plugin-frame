from pathlib import Path
from pydantic import BaseModel, Field

GLOBAL_CONFIG_PATH = Path('./global_config.json')

class GlobalConfig(BaseModel):
    ip: str = Field(default='127.0.0.1')
    port: int = Field(default=23535)
    
    plugin_path: Path = Field(default=Path('./plugins'))