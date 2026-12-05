from functools import lru_cache
from pathlib import Path
from typing import Type

from pydantic import Field
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """业务配置只从 backend/.env 读取，不读取操作系统环境变量。"""

    model_config = SettingsConfigDict(
        env_file=BACKEND_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "easy-func-backend"
    host: str = "0.0.0.0"
    port: int = 8007
    storage_dir: str = "Storage"
    cors_origins: str = "http://localhost:5175,http://127.0.0.1:5175"

    bailian_api_key: str = Field(default="")
    bailian_asr_url: str = (
        "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
    )
    bailian_asr_model: str = "qwen3-asr-flash"
    bailian_asr_enable_itn: bool = False
    bailian_asr_language: str = "zh"
    bailian_asr_timeout_seconds: float = 60.0

    bailian_tts_url: str = (
        "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
    )
    bailian_tts_model: str = "qwen3-tts-flash"
    bailian_tts_voice: str = "Cherry"
    bailian_tts_language: str = "Chinese"
    bailian_tts_timeout_seconds: float = 60.0

    deepseek_api_key: str = Field(default="")
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-flash"
    deepseek_timeout_seconds: float = 60.0

    amap_maps_api_key: str = Field(default="")
    amap_mcp_url: str = "https://mcp.amap.com/mcp"
    amap_mcp_timeout_seconds: float = 120.0
    amap_meet_keywords: str = "咖啡馆|商场|公园"
    amap_meet_radius_meters: int = 3000

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: Type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return init_settings, dotenv_settings

    @property
    def storage_path(self) -> Path:
        path = Path(self.storage_dir)
        if not path.is_absolute():
            path = BACKEND_ROOT / path
        return path

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
