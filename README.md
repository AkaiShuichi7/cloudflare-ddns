# cfstddns — 基于 CloudflareST 测速的动态 DNS 更新工具

`cfstddns` 是一个集成了 [CloudflareST](https://github.com/XIU2/CloudflareSpeedTest) 测速功能的 Cloudflare DDNS 自动更新工具。它能够自动测试 Cloudflare 的 IP 延迟和速度，并将最优的 IP 地址更新到您的 Cloudflare DNS 记录中。

## 功能特性

- **自动测速**：集成 CloudflareST，自动选取延迟最低、速度最快的 IP。
- **DNS 更新**：自动将测速结果更新至 Cloudflare DNS 记录。
- **多协议支持**：支持 IPv4 和 IPv6（需环境支持）。
- **定时任务**：内置 APScheduler，支持使用 Cron 表达式配置定时执行。
- **即时运行**：支持启动时立即执行一次测速和更新。
- **异步高效**：基于 `httpx` 实现异步 HTTP 请求。
- **容器化部署**：提供 Docker 多架构支持（amd64, arm64）。

## 快速开始

### 1. 克隆仓库
```bash
git clone https://github.com/AkaiShuichi7/cloudflare-ddns.git
cd cloudflare-ddns
```

### 2. 配置环境变量
复制 `.env.example` 为 `.env` 并填写您的配置信息：
```bash
cp .env.example .env
```
编辑 `.env` 文件，确保填写了 `CF_API_TOKEN`、`CF_ZONE_ID` 和 `CF_HOSTNAMES`。

### 3. 使用 Docker Compose 启动
```yaml
# docker-compose.yml
services:
  cfstddns:
    image: akaishuichiw/cloudflare-ddns:latest
    container_name: cloudflare-ddns
    restart: always
    env_file: .env
    volumes:
      - ./data:/app/data
```
启动容器：
```bash
docker compose up -d
```

## 配置参考

| 变量名 | 必填 | 默认值 | 说明 |
| :--- | :--- | :--- | :--- |
| `CF_API_TOKEN` | 是 | - | Cloudflare API 令牌（需 DNS:编辑权限） |
| `CF_ZONE_ID` | 是 | - | Cloudflare 区域 ID |
| `CF_HOSTNAMES` | 是 | - | 需要更新的主机名，多个用逗号分隔 |
| `IP_VERSION` | 否 | `ipv4` | IP 版本，可选 `ipv4` 或 `ipv6` |
| `CRON_SCHEDULE` | 否 | `0 3 * * *` | Cron 定时表达式，默认每天凌晨 3 点执行 |
| `RUN_ON_STARTUP` | 否 | `true` | 容器启动时是否立即运行一次 |
| `DATA_DIR` | 否 | `./data` | 数据存储目录，用于存放测速工具和结果 |
| `CFST_VERSION` | 否 | (最新) | 指定 CloudflareST 版本，留空则自动下载最新版 |
| `CFST_URL` | 否 | - | 自定义测速地址 |
| `CFST_PORT` | 否 | `443` | 测速端口 |
| `CFST_THREADS` | 否 | `200` | 测速线程数 |
| `CFST_MAX_LATENCY` | 否 | `9999` | 最大延迟过滤（毫秒） |
| `CFST_MIN_DOWNLOAD_SPEED` | 否 | `0.00` | 最小下载速度过滤（MB/s） |

> 更多 CloudflareST 相关参数（如 `CFST_DOWNLOAD_TIMEOUT`, `CFST_TEST_COUNT` 等）请参考 `.env.example`。

## 本地开发

本项目使用 `uv` 进行依赖管理。

1. 安装 `uv`（如果尚未安装）。
2. 安装依赖：
   ```bash
   uv sync
   ```
3. 运行程序：
   ```bash
   uv run cfstddns
   ```

## 许可证

本项目采用 [MIT](LICENSE) 许可证。
