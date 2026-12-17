"""PyPI 镜像源解析测试

2026-12-17：设置页关闭「PyPI 镜像加速」后，依赖管理页默认镜像源是 auto，
旧逻辑 auto 在未启用时仍回退到 tuna，导致设置页开关形同虚设。
修复后：未启用镜像时 auto 必须解析到官方源；显式指定源不受开关影响。
"""

import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend.src.bridge.controllers import dependency_controller as dc  # noqa: E402
from backend.src.utils import pypi_mirror as pm  # noqa: E402

_OFFICIAL = "https://pypi.org/simple"


class _FakeMirror:
    def __init__(self, enabled: bool, source_name: str = "tuna"):
        self._enabled = enabled
        self._source_name = source_name

    def is_enabled(self) -> bool:
        return self._enabled

    def get_current_source_name(self) -> str:
        return self._source_name if self._enabled else ""

    def get_current_source(self):
        if not self._enabled:
            return None
        return pm.PYPI_MIRROR_SOURCES[self._source_name]

    def get_pip_index_url(self) -> str:
        source = self.get_current_source()
        if source:
            return source["pip_index"]
        return _OFFICIAL


def test_auto_falls_back_to_official_when_mirror_disabled(monkeypatch):
    monkeypatch.setattr(pm, "pypi_mirror_manager", _FakeMirror(enabled=False))

    assert dc._get_pypi_mirror_config("auto")["pip_index"] == _OFFICIAL


def test_auto_uses_current_mirror_when_enabled(monkeypatch):
    monkeypatch.setattr(pm, "pypi_mirror_manager", _FakeMirror(enabled=True, source_name="aliyun"))

    cfg = dc._get_pypi_mirror_config("auto")
    assert cfg["pip_index"] == "https://mirrors.aliyun.com/pypi/simple"


def test_explicit_official_ignores_mirror_toggle(monkeypatch):
    monkeypatch.setattr(pm, "pypi_mirror_manager", _FakeMirror(enabled=True, source_name="tuna"))

    assert dc._get_pypi_mirror_config("official")["pip_index"] == _OFFICIAL


def test_pytorch_auto_resolves_to_official_when_disabled(monkeypatch):
    monkeypatch.setattr(pm, "pypi_mirror_manager", _FakeMirror(enabled=False))

    assert dc._resolve_pytorch_mirror_source("auto") == "official"


def test_pytorch_auto_resolves_to_mirror_when_enabled(monkeypatch):
    monkeypatch.setattr(pm, "pypi_mirror_manager", _FakeMirror(enabled=True, source_name="tuna"))

    assert dc._resolve_pytorch_mirror_source("auto") == "tuna"
