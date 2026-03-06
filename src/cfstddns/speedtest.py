"""
@description 异步 CloudflareST 工具管理模块
@responsibility 检测架构、下载/解压测速工具、执行速度测试、解析结果
"""

from __future__ import annotations

import asyncio
import csv
import platform
import subprocess
import tarfile
from pathlib import Path
from typing import TYPE_CHECKING

import httpx
from loguru import logger

if TYPE_CHECKING:
    from cfstddns.config import Settings

# CloudflareST GitHub 仓库信息
CFST_REPO = "XIU2/CloudflareSpeedTest"
GITHUB_API_BASE = f"https://api.github.com/repos/{CFST_REPO}/releases"


def get_arch() -> str:
    """检测当前系统架构，返回 CloudflareST 对应的架构标识符。"""
    arch = platform.machine().lower()
    if "aarch64" in arch or "arm64" in arch:
        return "arm64"
    elif "x86_64" in arch or "amd64" in arch:
        return "amd64"
    else:
        return arch


async def get_download_url(client: httpx.AsyncClient, version: str | None = None) -> str:
    """从 GitHub API 获取 CloudflareST 最新版下载链接。

    version=None 时获取最新 release，否则用指定版本。

    Raises:
        FileNotFoundError: 未找到适配当前架构的下载文件。
        httpx.HTTPStatusError: GitHub API 请求失败。
    """
    api_url = f"{GITHUB_API_BASE}/tags/{version}" if version else f"{GITHUB_API_BASE}/latest"

    arch = get_arch()
    keyword = f"linux_{arch}"

    logger.info("正在从 GitHub API 获取 CloudflareST 版本信息: {}", api_url)
    response = await client.get(api_url, follow_redirects=True)
    response.raise_for_status()

    assets = response.json().get("assets", [])
    for asset in assets:
        asset_name = asset.get("name", "").lower()
        if keyword in asset_name and asset_name.endswith(".tar.gz"):
            download_url = asset.get("browser_download_url", "")
            logger.info("找到下载链接: {}", download_url)
            return download_url

    raise FileNotFoundError(f"未能在发布版本中找到适用于 {keyword} 的 .tar.gz 文件")


async def setup_speedtest_tool(client: httpx.AsyncClient, settings: Settings) -> Path:
    """检查 CloudflareST 工具是否存在，否则下载并解压。

    返回可执行文件路径。

    Raises:
        FileNotFoundError: 下载链接未找到。
        httpx.HTTPStatusError: 下载请求失败。
        tarfile.TarError: 解压失败。
    """
    tool_path = settings.data_dir / "cfst"

    # 若已存在且可执行 → 直接返回
    if tool_path.exists() and tool_path.is_file():
        logger.info("测速工具已存在: {}", tool_path)
        return tool_path

    # 确保数据目录存在
    settings.data_dir.mkdir(parents=True, exist_ok=True)

    # 获取下载链接
    download_url = await get_download_url(client, version=settings.cfst_version)
    archive_path = settings.data_dir / "cfst.tar.gz"

    # 下载压缩包
    logger.info("正在从 {} 下载测速工具...", download_url)
    response = await client.get(download_url, follow_redirects=True)
    response.raise_for_status()
    archive_path.write_bytes(response.content)

    # 解压文件：逐个提取，手动写入，避免 filter 路径处理差异
    logger.info("下载完成，正在解压到 {} ...", settings.data_dir)
    extracted = False
    with tarfile.open(archive_path, "r:gz") as tar_ref:
        for member in tar_ref.getmembers():
            if not member.isfile():
                continue
            filename = Path(member.name).name
            dest = settings.data_dir / filename
            file_obj = tar_ref.extractfile(member)
            if file_obj is None:
                continue
            dest.write_bytes(file_obj.read())
            extracted = True
            logger.debug("已解压: {}", dest)

    if not extracted:
        raise tarfile.TarError(f"压缩包内未找到任何文件: {archive_path}")

    # 添加可执行权限
    tool_path.chmod(0o755)

    # 清理压缩文件
    archive_path.unlink(missing_ok=True)

    logger.info("测速工具已成功解压到 {}", settings.data_dir)
    return tool_path


