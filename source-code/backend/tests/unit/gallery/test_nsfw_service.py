"""NSFW 服务状态区分与显存上限配置测试。"""

import sys
import types
from pathlib import Path

import backend.src.gallery.nsfw.service as service_module
from backend.src.gallery.nsfw.classifier import NSFWClassifier
from backend.src.gallery.nsfw.service import NSFWClassifyService


def _fresh_service():
    svc = NSFWClassifyService()
    svc._classifier = None
    return svc


def test_status_missing_when_model_absent(monkeypatch, tmp_path):
    monkeypatch.setattr(service_module, "get_nsfw_model_path", lambda: tmp_path / "missing.onnx")
    svc = _fresh_service()

    assert svc.get_model_status() == "missing"
    assert svc.get_classifier() is None


def test_status_load_failed_when_classifier_raises(monkeypatch, tmp_path):
    model = tmp_path / "model.onnx"
    model.write_bytes(b"fake")
    monkeypatch.setattr(service_module, "get_nsfw_model_path", lambda: model)

    class _Broken:
        def __init__(self, *args, **kwargs):
            raise RuntimeError("onnx boom")

    monkeypatch.setattr(service_module, "NSFWClassifier", _Broken)
    svc = _fresh_service()

    state = svc.get_classifier_state()
    assert state["status"] == "load_failed"
    assert "onnx boom" in state["error"]
    assert svc.get_classifier() is None


def test_status_ok_and_uses_configured_gpu_limit(monkeypatch, tmp_path):
    model = tmp_path / "model.onnx"
    model.write_bytes(b"fake")
    monkeypatch.setattr(service_module, "get_nsfw_model_path", lambda: model)
    captured = {}

    class _FakeClassifier:
        def __init__(self, model_path, gpu_mem_limit_mb=512):
            captured["model_path"] = model_path
            captured["gpu_mem_limit_mb"] = gpu_mem_limit_mb

    monkeypatch.setattr(service_module, "NSFWClassifier", _FakeClassifier)
    svc = _fresh_service()
    monkeypatch.setattr(svc, "_get_gpu_mem_limit_mb", lambda: 256)

    assert svc.get_model_status() == "ok"
    assert captured["model_path"] == model
    assert captured["gpu_mem_limit_mb"] == 256


def test_classifier_gpu_limit_option(monkeypatch, tmp_path):
    captured = {}

    class _FakeSession:
        def __init__(self, model_path, providers):
            captured["providers"] = providers

        def get_inputs(self):
            return [types.SimpleNamespace(name="input")]

        def get_providers(self):
            return ["CUDAExecutionProvider", "CPUExecutionProvider"]

    fake_ort = types.ModuleType("onnxruntime")
    fake_ort.InferenceSession = _FakeSession
    monkeypatch.setitem(sys.modules, "onnxruntime", fake_ort)

    NSFWClassifier(tmp_path / "model.onnx", gpu_mem_limit_mb=1024)
    cuda_opts = next(
        item[1] for item in captured["providers"]
        if isinstance(item, tuple) and item[0] == "CUDAExecutionProvider"
    )
    assert cuda_opts["gpu_mem_limit"] == 1024 * 1024 * 1024

    NSFWClassifier(tmp_path / "model.onnx", gpu_mem_limit_mb=None)
    cuda_opts = next(
        item[1] for item in captured["providers"]
        if isinstance(item, tuple) and item[0] == "CUDAExecutionProvider"
    )
    assert "gpu_mem_limit" not in cuda_opts
