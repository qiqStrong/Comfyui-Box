"""工作流节点计数解析测试

覆盖需求：工作流目录中混入非工作流 JSON（如预设列表）时不应抛异常，
同时要正确统计 UI 格式与 API 格式的节点数。
"""

import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[4]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend.src.core.workflow.parser import WorkflowParser  # noqa: E402


def test_ui格式按nodes计数():
    data = {"nodes": [{"id": 1}, {"id": 2}, {"id": 3}], "links": []}
    assert WorkflowParser.extract_node_count(data) == 3


def test_api格式按class_type计数():
    data = {
        "1": {"class_type": "KSampler", "inputs": {}},
        "2": {"class_type": "CheckpointLoaderSimple", "inputs": {}},
        "extra": "非节点字段",
    }
    assert WorkflowParser.extract_node_count(data) == 2


def test_顶层为列表时返回零不抛异常():
    """复现原缺陷：020-stg_advanced_presets.json 顶层是列表，旧实现直接 AttributeError"""
    assert WorkflowParser.extract_node_count([{"preset": "a"}, {"preset": "b"}]) == 0


def test_其他类型返回零():
    assert WorkflowParser.extract_node_count(None) == 0
    assert WorkflowParser.extract_node_count("text") == 0
    assert WorkflowParser.extract_node_count(42) == 0


def test_空字典返回零():
    assert WorkflowParser.extract_node_count({}) == 0


def test_nodes字段不是列表时回退到class_type计数():
    data = {"nodes": "broken", "1": {"class_type": "KSampler"}}
    assert WorkflowParser.extract_node_count(data) == 1


def test_虚拟节点不计入节点数():
    """列表卡片与详情解析必须同口径：Reroute / Note 不算节点"""
    data = {
        "nodes": [
            {"id": 1, "type": "KSampler"},
            {"id": 2, "type": "Reroute"},
            {"id": 3, "type": "Note"},
            {"id": 4, "type": "VAEDecode"},
        ],
        "links": [],
    }
    assert WorkflowParser.extract_node_count(data) == 2
    # 与 parse_data 的结果对齐，避免同一份文件出现两个节点数
    assert len(WorkflowParser.parse_data(data).nodes) == 2


def test_节点记录结构异常时不抛异常():
    data = {"nodes": ["字符串节点", None, {"id": 1, "type": "KSampler"}], "links": []}
    # 非字典记录不是节点，忽略；合法记录照常计数
    assert WorkflowParser.extract_node_count(data) == 1
    assert len(WorkflowParser.parse_data(data).nodes) == 1


def test_markdown_note与前端一样视为虚拟节点():
    data = {
        "nodes": [
            {"id": 1, "type": "KSampler"},
            {"id": 2, "type": "MarkdownNote"},
        ],
        "links": [],
    }
    assert WorkflowParser.extract_node_count(data) == 1
    assert len(WorkflowParser.parse_data(data).nodes) == 1


def test_子图实例展开为内部节点计数():
    """子图实例节点的 type 是子图定义 id，统计节点数时应展开内部节点"""
    data = {
        "nodes": [
            {"id": 1, "type": "GetNode"},
            {"id": 2, "type": "sub-uuid-1"},
            {"id": 3, "type": "Note"},
        ],
        "links": [],
        "definitions": {
            "subgraphs": [
                {
                    "id": "sub-uuid-1",
                    "nodes": [
                        {"id": 11, "type": "A"},
                        {"id": 12, "type": "B"},
                        {"id": 13, "type": "MarkdownNote"},
                    ],
                }
            ]
        },
    }
    assert WorkflowParser.extract_node_count(data) == 3
    parsed = WorkflowParser.parse_data(data)
    assert [n.type for n in parsed.nodes] == ["GetNode", "A", "B"]


def test_aux_id解析为GitHub地址():
    assert WorkflowParser._resolve_aux_id_url("kijai/ComfyUI-KJNodes") == "https://github.com/kijai/ComfyUI-KJNodes"
    assert WorkflowParser._resolve_aux_id_url("https://github.com/FX-FeiHou/ComfyUI-FeiHou-Toolbox.git") == "https://github.com/FX-FeiHou/ComfyUI-FeiHou-Toolbox"
    assert WorkflowParser._resolve_aux_id_url("") == ""
    assert WorkflowParser._resolve_aux_id_url(None) == ""
