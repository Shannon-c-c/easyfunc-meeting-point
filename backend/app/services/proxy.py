import os

PROXY_ENV_KEYS = (
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "NO_PROXY",
    "http_proxy",
    "https_proxy",
    "all_proxy",
    "no_proxy",
)


def clear_proxy_env_vars() -> None:
    """在初始化 HTTP 客户端前清除进程内代理相关环境变量。"""
    for key in PROXY_ENV_KEYS:
        os.environ.pop(key, None)
