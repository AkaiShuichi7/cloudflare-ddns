# =============================================================================
# @description Cloudflare DDNS 自动更新工具 Docker 镜像
# @responsibility 多阶段构建，生成精简的生产运行镜像
# =============================================================================

# ---- 构建阶段：安装 uv 并解析 Python 依赖 ----
FROM python:3.12-slim AS builder

# 从官方镜像复制 uv 二进制文件
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# 复制依赖定义文件与源代码，充分利用 Docker 缓存层
COPY pyproject.toml uv.lock ./

# 复制源代码（uv sync 需要源代码才能安装当前项目）
COPY src/ ./src/

# 创建虚拟环境并安装生产依赖（排除开发依赖）
RUN uv sync --frozen --no-dev

# ---- 运行阶段：精简镜像，仅包含运行时必需文件 ----
FROM python:3.12-slim AS runtime

WORKDIR /app

# 从构建阶段复制已安装好的虚拟环境
COPY --from=builder /app/.venv /app/.venv

# 复制源代码
COPY src/ ./src/

# 数据持久化目录（存储 IP 缓存等运行数据）
VOLUME /app/data

# 将虚拟环境加入 PATH，确保使用正确的 Python 解释器
ENV PATH="/app/.venv/bin:$PATH"

# 默认数据目录环境变量，与 volume 挂载路径一致
ENV DATA_DIR="/app/data"

# 启动 DDNS 定时更新服务
CMD ["python", "-m", "cfstddns"]
