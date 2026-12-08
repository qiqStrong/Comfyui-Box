"""
ComfyUI 命令行端口解析的单元测试

对应缺陷：启动参数里 `--listen` 不带值（ComfyUI 里它是可选值参数），
紧跟其后的 `--input-directory` 被当成 listen 值去解析端口，解析失败后
每轮进程扫描都打一条 warning，日志被刷屏。

验证点：
- `--listen` 后面跟另一个选项时不误取
- `--port` 后面跟另一个选项时不误取
- 正常带值的写法仍然能解析
- 取不到端口时安静回退到默认端口
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from backend.src.core.process.process_detector import ProcessDetector  # noqa: E402

DEFAULT_PORT = 8188


@pytest.fixture
def detector() -> ProcessDetector:
    return ProcessDetector()


def test_listen_without_value_falls_back_to_default(detector):
    """--listen 不带值、后面跟 --input-directory 时用默认端口。"""
    cmdline = [
        "python.exe",
        "main.py",
        "--listen",
        "--input-directory",
        "D:/ComfyUI/input",
    ]

    assert detector.extract_port_from_cmdline(cmdline) == DEFAULT_PORT


def test_listen_without_value_does_not_warn(detector, caplog):
    """取不到端口不该刷 warning。"""
    import logging

    cmdline = ["python.exe", "main.py", "--listen", "--input-directory", "D:/input"]

    with caplog.at_level(logging.WARNING, logger="Comfyui-Box"):
        detector.extract_port_from_cmdline(cmdline)

    warnings = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert warnings == []


def test_listen_with_host_and_port(detector):
    cmdline = ["python.exe", "main.py", "--listen", "0.0.0.0:8189"]
    assert detector.extract_port_from_cmdline(cmdline) == 8189


def test_listen_with_bare_port(detector):
    cmdline = ["python.exe", "main.py", "--listen", "8190"]
    assert detector.extract_port_from_cmdline(cmdline) == 8190


def test_listen_equals_form(detector):
    cmdline = ["python.exe", "main.py", "--listen=127.0.0.1:8191"]
    assert detector.extract_port_from_cmdline(cmdline) == 8191


def test_port_argument(detector):
    cmdline = ["python.exe", "main.py", "--port", "8192"]
    assert detector.extract_port_from_cmdline(cmdline) == 8192


def test_port_equals_form(detector):
    cmdline = ["python.exe", "main.py", "--port=8193"]
    assert detector.extract_port_from_cmdline(cmdline) == 8193


def test_port_without_value_is_ignored(detector):
    """--port 后面直接跟另一个选项时不能把它当端口号。"""
    cmdline = ["python.exe", "main.py", "--port", "--preview-method", "auto"]

    assert detector.extract_port_from_cmdline(cmdline) == DEFAULT_PORT


def test_port_takes_precedence_over_listen(detector):
    cmdline = ["python.exe", "main.py", "--listen", "0.0.0.0:8189", "--port", "8194"]
    assert detector.extract_port_from_cmdline(cmdline) == 8194


def test_no_port_argument_uses_default(detector):
    cmdline = ["python.exe", "main.py", "--input-directory", "D:/input"]
    assert detector.extract_port_from_cmdline(cmdline) == DEFAULT_PORT


def test_listen_with_hostname_has_no_port(detector):
    """--listen localhost 这种没有端口，回退默认值且不报错。"""
    cmdline = ["python.exe", "main.py", "--listen", "localhost"]
    assert detector.extract_port_from_cmdline(cmdline) == DEFAULT_PORT


def test_empty_cmdline(detector):
    assert detector.extract_port_from_cmdline([]) == DEFAULT_PORT
