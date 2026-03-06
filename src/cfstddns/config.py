"""
Pydantic-Settings 配置管理，从环境变量和 .env 文件读取配置参数。

@description Pydantic-Settings 配置管理模块
@responsibility 管理应用所有配置参数（Cloudflare API、运行参数、CloudflareST 参数）
"""

from pathlib import Path
from typing import Any, Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """应用全局配置类，继承自 pydantic-settings 的 BaseSettings。"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ==================== Cloudflare 必填配置 ====================
    cf_api_token: str
    """Bearer Token（非 Global API Key）"""

    cf_zone_id: str
    """域名区域 ID"""

    cf_hostnames: str | list[str]
    """需要更新的主机名列表（支持逗号分隔字符串或列表）"""

    # ==================== 运行配置 ====================
    ip_version: Literal["ipv4", "ipv6"] = "ipv4"
    """IP 版本（默认 IPv4）"""

    cron_schedule: str = "0 3 * * *"
    """cron 表达式（默认每天 3 点执行一次）"""

    run_on_startup: bool = True
    """启动时立即运行一次"""

    data_dir: Path = Path("./data")
    """数据目录（存放 CloudflareST 结果）"""

    # ==================== CloudflareST 参数（以 CFST_ 为前缀）====================
    cfst_url: str | None = None
    """自定义测速地址（可选）"""

    cfst_port: int = 443
    """测速端口"""

    cfst_download_timeout: int = 10
    """下载超时（秒）"""

    cfst_threads: int = 200
    """测速线程数"""

    cfst_test_count: int = 4
    """延迟测试次数"""

    cfst_download_count: int = 10
    """下载测试次数"""

    cfst_max_latency: int = 9999
    """最大延迟过滤（ms）"""

    cfst_min_latency: int = 0
    """最小延迟过滤（ms）"""

    cfst_max_packet_loss: float = 1.00
    """最大丢包率（0-1）"""

    cfst_min_download_speed: float = 0.00
    """最小下载速度（MB/s）"""

    cfst_version: str | None = None
    """指定 CloudflareST 版本（可选）"""

    cfst_colo: str | None = None
    """指定 Cloudflare 数据中心机场代码（仅 HTTPing 模式有效），如 IAD（阿什本）、LAX（洛杉矶）"""

    cfst_disable_download: bool = False
    """是否禁用下载测速（仅测延迟），对应 CloudflareSpeedTest 的 -dd 参数"""

    cfst_ip_ranges: list[str] | None = None
    """自定义 IP 段或 IP 列表，对应 -ip 参数，多个用逗号分隔（如 ["1.0.0.0/24", "1.1.1.0/24"]），为 None 时使用 -f ip.txt 文件"""

    @field_validator("cf_hostnames", mode="before")
    @classmethod
    def parse_hostnames(cls, value: Any) -> list[str]:
        """处理 cf_hostnames：支持逗号分隔字符串和列表两种输入格式。"""
        if isinstance(value, str):
            # 逗号分隔字符串 → 列表
            return [host.strip() for host in value.split(",") if host.strip()]
        elif isinstance(value, list):
            # 列表直接返回
            return value
        else:
            raise ValueError("cf_hostnames 必须是字符串或列表")

    @field_validator("data_dir", mode="before")
    @classmethod
    def ensure_data_dir_exists(cls, value: Any) -> Path:
        """确保数据目录存在。"""
        if isinstance(value, str):
            value = Path(value)
        if isinstance(value, Path):
            value.mkdir(parents=True, exist_ok=True)
            return value
        raise ValueError("data_dir 必须是字符串或 Path 对象")

    @property
    def record_type(self) -> str:
        """根据 IP 版本返回 DNS 记录类型：IPv6 → AAAA，IPv4 → A。"""
        return "AAAA" if self.ip_version == "ipv6" else "A"

    @property
    def ip_file_name(self) -> str:
        """根据 IP 版本返回 IP 地址文件名：IPv6 → ipv6.txt，IPv4 → ip.txt。"""
        return "ipv6.txt" if self.ip_version == "ipv6" else "ip.txt"


# 模块级单例：全局配置实例
settings = Settings()
