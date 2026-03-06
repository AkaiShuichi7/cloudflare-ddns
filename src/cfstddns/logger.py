"""
@description loguru 日志模块
@responsibility 提供统一的日志配置和输出管理
"""

import sys

from loguru import logger as loguru_logger


def setup_logger(level: str = "INFO") -> None:
    """
    设置日志系统配置

    移除 loguru 默认处理器，配置自定义 stderr sink。

    参数:
        level: 日志级别，默认为 INFO（支持 DEBUG, INFO, WARNING, ERROR, CRITICAL）
    """
    # 移除 loguru 默认 handler
    loguru_logger.remove()

    # 添加自定义 stderr sink 配置
    loguru_logger.add(
        sys.stderr,
        format="{time:YYYY-MM-DD HH:mm:ss} | {level:<8} | {name}:{line} - {message}",
        level=level,
    )
