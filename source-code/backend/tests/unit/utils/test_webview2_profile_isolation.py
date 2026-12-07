"""
WebView2 profile 的实例隔离测试

背景：CoreWebView2 允许多个进程指向同一个 UserDataFolder，但只有先到者能完成初始化，
后起者会静默失败——窗口只剩背景色，前端拿不到 pywebview 注入，健康检查永远等不到心跳，
14 秒后应用自行关闭。

带 ``--instance-name`` 启动的实例必须用独立 profile，否则同一 env 下的
dev / verify / test-mode 实例会互相踩踏。注意 ``--user-data-dir`` 只管用户数据根，
管不到 WebView2 profile，所以隔离只能靠实例名。
"""

import shutil
import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pytest  # noqa: E402

from backend.src.utils import paths  # noqa: E402


def _clear_overrides() -> None:
    """清掉命令行覆盖。

    ``configure_runtime_overrides`` 的 None 是「不覆盖」而非「清空」——生产上每进程只调一次，
    无需重置，所以这里直接改模块级全局来保证用例之间真正隔离。
    """
    paths._runtime_instance_name = None
    paths._runtime_user_root = None
    paths._runtime_test_mode = False
    paths.reset_user_data_root_cache()
    paths.reset_runtime_dir_cache()


@pytest.fixture(autouse=True)
def _isolate(tmp_path, monkeypatch):
    """临时项目根 + dev 环境 + 每次用例后清掉命令行覆盖。"""
    from backend.src.core import deploy_env

    local = tmp_path / "localappdata"
    local.mkdir(parents=True, exist_ok=True)
    install = tmp_path / "install"
    install.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.setattr(paths, "get_project_root", lambda: install)

    config_dir = _SOURCE_ROOT / "resource" / "config"
    target_config_dir = install / "resource" / "config"
    target_config_dir.mkdir(parents=True, exist_ok=True)
    for name in ("deploy.json", "deploy-dev.json", "deploy-test.json", "deploy-prod.json"):
        shutil.copy2(config_dir / name, target_config_dir / name)

    deploy_env.set_env_override("dev")
    paths.reset_user_data_root_cache()
    paths.reset_runtime_dir_cache()
    _clear_overrides()

    yield install

    _clear_overrides()
    deploy_env.set_env_override(None)
    paths.reset_user_data_root_cache()
    paths.reset_runtime_dir_cache()


class TestWebview2ProfileIsolation:
    """带 --instance-name 的实例必须拿到独立 profile。"""

    def test_default_instance_keeps_legacy_path(self, _isolate):
        """不带实例名时路径必须一字不改，否则发布版升级后 profile 会"消失"。"""
        assert paths.get_webview2_dir() == (_isolate / "run" / "dev" / "webview2").resolve()

    def test_instance_name_gets_suffixed_profile(self, _isolate):
        paths.configure_runtime_overrides(instance_name="Comfyui-Box-verify")

        result = paths.get_webview2_dir()

        assert result == (_isolate / "run" / "dev" / "webview2-Comfyui-Box-verify").resolve()
        assert result.is_dir(), "独立 profile 目录必须被创建"

    def test_two_instances_do_not_collide(self, _isolate):
        """核心回归：两个不同实例名的 profile 必须互不相同。"""
        paths.configure_runtime_overrides(instance_name="inst-a")
        first = paths.get_webview2_dir()

        paths.configure_runtime_overrides(instance_name="inst-b")
        second = paths.get_webview2_dir()

        assert first != second
        assert first.name == "webview2-inst-a"
        assert second.name == "webview2-inst-b"

    def test_user_data_dir_alone_does_not_isolate_profile(self, _isolate, tmp_path):
        """--user-data-dir 只管用户数据根，管不到 WebView2 profile —— 这正是踩坑点。"""
        custom_root = tmp_path / "custom-user-root"
        custom_root.mkdir(parents=True, exist_ok=True)

        paths.configure_runtime_overrides(user_data_dir=str(custom_root))

        # 未指定实例名时，profile 仍是默认路径 —— 两个实例会抢同一个目录
        assert paths.get_webview2_dir() == (_isolate / "run" / "dev" / "webview2").resolve()

    def test_user_data_dir_with_instance_name_isolates(self, _isolate, tmp_path):
        """verify 实例的实际用法：--user-data-dir + --instance-name 组合。"""
        custom_root = tmp_path / "verify-1.0.10"
        custom_root.mkdir(parents=True, exist_ok=True)

        paths.configure_runtime_overrides(
            user_data_dir=str(custom_root),
            instance_name="Comfyui-Box-verify",
        )

        result = paths.get_webview2_dir()
        assert result == (_isolate / "run" / "dev" / "webview2-Comfyui-Box-verify").resolve()
        assert result != paths.get_runtime_data_dir("webview2").resolve()

    def test_instance_name_with_path_separators_is_sanitized(self, _isolate):
        """实例名含路径分隔符时必须净化，否则会在 run/dev 下凭空造出子目录层级。"""
        paths.configure_runtime_overrides(instance_name="a/b\\c")

        result = paths.get_webview2_dir()

        assert result.parent == (_isolate / "run" / "dev").resolve()
        assert "/" not in result.name and "\\" not in result.name

    def test_blank_instance_name_falls_back_to_default(self, _isolate):
        """纯空白实例名不应生成 webview2- 这种空后缀目录。"""
        paths.configure_runtime_overrides(instance_name="   ")

        assert paths.get_webview2_dir() == (_isolate / "run" / "dev" / "webview2").resolve()

    def test_instance_name_only_symbols_falls_back_to_default(self, _isolate):
        """净化后为空串时回退默认路径，避免生成 webview2- 目录。"""
        paths.configure_runtime_overrides(instance_name="///")

        assert paths.get_webview2_dir() == (_isolate / "run" / "dev" / "webview2").resolve()

    def test_profile_is_absolute(self, _isolate):
        """WebView2 只接受绝对路径。"""
        paths.configure_runtime_overrides(instance_name="Comfyui-Box-verify")

        assert paths.get_webview2_dir().is_absolute()

    def test_dev_and_verify_can_coexist(self, _isolate):
        """回归场景：dev 实例与 verify 实例同时启动，各自拿到 profile。"""
        dev_profile = paths.get_webview2_dir()

        paths.configure_runtime_overrides(instance_name="Comfyui-Box-verify")
        verify_profile = paths.get_webview2_dir()

        assert dev_profile != verify_profile
        assert dev_profile.is_dir()
        assert verify_profile.is_dir()
