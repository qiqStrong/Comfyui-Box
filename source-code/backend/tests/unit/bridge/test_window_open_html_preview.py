"""window_domain.open_html_preview 单元测试。

工作台跨源 iframe 里 window.open() 无参无法真的开新窗口；Bridge 插件把
document.write 写入的 HTML 转交主窗口，由 open_html_preview 写临时文件并用
系统浏览器打开。这里验证落盘内容、返回值与边界处理。
"""

import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pytest

from backend.src.bridge.domains.window_domain import WindowDomain


@pytest.fixture
def domain(tmp_path, monkeypatch):
    import backend.src.utils.paths as paths_module

    monkeypatch.setattr(
        paths_module,
        "get_data_dir",
        lambda subdir=None: (tmp_path / subdir) if subdir else tmp_path,
    )
    instance = WindowDomain.__new__(WindowDomain)
    opened_urls = []
    instance.open_url = lambda url: (opened_urls.append(url) or {"success": True, "message": url})
    instance.opened_urls = opened_urls
    return instance


def test_writes_temp_html_and_opens_browser(domain, tmp_path):
    html = "<html><body><img src='data:image/png;base64,AAAA'></body></html>"
    result = domain.open_html_preview(html)

    assert result["success"] is True
    assert len(domain.opened_urls) == 1
    uri = domain.opened_urls[0]
    assert uri.startswith("file:///")
    assert uri.endswith(".html")

    written = list((tmp_path / "temp" / "html_preview").glob("preview_*.html"))
    assert len(written) == 1
    assert written[0].read_text(encoding="utf-8") == html


def test_empty_html_rejected(domain):
    result = domain.open_html_preview("   ")
    assert result["success"] is False
    assert domain.opened_urls == []


def test_oversized_html_rejected(domain, monkeypatch):
    monkeypatch.setattr(WindowDomain, "MAX_HTML_PREVIEW_BYTES", 8)
    result = domain.open_html_preview("<p>0123456789</p>")
    assert result["success"] is False
    assert "过大" in result["error"]
    assert domain.opened_urls == []


def test_open_failure_returns_error(domain):
    def boom(_url):
        raise RuntimeError("browser failed")

    domain.open_url = boom
    result = domain.open_html_preview("<p>ok</p>")
    assert result["success"] is False
    assert "browser failed" in result["error"]