async def run_speedtest(client: httpx.AsyncClient, settings: Settings) -> str | None:
    """执行 CloudflareST 速度测试，返回结果文件路径或 None（失败时）。"""
    try:
        tool_path = await setup_speedtest_tool(client, settings)
    except (FileNotFoundError, httpx.HTTPStatusError, tarfile.TarError, OSError) as e:
        logger.error("准备测速工具失败: {}", e)
        return None

    result_file = settings.data_dir / "result.csv"

    # 清理旧的结果文件
    if result_file.exists():
        result_file.unlink()

    # 构建命令行参数
    args = [str(tool_path)]
    # 若指定了自定义 IP 段，则使用 -ip；否则保持 -f 文件输入逻辑
    if settings.cfst_ip_ranges:
        args.extend(["-ip", ",".join(settings.cfst_ip_ranges)])
    else:
        args.extend(["-f", str(settings.data_dir / settings.ip_file_name)])

    args.extend(
        [
            "-o",
            str(result_file),
            "-dn",
            str(settings.cfst_download_count),
            "-n",
            str(settings.cfst_threads),
            "-t",
            str(settings.cfst_test_count),
            "-sl",
            str(settings.cfst_min_download_speed),
            "-tl",
            str(settings.cfst_max_latency),
            "-tll",
            str(settings.cfst_min_latency),
            "-tlr",
            str(settings.cfst_max_packet_loss),
            "-dt",
            str(settings.cfst_download_timeout),
            "-tp",
            str(settings.cfst_port),
        ]
    )
    # 如果 cfst_url 不为空，添加 -url 参数
    if settings.cfst_url:
        args += ["-url", settings.cfst_url]
    # 设置了地区匹配则自动启用 HTTPing 模式
    if settings.cfst_colo:
        args += ["-httping", "-cfcolo", settings.cfst_colo]
    # 禁用下载测速（仅测延迟）
    if settings.cfst_disable_download:
        args.append("-dd")

    logger.info("正在执行测速命令: {}", " ".join(args))

    try:
        process = await asyncio.create_subprocess_exec(
            *args,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        await process.wait()

        if process.returncode != 0:
            logger.warning("测速工具以非零退出码 {} 退出，跳过本次 DNS 更新", process.returncode)
            return None

        if not result_file.exists():
            logger.warning("result.csv 不存在，测速可能未产生结果，跳过本次 DNS 更新")
            return None

        with result_file.open("r", encoding="utf-8") as f:
            reader = csv.reader(f)
            # 跳过表头并尝试读取第一行有效数据
            next(reader, None)
            first_row = next(reader, None)
            if first_row is None:
                logger.warning(
                    "result.csv 无有效数据（可能没有 IP 满足测速条件），跳过本次 DNS 更新"
                )
                return None

        logger.info("测速完成")
        return str(result_file)
    except OSError as e:
        logger.error("执行测速工具时发生系统错误: {}", e)
        return None


def get_top_ips(data_dir: Path, count: int = 1) -> list[str]:
    """从 result.csv 读取排名最高的 IP 列表。

    Args:
        data_dir: 数据目录路径（包含 result.csv）。
        count: 需要返回的 IP 数量。

    Returns:
        IP 地址字符串列表，按速度排名从高到低。
    """
    result_file = data_dir / "result.csv"
    ips: list[str] = []

    try:
        with result_file.open("r", encoding="utf-8") as f:
            reader = csv.reader(f)
            # 跳过表头
            next(reader, None)
            for i, row in enumerate(reader):
                if i >= count:
                    break
                # IP 地址是第一列
                if row and len(row) > 0:
                    ips.append(row[0])
    except FileNotFoundError:
        logger.warning("测速结果文件 {} 未找到", result_file)
    except StopIteration:
        logger.warning("测速结果文件 {} 为空", result_file)

    if not ips:
        logger.warning("result.csv 中未找到任何有效的 IP 地址")

    return ips


def get_best_ip(data_dir: Path) -> str | None:
    """获取速度最快的 IP（get_top_ips 的便捷包装）。

    Args:
        data_dir: 数据目录路径（包含 result.csv）。

    Returns:
        最优 IP 地址字符串，或 None（无结果时）。
    """
    ips = get_top_ips(data_dir, 1)
    return ips[0] if ips else None
