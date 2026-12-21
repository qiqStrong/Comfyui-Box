"""系统提示词“默认预设”回归测试

覆盖：
- 首个预设自动成为默认；迁移逻辑优先“ComfyUI专家”，其次第一个预设
- 显式设置默认预设，增删改其它预设不会丢失默认记录
- 话题无记录 → 默认预设；显式 None → 无；显式预设 → 该预设
- 删除默认预设后自动回退到剩余预设
- AI 控制器桥接接口返回 default_preset_id / has_record
"""

import sys
from pathlib import Path

import pytest

_BACKEND_DIR = Path(__file__).resolve().parents[4]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _p in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend.src.core.ai.system_prompt_service import SystemPromptService  # noqa: E402
from backend.src.bridge.controllers.ai_controller import AIController  # noqa: E402


@pytest.fixture
def service(tmp_path):
    return SystemPromptService(tmp_path)


def test_first_preset_becomes_default(service):
    p1 = service.create_preset('预设A', '内容A')

    assert service.get_default_preset_id() == p1['id']

    p2 = service.create_preset('预设B', '内容B')
    # 新增第二个预设不应改变默认
    assert service.get_default_preset_id() == p1['id']
    assert p2['id'] != p1['id']


def test_migration_prefers_comfyui_expert_then_first(tmp_path):
    # 模拟老用户数据：system_prompts.json 没有 default_preset_id 字段
    data_dir = tmp_path / 'legacy'
    data_dir.mkdir()
    (data_dir / 'system_prompts.json').write_text(
        '{"presets": ['
        '{"id": "a", "name": "通用助手", "content": "A", "created_at": "2024-01-01", "updated_at": "2024-01-01"},'
        '{"id": "b", "name": "ComfyUI专家", "content": "B", "created_at": "2024-01-02", "updated_at": "2024-01-02"}'
        ']}',
        encoding='utf-8',
    )
    service = SystemPromptService(data_dir)
    assert service.get_default_preset_id() == 'b'

    # 没有“ComfyUI专家”时回退到第一个
    (data_dir / 'system_prompts.json').write_text(
        '{"presets": ['
        '{"id": "a", "name": "通用助手", "content": "A", "created_at": "2024-01-01", "updated_at": "2024-01-01"}'
        ']}',
        encoding='utf-8',
    )
    assert service.get_default_preset_id() == 'a'


def test_default_preset_persists_across_other_mutations(service):
    p1 = service.create_preset('预设A', '内容A')
    p2 = service.create_preset('预设B', '内容B')

    assert service.set_default_preset(p2['id']) is True
    assert service.get_default_preset_id() == p2['id']

    # 更新/新增预设后默认记录不丢
    service.update_preset(p1['id'], name='预设A改')
    service.create_preset('预设C', '内容C')
    assert service.get_default_preset_id() == p2['id']

    # 重建服务实例（模拟重启）依然保持
    assert SystemPromptService(service.data_dir).get_default_preset_id() == p2['id']


def test_set_default_rejects_missing_preset(service):
    service.create_preset('预设A', '内容A')
    assert service.set_default_preset('not-exist') is False


def test_effective_preset_resolution(service):
    p1 = service.create_preset('ComfyUI专家', '默认内容')
    p2 = service.create_preset('代码助手', '代码内容')

    # 无记录的话题 → 默认预设
    assert service.get_effective_preset_id('topic-new') == p1['id']
    assert service.get_effective_preset_content('topic-new') == '默认内容'

    # 显式选“无” → 不再套用默认
    service.set_active_preset('topic-none', None)
    assert service.has_active_record('topic-none') is True
    assert service.get_effective_preset_id('topic-none') is None
    assert service.get_effective_preset_content('topic-none') is None

    # 显式选其它预设 → 使用该预设
    service.set_active_preset('topic-code', p2['id'])
    assert service.get_effective_preset_content('topic-code') == '代码内容'

    # 话题引用的预设被删除 → 回退默认
    service.delete_preset(p2['id'])
    assert service.get_effective_preset_content('topic-code') == '默认内容'


def test_delete_default_preset_falls_back(service):
    p1 = service.create_preset('ComfyUI专家', '内容A')
    p2 = service.create_preset('预设B', '内容B')
    assert service.get_default_preset_id() == p1['id']

    service.delete_preset(p1['id'])
    assert service.get_default_preset_id() == p2['id']

    service.delete_preset(p2['id'])
    assert service.get_default_preset_id() is None


def test_controller_prompt_apis_expose_default_and_record(service):
    controller = AIController.__new__(AIController)
    controller.system_prompt_service = service

    p1 = service.create_preset('ComfyUI专家', '默认内容')
    p2 = service.create_preset('代码助手', '代码内容')

    result = controller.ai_get_system_prompts()
    assert result['success'] is True
    assert result['default_preset_id'] == p1['id']

    # 无记录的话题：has_record=False
    active = controller.ai_get_active_system_prompt('topic-new')
    assert active['success'] is True
    assert active['preset_id'] is None
    assert active['has_record'] is False
    assert active['default_preset_id'] == p1['id']

    # 显式“无”：has_record=True, preset_id=None
    service.set_active_preset('topic-none', None)
    active_none = controller.ai_get_active_system_prompt('topic-none')
    assert active_none['preset_id'] is None
    assert active_none['has_record'] is True

    # 设置默认预设
    changed = controller.ai_set_default_system_prompt(p2['id'])
    assert changed['success'] is True
    assert changed['default_preset_id'] == p2['id']
    assert service.get_effective_preset_content('topic-new') == '代码内容'

    # 不存在的预设
    failed = controller.ai_set_default_system_prompt('not-exist')
    assert failed['success'] is False
