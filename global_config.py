from pathlib import Path
from pydantic import BaseModel, Field

GLOBAL_CONFIG_PATH = Path('./global_config.json')

class GlobalConfig(BaseModel):
    ip: str = Field(default='0.0.0.0')
    port: int = Field(default=23535)
    
    plugin_path: Path = Field(default=Path('./plugins'))