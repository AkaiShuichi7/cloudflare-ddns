"""
@description 异步 Cloudflare DNS API 客户端
@responsibility 封装 Cloudflare API 调用，提供 DNS 记录的查询与更新功能
"""

import asyncio
import httpx
from loguru import logger

from cfstddns.config import Settings

# Cloudflare API 基础地址
BASE_URL = "https://api.cloudflare.com/client/v4"


class CloudflareClient:
    """异步 Cloudflare DNS API 客户端，负责 DNS 记录的查询与更新。"""

    def __init__(self, api_token: str, zone_id: str, client: httpx.AsyncClient) -> None:
        """初始化客户端。

        Args:
            api_token: Cloudflare API Bearer Token
            zone_id: 域名区域 ID
            client: 外部注入的 httpx 异步客户端
        """
        self.api_token = api_token
        self.zone_id = zone_id
        self.client = client
        self.headers = {
            "Authorization": f"Bearer {api_token}",
            "Content-Type": "application/json",
        }

    async def get_dns_record(self, hostname: str, record_type: str) -> dict | None:
        """根据主机名和记录类型查询 DNS 记录。

        Args:
            hostname: 完整主机名（例如 sub.example.com）
            record_type: DNS 记录类型（"A" 或 "AAAA"）

        Returns:
            匹配的第一条 DNS 记录字典，未找到则返回 None
        """
        url = f"{BASE_URL}/zones/{self.zone_id}/dns_records"
        params = {"type": record_type, "name": hostname}

        for attempt in range(3):
            try:
                response = await self.client.get(url, headers=self.headers, params=params)
                response.raise_for_status()
                data = response.json()

                if data.get("success") and data.get("result"):
                    record = data["result"][0]
                    logger.debug(
                        "查询到 {} 的 {} 记录：{}",
                        hostname,
                        record_type,
                        record.get("content"),
                    )
                    return record

                logger.debug("未找到 {} 的 {} 记录", hostname, record_type)
                return None

            except httpx.HTTPStatusError as e:
                logger.error(
                    "查询 DNS 记录失败（HTTP {}）：{}",
                    e.response.status_code,
                    e.response.text,
                )
                return None
            except httpx.HTTPError as e:
                if attempt < 2:
                    logger.warning(
                        "查询 DNS 记录网络异常，1 秒后重试 ({}/3)：{!r}",
                        attempt + 1,
                        e,
                    )
                    await asyncio.sleep(1)
                else:
                    logger.error("查询 DNS 记录网络异常（最终失败）：{!r}", e)
                    raise
        return None

    async def update_dns_record(self, hostname: str, ip_address: str, record_type: str) -> bool:
        """更新或创建 DNS 记录。

        先查询现有记录，若存在则更新（PUT），否则创建（POST）。
        TTL 固定为 60 秒，proxied 固定为 False。

        Args:
            hostname: 完整主机名
            ip_address: 目标 IP 地址（IPv4 或 IPv6）
            record_type: DNS 记录类型（"A" 或 "AAAA"，由调用方传入）

        Returns:
            操作成功返回 True，失败返回 False
        """
        # 构造请求载荷，TTL 和 proxied 硬编码
        payload = {
            "type": record_type,
            "name": hostname,
            "content": ip_address,
            "ttl": 60,
            "proxied": False,
        }

        try:
            existing = await self.get_dns_record(hostname, record_type)
        except httpx.HTTPError as e:
            logger.error("获取 DNS 记录时网络异常，跳过更新 {}：{!r}", hostname, e)
            return False
        for attempt in range(3):
            try:
                if existing:
                    # 更新现有记录
                    record_id = existing["id"]
                    url = f"{BASE_URL}/zones/{self.zone_id}/dns_records/{record_id}"
                    logger.info(
                        "正在更新 {} 的 {} 记录为 {}",
                        hostname,
                        record_type,
                        ip_address,
                    )
                    response = await self.client.put(url, headers=self.headers, json=payload)
                else:
                    # 创建新记录
                    url = f"{BASE_URL}/zones/{self.zone_id}/dns_records"
                    logger.info(
                        "正在为 {} 创建 {} 记录，IP 为 {}",
                        hostname,
                        record_type,
                        ip_address,
                    )
                    response = await self.client.post(url, headers=self.headers, json=payload)

                response.raise_for_status()
                data = response.json()

                if data.get("success"):
                    logger.info(
                        "{} 的 {} 记录已成功更新为 {}",
                        hostname,
                        record_type,
                        ip_address,
                    )
                    return True

                logger.error(
                    "更新 {} 的 DNS 记录失败：API 返回 success=false",
                    hostname,
                )
                return False

            except httpx.HTTPStatusError as e:
                logger.error(
                    "更新 DNS 记录失败（HTTP {}）：{}",
                    e.response.status_code,
                    e.response.text,
                )
                return False
            except httpx.HTTPError as e:
                if attempt < 2:
                    logger.warning(
                        "更新 DNS 记录网络异常，1 秒后重试 ({}/3)：{!r}",
                        attempt + 1,
                        e,
                    )
                    await asyncio.sleep(1)
                else:
                    logger.error("更新 DNS 记录网络异常（最终失败）：{!r}", e)
                    return False
        return False


def get_cloudflare_client(settings: Settings, client: httpx.AsyncClient) -> CloudflareClient:
    """工厂函数，根据配置创建 CloudflareClient 实例。

    Args:
        settings: 应用配置实例
        client: 外部注入的 httpx 异步客户端

    Returns:
        配置好的 CloudflareClient 实例
    """
    return CloudflareClient(settings.cf_api_token, settings.cf_zone_id, client)
