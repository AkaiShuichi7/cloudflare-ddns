"""
@description 应用程序入口点
@responsibility 初始化配置、日志、HTTP 客户端，启动调度器并优雅关闭
"""

import asyncio
import signal

import httpx
from apscheduler.schedulers.background import BackgroundScheduler  # type: ignore[import-untyped]
from apscheduler.triggers.cron import CronTrigger  # type: ignore[import-untyped]
from loguru import logger

from cfstddns.config import Settings
from cfstddns.logger import setup_logger
from cfstddns.scheduler import run_update_task


async def main() -> None:
    """应用主函数：初始化环境、执行启动任务、启动定时调度。"""
    setup_logger()
    settings = Settings()  # type: ignore[call-arg]

    async with httpx.AsyncClient() as http_client:
        # 启动时立即执行一次（如果配置开启）
        if settings.run_on_startup:
            logger.info("启动时立即执行一次 DNS 更新任务")
            await run_update_task(settings, http_client)

        # 若配置了 Cron 计划，启动 APScheduler 后台调度器
        if settings.cron_schedule:
            scheduler = BackgroundScheduler()
            trigger = CronTrigger.from_crontab(settings.cron_schedule)

            # 使用 lambda 捕获 settings 和 http_client
            scheduler.add_job(
                lambda: asyncio.run(run_update_task(settings, http_client)),
                trigger,
            )
            scheduler.start()
            logger.info("调度器已启动，Cron 计划: {}", settings.cron_schedule)

            # 优雅关闭：监听 SIGTERM / SIGINT 信号
            stop_event = asyncio.Event()
            loop = asyncio.get_event_loop()
            for sig in (signal.SIGTERM, signal.SIGINT):
                loop.add_signal_handler(sig, stop_event.set)

            await stop_event.wait()
            scheduler.shutdown()
            logger.info("调度器已关闭")


def cli_entry() -> None:
    """同步入口点：供 pyproject.toml [project.scripts] 调用。"""
    asyncio.run(main())


if __name__ == "__main__":
    asyncio.run(main())
