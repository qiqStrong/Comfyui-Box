"""CUDA 版本检测测试

背景：旧实现调系统 ``nvcc --version`` 取 CUDA 版本，但整合包通常不带
nvcc，返回空值会让 UI 误显示"无 CUDA"；且 nvcc 版本 ≠ torch 编译版本。
修复后直接从已解析的 torch 版本串（pip list）读 ``+cuNNN`` 构建后缀。
"""

import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[4]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend.src.core.env.dependency_detector import DependencyDetector  # noqa: E402


def test_cuda_from_torch_build_tag():
    detector = DependencyDetector()
    deps = {"torch": "2.12.0+cu130"}
    assert detector._detect_cuda_version("", deps) == "13.0"


def test_cuda_from_cu121():
    detector = DependencyDetector()
    deps = {"torch": "2.5.1+cu121"}
    assert detector._detect_cuda_version("", deps) == "12.1"


def test_no_cuda_tag_returns_empty():
    detector = DependencyDetector()
    assert detector._detect_cuda_version("", {"torch": "2.5.1+cpu"}) == ""
    assert detector._detect_cuda_version("", {}) == ""
