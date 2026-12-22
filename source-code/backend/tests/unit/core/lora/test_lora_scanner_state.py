"""LoRA 扫描器状态应为实例私有，不跨实例共享。"""

from backend.src.core.lora import LoraScanner


def test_scanner_state_is_per_instance(tmp_path):
    first = LoraScanner(project_root=str(tmp_path / "first"))
    second = LoraScanner(project_root=str(tmp_path / "second"))

    first.stop_pull()
    assert first.is_stopping() is True
    assert second.is_stopping() is False
    assert second.is_pulling() is False

    first._pull_progress = {"stage": "hash", "current": 1, "total": 2}
    assert second.get_pull_progress() is None

    first.reset_stop_flag()
    assert first.is_stopping() is False
