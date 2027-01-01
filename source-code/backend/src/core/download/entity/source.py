"""下载源策略：候选源列表与凭据边界。

    一句话    定义「源」的数据结构，并管住凭据只能发给白名单主机
    改这里    源的排序 / 去重规则、凭据主机白名单机制
    别在这    硬编码任何具体站点的镜像地址 —— 那是业务或 sites 的事
    依赖      无（零依赖，最内层）

「从哪下」是业务差异（更新包走 GitHub 镜像、tela 走白名单、模型走 HF），
但「怎么对待多个候选源」「凭据能发给谁」是技术问题，只该有一份实现。

所以这里只提供**机制**：候选源数据结构、凭据主机白名单、按序尝试。
具体候选由各业务构造后传进来 —— 领域层不关心你的镜像叫什麼。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Sequence
from urllib.parse import urlparse


@dataclass(frozen=True)
class Source:
    """一个候选下载源。

    Attributes:
        url: 下载地址。
        headers: 该源专用的请求头（不含凭据，凭据由 `with_credentials` 注入）。
        label: 给用户看的名字，日志与错误信息里用。
        requires_auth: 该源是否需要凭据。为 True 时才会注入凭据。
    """

    url: str
    headers: Dict[str, str] = field(default_factory=dict)
    label: str = ""
    requires_auth: bool = False

    def with_credentials(self, credentials: Optional[Dict[str, str]]) -> Dict[str, str]:
        """返回该源最终使用的请求头，凭据只在需要时注入。"""
        merged = dict(self.headers)
        if self.requires_auth and credentials:
            merged.update(credentials)
        return merged


class CredentialScope:
    """凭据发送范围：只发给明确列出的官方主机。

    为什么需要它：镜像站、代理站都不该拿到用户的 token。
    分页跳转、镜像改写都可能把请求带到别的主机，所以每次请求都要重新判断，
    不能只在第一次检查。
    """

    def __init__(self, allowed_hosts: Iterable[str]):
        self._allowed = {host.strip().lower() for host in allowed_hosts if host}

    def is_allowed(self, url: str) -> bool:
        """URL 是否允许携带凭据：必须 https 且主机精确匹配。"""
        try:
            parsed = urlparse(url)
        except ValueError:
            return False
        if parsed.scheme != "https":
            return False
        return (parsed.hostname or "").lower() in self._allowed

    def filter_for(self, url: str, credentials: Optional[Dict[str, str]]) -> Optional[Dict[str, str]]:
        """按 URL 判断该不该带凭据，返回应注入的头（不带则返回 None）。"""
        if not credentials or not self.is_allowed(url):
            return None
        return dict(credentials)


def order_sources(sources: Sequence[Source], prefer: Optional[Callable[[Source], bool]] = None) -> List[Source]:
    """返回去重后的候选源顺序，可选把「优先」的排前面。

    保持稳定顺序：同一批源多次调用得到同样的尝试顺序，
    否则日志里的「换了哪个源」会变得不可复现。
    """
    seen: set = set()
    ordered: List[Source] = []
    for source in sources:
        if not source.url or source.url in seen:
            continue
        seen.add(source.url)
        ordered.append(source)

    if prefer is None:
        return ordered
    return [item for item in ordered if prefer(item)] + [item for item in ordered if not prefer(item)]


def dedupe_sources(sources: Sequence[Source]) -> List[Source]:
    """按 URL 去重，保持原顺序。"""
    return order_sources(sources)
