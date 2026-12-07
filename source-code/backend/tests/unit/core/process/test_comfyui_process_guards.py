"""ComfyUI 启动前置校验测试

覆盖三类曾经"只在 ComfyUI 自己的日志里才看得见"的失败：
- 极客模式写 --port=8190，旧解析只认 --port 8190，端口回落 8188
- 端口被占用时仍照常 Popen，用户拿不到可读的报错
- extra_model_paths.yaml 被删后仍传 --extra-model-paths-config，ComfyUI 直接退出
"""

import socket
import sys
from pathlib import Path

import pytest

_BACKEND_DIR = Path(__file__).resolve().parents[4]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend.src.core.process.comfyui_process import ComfyUIProcess  # noqa: E402


@pytest.fixture
def process():
    """不接 pywebview 窗口的实例，_push_log 会降级到 logger"""
    return ComfyUIProcess(window=None)


class TestExtractPort:
    def test_separate_form(self, process):
        process._extract_port_from_args(["--port", "8190"])
        assert process.port == 8190

    def test_equals_form(self, process):
        """极客模式常写 --port=8190"""
        process._extract_port_from_args(["--port=8191"])
        assert process.port == 8191

    def test_last_occurrence_wins(self, process):
        process._extract_port_from_args(["--port", "8190", "--port=8192"])
        assert process.port == 8192

    def test_no_port_arg_falls_back_to_default(self, process):
        process.port = 9000
        process._extract_port_from_args(["--lowvram"])
        assert process.port == 8188

    def test_none_args_falls_back_to_default(self, process):
        process.port = 9000
        process._extract_port_from_args(None)
        assert process.port == 8188

    def test_invalid_value_falls_back_to_default(self, process):
        process._extract_port_from_args(["--port=abc"])
        assert process.port == 8188

    def test_out_of_range_falls_back_to_default(self, process):
        process._extract_port_from_args(["--port", "70000"])
        assert process.port == 8188

    def test_trailing_port_without_value_is_ignored(self, process):
        process._extract_port_from_args(["--lowvram", "--port"])
        assert process.port == 8188


class TestPortGuard:
    def test_free_port_passes(self, process):
        process.port = _pick_free_port()
        process._assert_port_free()  # 不抛异常即通过

    def test_occupied_port_raises(self, process):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
            server.bind(("127.0.0.1", 0))
            server.listen(1)
            process.port = server.getsockname()[1]
            with pytest.raises(RuntimeError, match="已被占用"):
                process._assert_port_free()


class TestExtraModelPathsValidation:
    def test_missing_file_raises(self, process, tmp_path):
        with pytest.raises(FileNotFoundError, match="extra_model_paths.yaml"):
            process._validate_extra_model_paths_config(
                ["--extra-model-paths-config", "extra_model_paths.yaml"], tmp_path
            )

    def test_existing_file_passes(self, process, tmp_path):
        (tmp_path / "extra_model_paths.yaml").write_text("comfyui:\n  base_path: D:/m\n", encoding="utf-8")
        process._validate_extra_model_paths_config(
            ["--extra-model-paths-config", "extra_model_paths.yaml"], tmp_path
        )

    def test_absolute_path_is_used_as_is(self, process, tmp_path):
        yaml_path = tmp_path / "custom.yaml"
        yaml_path.write_text("comfyui:\n  base_path: D:/m\n", encoding="utf-8")
        process._validate_extra_model_paths_config(
            ["--extra-model-paths-config", str(yaml_path)], tmp_path / "comfyui"
        )

    def test_equals_form_is_validated(self, process, tmp_path):
        with pytest.raises(FileNotFoundError):
            process._validate_extra_model_paths_config(
                ["--extra-model-paths-config=nope.yaml"], tmp_path
            )

    def test_no_arg_is_noop(self, process, tmp_path):
        process._validate_extra_model_paths_config(["--lowvram"], tmp_path)


class TestGpuEnvVarPriority:
    def test_custom_var_wins_over_device_selection(self, process):
        gpu_vars = {"CUDA_VISIBLE_DEVICES": "0", "HIP_VISIBLE_DEVICES": "-1"}
        remaining, overridden = process._drop_overridden_gpu_vars(
            gpu_vars, {"CUDA_VISIBLE_DEVICES": "2"}
        )
        assert overridden == {"CUDA_VISIBLE_DEVICES"}
        assert "CUDA_VISIBLE_DEVICES" not in remaining
        assert remaining["HIP_VISIBLE_DEVICES"] == "-1"

    def test_no_conflict_keeps_all(self, process):
        gpu_vars = {"CUDA_VISIBLE_DEVICES": "0"}
        remaining, overridden = process._drop_overridden_gpu_vars(gpu_vars, {"HF_ENDPOINT": "x"})
        assert overridden == set()
        assert remaining == {"CUDA_VISIBLE_DEVICES": "0"}

    def test_empty_inputs(self, process):
        assert process._drop_overridden_gpu_vars({}, {"CUDA_VISIBLE_DEVICES": "1"}) == ({}, set())
        assert process._drop_overridden_gpu_vars({"CUDA_VISIBLE_DEVICES": "0"}, {}) == (
            {"CUDA_VISIBLE_DEVICES": "0"},
            set(),
        )


def _pick_free_port() -> int:
    """借一个当前空闲的端口号，绑定后立刻释放"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]
