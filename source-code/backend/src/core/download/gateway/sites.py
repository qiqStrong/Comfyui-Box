"""模型站点适配：把「仓库 + 文件路径」翻译成各站点可下载的 URL。

    一句话    把「仓库 + 文件路径」翻译成 HF / ModelScope 的可下载 URL
    改这里    新增站点、调整 URL 模板或官方域白名单
    别在这    发起请求、决定用哪个源 —— 那是 selector 的事
    依赖      entity.source

为什么单独一层：站点差异是**数据**（base URL、URL 模板、凭据主机），
不是行为。放进下载领域后，业务只要说「我要 owner/repo 里的 xxx.gguf」，
候选源、凭据边界、代理都由这里生成 —— 引擎一行都不用改。

三家的 URL 形态完全不同（照 llama-manager `Cand::file_url` 的实战形态）：

| 站点 | 下载 URL |
| --- | --- |
| HuggingFace / hf-mirror | ``{base}/{repo}/resolve/{revision}/{path}`` |
| ModelScope | ``{base}/api/v1/models/{repo}/repo?Revision={rev}&FilePath={path}`` |

安全约束（不可放宽）：
- **Token 只发官方域**。镜像站、代理站都不该拿到用户 token ——
  与 `CredentialScope` 是同一条底线，这里只是把「哪些是官方域」固化下来。
- **路径必须百分号编码**，且 ``/`` 在 HF 侧要保留（它是仓库内分隔符），
  在 ModelScope 侧要编码（它是查询参数值）。
- **禁止路径穿越**：``..`` 段直接拒绝，不靠调用方自觉。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence
from urllib.parse import quote

from ..entity.source import Source

# 站点标识
SITE_HF_MIRROR = "hf-mirror"
SITE_HUGGINGFACE = "huggingface"
SITE_MODELSCOPE = "modelscope"

# 平台（决定 URL 模板与凭据归属）
PLATFORM_HF = "hf"
PLATFORM_MS = "ms"

DEFAULT_REVISION = "main"


@dataclass(frozen=True)
class SiteSpec:
    """一个模型站点的静态描述。

    Attributes:
        key: 站点标识（配置里存的就是它）。
        label: 给用户看的名字。
        platform: 平台类型，决定 URL 模板。
        base: 站点根地址。
        official: 是否官方域。只有官方域才允许携带 token。
    """

    key: str
    label: str
    platform: str
    base: str
    official: bool = False

    @property
    def host(self) -> str:
        """站点主机名，供 `CredentialScope` 白名单使用。"""
        return self.base.split("://", 1)[-1].split("/", 1)[0].lower()


# 与 llama-manager 的 SOURCES 保持一致：顺序即默认优先级
SITES: Dict[str, SiteSpec] = {
    SITE_HF_MIRROR: SiteSpec(SITE_HF_MIRROR, "HF 镜像", PLATFORM_HF, "https://hf-mirror.com"),
    SITE_HUGGINGFACE: SiteSpec(
        SITE_HUGGINGFACE, "HuggingFace 官方", PLATFORM_HF, "https://huggingface.co", official=True
    ),
    SITE_MODELSCOPE: SiteSpec(
        SITE_MODELSCOPE, "ModelScope", PLATFORM_MS, "https://modelscope.cn", official=True
    ),
}

# 各平台默认候选顺序：国内直连优先，官方兜底
DEFAULT_SITE_ORDER: Dict[str, Sequence[str]] = {
    PLATFORM_HF: (SITE_HF_MIRROR, SITE_HUGGINGFACE, SITE_MODELSCOPE),
    PLATFORM_MS: (SITE_MODELSCOPE, SITE_HF_MIRROR, SITE_HUGGINGFACE),
}


def official_hosts() -> List[str]:
    """所有允许携带 token 的官方主机名。"""
    return [spec.host for spec in SITES.values() if spec.official]


def build_url(site_key: str, repo: str, path: str, revision: str = DEFAULT_REVISION) -> str:
    """按站点把「仓库 + 文件路径」拼成下载 URL。

    Raises:
        ValueError: 站点未知，或仓库/路径含 ``..`` 段（路径穿越）。
    """
    spec = SITES.get(site_key)
    if spec is None:
        raise ValueError(f"未知站点：{site_key}")
    _reject_traversal(repo, "仓库")
    _reject_traversal(path, "文件路径")

    if spec.platform == PLATFORM_MS:
        return (
            f"{spec.base}/api/v1/models/{quote(repo, safe='/')}/repo"
            f"?Revision={quote(revision, safe='')}&FilePath={quote(path, safe='')}"
        )
    return f"{spec.base}/{quote(repo, safe='/')}/resolve/{quote(revision, safe='')}/{quote(path, safe='/')}"


def build_sources(
    repo: str,
    path: str,
    *,
    site_keys: Optional[Sequence[str]] = None,
    revision: str = DEFAULT_REVISION,
    tokens: Optional[Dict[str, str]] = None,
) -> List[Source]:
    """为一个模型文件生成候选源列表。

    Args:
        site_keys: 指定候选站点；留空则按仓库所属平台取默认顺序。
        tokens: ``{平台: token}``。**只会发给官方域**，镜像站拿不到。

    Returns:
        候选源列表，可直接喂给 `DownloadRequest.sources`。
    """
    keys = list(site_keys) if site_keys else list(_default_keys(repo))
    tokens = tokens or {}
    sources: List[Source] = []

    for key in keys:
        spec = SITES.get(key)
        if spec is None:
            continue
        headers: Dict[str, str] = {}
        token = tokens.get(spec.platform, "").strip()
        if token and spec.official:
            headers["Authorization"] = f"Bearer {token}"
        sources.append(Source(
            url=build_url(key, repo, path, revision),
            headers=headers,
            label=spec.label,
        ))

    if not sources:
        raise ValueError(f"没有可用站点：{site_keys}")
    return sources


def _default_keys(repo: str) -> Sequence[str]:
    """按仓库形态猜平台，给出默认候选顺序。

    ModelScope 仓库常带 ``org/name`` 且名字含中文或 ``modelscope`` 特征，
    但这不可靠 —— 所以调用方明确知道平台时应当显式传 ``site_keys``。
    """
    lowered = repo.lower()
    if lowered.startswith("modelscope/") or "modelscope" in lowered:
        return DEFAULT_SITE_ORDER[PLATFORM_MS]
    return DEFAULT_SITE_ORDER[PLATFORM_HF]


def _reject_traversal(value: str, label: str) -> None:
    """拒绝任何含 ``..`` 段的输入。

    不做「清理后放行」：路径穿越只能拒绝，不能试图修正 ——
    修正规则一旦有疏漏就是任意文件写入。
    """
    if not value or not value.strip():
        raise ValueError(f"{label}不能为空")
    segments = value.replace("\\", "/").split("/")
    if any(segment.strip() == ".." for segment in segments):
        raise ValueError(f"{label}包含非法路径段：{value}")


__all__ = [
    "SiteSpec",
    "SITES",
    "SITE_HF_MIRROR",
    "SITE_HUGGINGFACE",
    "SITE_MODELSCOPE",
    "PLATFORM_HF",
    "PLATFORM_MS",
    "DEFAULT_REVISION",
    "DEFAULT_SITE_ORDER",
    "build_url",
    "build_sources",
    "official_hosts",
]
