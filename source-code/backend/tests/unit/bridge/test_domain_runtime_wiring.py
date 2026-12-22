"""领域层运行时接线回归测试。

桥接层拆分到 bridge/domains 后，相对导入层级与依赖注入曾出现回归：
- `from ..core.xxx` 解析成不存在的 `backend.src.bridge.core`，导致 start_comfyui 返回
  "No module named 'backend.src.bridge.core'"；
- SystemDomain 引用了未注入的 controller 属性，运行时抛 AttributeError。
本文件锁定这两类问题。
"""

import ast
import inspect
from pathlib import Path

from backend.src.bridge.domains.environment_domain import EnvironmentDomain
from backend.src.bridge.domains.system_domain import SystemDomain

BRIDGE_DIR = Path(__file__).resolve().parents[3] / "src" / "bridge"
DOMAINS_DIR = BRIDGE_DIR / "domains"
API_PATH = BRIDGE_DIR / "api.py"


def test_domains_do_not_use_relative_imports():
    """domains 是 bridge 的子包，相对导入 `..core` 会解析到 bridge.core"""
    offenders = []
    for path in sorted(DOMAINS_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level > 0:
                offenders.append(f"{path.name}:{node.lineno} -> {node.module}")
    assert offenders == []


def test_environment_domain_build_launch_args_works():
    """start_comfyui 会调用该方法，必须能真正导入 LaunchArgsBuilder"""
    args = EnvironmentDomain._build_launch_args(object(), {})
    assert args[args.index("--max-upload-size") + 1] == "102400"


def test_system_domain_controllers_are_injected_by_api():
    params = inspect.signature(SystemDomain.__init__).parameters
    for name in (
        "environment_controller",
        "gallery_controller",
        "prompt_library_controller",
        "workflow_controller",
    ):
        assert name in params, f"SystemDomain.__init__ 缺少参数 {name}"

    tree = ast.parse(API_PATH.read_text(encoding="utf-8"))
    call = None
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "SystemDomain"
        ):
            call = node
            break
    assert call is not None, "api.py 中未找到 SystemDomain(...) 构造"
    kwargs = {kw.arg for kw in call.keywords}
    for name in (
        "environment_controller",
        "gallery_controller",
        "prompt_library_controller",
        "workflow_controller",
    ):
        assert name in kwargs, f"Api 构造 SystemDomain 时未传入 {name}"
