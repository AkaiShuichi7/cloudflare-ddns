"""
@description 任务调度核心逻辑
@responsibility 执行 DNS 更新任务：运行测速、获取最优 IP、更新 Cloudflare DNS 记录
"""

import httpx
from loguru import logger

from cfstddns.cloudflare import get_cloudflare_client
from cfstddns.config import Settings
from cfstddns.speedtest import get_top_ips, run_speedtest
from pathlib import Path



def _log_speedtest_summary(data_dir: Path, max_rows: int = 10) -> None:
    """读取 result.csv 并以格式化表格输出测速结果摘要。
    
    若文件不存在或无有效数据，静默跳过表格输出。
    
    Args:
        data_dir: 数据目录路径（包含 result.csv）
        max_rows: 最多显示的行数，默认 10
    """
    import csv
    
    result_file = data_dir / "result.csv"
    if not result_file.exists():
        return
    
    try:
        with open(result_file, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)[:max_rows]
        
        if not rows:
            return
        
        # 构建格式化表格
        header = f"{'IP 地址':<18} {'延迟(ms)':<10} {'速度(MB/s)':<12} {'丢包率':<8} {'地区'}"
        separator = "-" * len(header)
        lines = [separator, header, separator]
        
        for row in rows:
            ip = row.get("IP 地址", "").ljust(18)
            latency = row.get("平均延迟", "").ljust(10)
            speed = row.get("下载速度(MB/s)", "").ljust(12)
            loss = row.get("丢包率", "").ljust(8)
            colo = row.get("地区码", "")
            lines.append(f"{ip} {latency} {speed} {loss} {colo}")
        
        lines.append(separator)
        logger.info("测速结果摘要（前 {} 条）：\n{}", len(rows), "\n".join(lines))
    
    except Exception as e:
        logger.warning("读取测速结果摘要失败：{}", e)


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
        logger.warning("测速未产生结果，跳过本次 DNS 更新")
        return
    
    # 2. 打印测速结果摘要
    _log_speedtest_summary(settings.data_dir)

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
