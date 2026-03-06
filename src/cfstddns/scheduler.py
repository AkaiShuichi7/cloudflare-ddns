"""
@description 任务调度核心逻辑
@responsibility 执行 DNS 更新任务：运行测速、获取最优 IP、更新 Cloudflare DNS 记录
"""

import httpx
from loguru import logger

from cfstddns.cloudflare import get_cloudflare_client
from cfstddns.config import Settings
from cfstddns.speedtest import get_top_ips, run_speedtest


async def run_update_task(settings: Settings, http_client: httpx.AsyncClient) -> None:
    """执行一次完整的 DNS 更新任务。

    流程：运行测速 → 提取最优 IP → 逐一更新 DNS 记录。
    为避免 Cloudflare API 速率限制，DNS 更新采用串行方式。

    Args:
        settings: 应用配置实例
        http_client: 外部注入的 httpx 异步客户端
    """
    logger.info("开始执行 DNS 更新任务")

    # 1. 执行测速
    result_path = await run_speedtest(http_client, settings)
    if result_path is None:
        logger.error("测速失败，跳过本次 DNS 更新")
        return

    # 2. 获取最优 IP 列表（数量与主机名数量一致）
    ips = get_top_ips(settings.data_dir, count=len(settings.cf_hostnames))
    if not ips:
        logger.error("未能获取有效 IP 地址，跳过本次 DNS 更新")
        return

    # 3. 创建 Cloudflare 客户端
    cf_client = get_cloudflare_client(settings, http_client)

    # 4. 串行更新 DNS 记录（禁止 asyncio.gather 并发，避免 API 速率限制）
    for hostname, ip in zip(settings.cf_hostnames, ips, strict=False):
        success = await cf_client.update_dns_record(hostname, ip, settings.record_type)
        if success:
            logger.info("主机 {} 的 DNS 记录已更新为 {}", hostname, ip)
        else:
            logger.error("主机 {} 的 DNS 记录更新失败", hostname)

    logger.info("DNS 更新任务执行完毕")
