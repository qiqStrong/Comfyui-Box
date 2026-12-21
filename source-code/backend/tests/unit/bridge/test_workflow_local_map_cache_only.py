"""工作流控制器：本地节点映射只读缓存，不自动触发扫描"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from backend.src.bridge.controllers.workflow_controller import WorkflowController


def _make_controller(tmp_path):
    env = SimpleNamespace(path=str(tmp_path))
    env_manager = MagicMock()
    env_manager.get_current_environment.return_value = env
    return WorkflowController(environment_manager=env_manager)


def test_get_local_node_map_returns_cache_without_scanning(tmp_path):
    controller = _make_controller(tmp_path)
    fake_mapper = MagicMock()
    fake_mapper.get_local_scan_status.return_value = {"needsRescan": False, "hasCache": True}
    fake_mapper.get_local_node_map.return_value = {"nodes": {"KSampler": {}}, "plugins": {}}

    with patch("backend.src.utils.node_mapper.node_mapper", fake_mapper):
        result = controller.get_local_node_map()

    assert result["success"] is True
    assert result["data"]["nodes"] == {"KSampler": {}}
    assert result["needs_scan"] is False
    fake_mapper.scan_local_nodes.assert_not_called()
    fake_mapper.set_comfyui_path.assert_called_once_with(str(tmp_path))


def test_get_local_node_map_stale_cache_returns_data_with_flag(tmp_path):
    controller = _make_controller(tmp_path)
    fake_mapper = MagicMock()
    fake_mapper.get_local_scan_status.return_value = {"needsRescan": True, "hasCache": True}
    fake_mapper.get_local_node_map.return_value = {"nodes": {"Old": {}}, "plugins": {}}

    with patch("backend.src.utils.node_mapper.node_mapper", fake_mapper):
        result = controller.get_local_node_map()

    assert result["success"] is True
    assert result["needs_scan"] is True
    assert result["stale"] is True
    fake_mapper.scan_local_nodes.assert_not_called()


def test_get_local_node_map_missing_cache_reports_needs_scan(tmp_path):
    controller = _make_controller(tmp_path)
    fake_mapper = MagicMock()
    fake_mapper.get_local_scan_status.return_value = {"needsRescan": True, "hasCache": False}
    fake_mapper.get_local_node_map.return_value = None

    with patch("backend.src.utils.node_mapper.node_mapper", fake_mapper):
        result = controller.get_local_node_map()

    assert result["success"] is False
    assert result["needs_scan"] is True
    fake_mapper.scan_local_nodes.assert_not_called()


def test_explicit_scan_still_works(tmp_path):
    controller = _make_controller(tmp_path)
    fake_mapper = MagicMock()
    fake_mapper.scan_local_nodes.return_value = {"success": True, "nodeCount": 3}

    with patch("backend.src.utils.node_mapper.node_mapper", fake_mapper):
        result = controller.scan_local_nodes(force=True)

    assert result["success"] is True
    fake_mapper.scan_local_nodes.assert_called_once_with(force=True)
