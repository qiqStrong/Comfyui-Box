"""百度翻译接入与用量统计单元测试（不发起真实网络请求，不触碰真实用户配置）。"""

import json
import hashlib

import pytest

from backend.src.core.ai import secret_store
from backend.src.core.settings_manager import SettingsManager
from backend.src.core.translation.baidu_translator import (
    GENERAL_API_URL,
    LLM_API_URL,
    BaiduTranslator,
)
from backend.src.core.translation.baidu_usage import BaiduUsageTracker


@pytest.fixture(autouse=True)
def isolated_secret_key(tmp_path):
    """把 secret_store 的密钥文件隔离到临时目录，避免污染真实用户数据。"""
    secret_store.set_key_path_for_testing(tmp_path / "ai_fernet.key")
    secret_store.reset_cipher_cache()
    yield
    secret_store.set_key_path_for_testing(None)
    secret_store.reset_cipher_cache()


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise AssertionError(f"unexpected HTTP status {self.status_code}")

    def json(self):
        return self._payload


def _make_translator(**kwargs):
    tracker = kwargs.pop("usage_tracker", BaiduUsageTracker(storage_path=kwargs.pop("usage_path")))
    return BaiduTranslator(**kwargs, usage_tracker=tracker)


class TestBaiduLanguageMapping:
    @pytest.mark.unit
    @pytest.mark.parametrize(
        "system_code,expected",
        [
            ("zh-CN", "zh"),
            ("zh-TW", "cht"),
            ("en-US", "en"),
            ("en-GB", "en"),
            ("ja", "jp"),
            ("ko", "kor"),
            ("fr", "fra"),
            ("de", "de"),
            ("es", "spa"),
            ("ru", "ru"),
            ("auto", "auto"),
        ],
    )
    def test_语言代码转换(self, system_code, expected):
        translator = _make_translator(target_language="zh-CN", usage_path=None)
        assert translator._convert_language_code(system_code) == expected


class TestBaiduTranslatorAuth:
    @pytest.mark.unit
    def test_缺少凭据时返回明确错误(self, tmp_path):
        translator = _make_translator(app_id="", api_key="", secret_key="", usage_path=tmp_path / "u.json")
        result = translator.translate("hello")
        assert result.success is False
        assert "未配置百度翻译凭据" in result.error_message
        assert translator.is_available() is False

    @pytest.mark.unit
    def test_密钥模式使用通用接口并校验签名(self, monkeypatch, tmp_path):
        captured = {}

        def fake_post(url, data=None, json=None, headers=None, timeout=None, proxies=None):
            captured.update(url=url, data=data, headers=headers)
            return FakeResponse({"from": "en", "to": "zh", "trans_result": [{"src": "hello", "dst": "你好"}]})

        monkeypatch.setattr("backend.src.core.translation.baidu_translator.requests.post", fake_post)
        translator = _make_translator(
            app_id="20240001",
            secret_key="secret123",
            source_language="auto",
            target_language="zh-CN",
            usage_path=tmp_path / "usage.json",
        )
        result = translator.translate("hello")

        assert result.success is True
        assert result.translated_text == "你好"
        assert captured["url"] == GENERAL_API_URL
        assert captured["headers"] is None
        data = captured["data"]
        expected_sign = hashlib.md5(
            f"20240001hello{data['salt']}secret123".encode("utf-8")
        ).hexdigest()
        assert data["sign"] == expected_sign
        assert data["from"] == "auto"
        assert data["to"] == "zh"

    @pytest.mark.unit
    def test_API_Key模式走大模型接口并使用Bearer(self, monkeypatch, tmp_path):
        captured = {}

        def fake_post(url, data=None, json=None, headers=None, timeout=None, proxies=None):
            captured.update(url=url, json=json, headers=headers)
            return FakeResponse({"from": "zh", "to": "en", "trans_result": [{"src": "你好", "dst": "Hello"}]})

        monkeypatch.setattr("backend.src.core.translation.baidu_translator.requests.post", fake_post)
        translator = _make_translator(
            app_id="20240001",
            api_key="api-key-xyz",
            secret_key="should-not-be-used",
            source_language="zh-CN",
            target_language="en-US",
            usage_path=tmp_path / "usage.json",
        )
        result = translator.translate("你好")

        assert result.success is True
        assert result.translated_text == "Hello"
        assert captured["url"] == LLM_API_URL
        assert captured["headers"]["Authorization"] == "Bearer api-key-xyz"
        assert captured["json"] == {"appid": "20240001", "from": "zh", "to": "en", "q": "你好"}

    @pytest.mark.unit
    def test_百度错误码转换为可读提示(self, monkeypatch, tmp_path):
        def fake_post(*args, **kwargs):
            return FakeResponse({"error_code": "54004", "error_msg": "Balance not enough"})

        monkeypatch.setattr("backend.src.core.translation.baidu_translator.requests.post", fake_post)
        translator = _make_translator(
            app_id="20240001",
            secret_key="secret123",
            usage_path=tmp_path / "usage.json",
        )
        result = translator.translate("hello")
        assert result.success is False
        assert "54004" in result.error_message
        assert "余额不足" in result.error_message

    @pytest.mark.unit
    def test_多行返回按换行还原(self, monkeypatch, tmp_path):
        def fake_post(*args, **kwargs):
            return FakeResponse(
                {
                    "trans_result": [
                        {"src": "line1", "dst": "第一行"},
                        {"src": "line2", "dst": "第二行"},
                    ]
                }
            )

        monkeypatch.setattr("backend.src.core.translation.baidu_translator.requests.post", fake_post)
        translator = _make_translator(
            app_id="20240001",
            secret_key="secret123",
            usage_path=tmp_path / "usage.json",
        )
        result = translator.translate("line1\nline2")
        assert result.success is True
        assert result.translated_text == "第一行\n第二行"


class TestBaiduUsageTracker:
    @pytest.mark.unit
    def test_记录与汇总当前月用量(self, tmp_path):
        tracker = BaiduUsageTracker(storage_path=tmp_path / "baidu_usage.json")
        tracker.record(120)
        tracker.record(80, requests=1)

        summary = tracker.get_summary("personal")
        assert summary["usedChars"] == 200
        assert summary["requests"] == 2
        assert summary["quotaChars"] == 1_000_000
        assert summary["remainingChars"] == 1_000_000 - 200
        assert summary["plan"] == "personal"
        assert summary["source"] == "local"

    @pytest.mark.unit
    def test_未知套餐回退未认证额度(self, tmp_path):
        tracker = BaiduUsageTracker(storage_path=tmp_path / "baidu_usage.json")
        summary = tracker.get_summary("unknown-plan")
        assert summary["plan"] == "unverified"
        assert summary["quotaChars"] == 50_000

    @pytest.mark.unit
    def test_翻译成功后累计字符数(self, monkeypatch, tmp_path):
        def fake_post(*args, **kwargs):
            return FakeResponse({"trans_result": [{"src": "hello", "dst": "你好"}]})

        monkeypatch.setattr("backend.src.core.translation.baidu_translator.requests.post", fake_post)
        usage_path = tmp_path / "usage.json"
        translator = _make_translator(
            app_id="20240001",
            secret_key="secret123",
            usage_path=usage_path,
        )
        assert translator.translate("hello").success is True
        tracker = BaiduUsageTracker(storage_path=usage_path)
        assert tracker.get_summary()["usedChars"] == 5


class TestBaiduSettingsSecretStorage:
    @pytest.mark.unit
    def test_密钥加密落盘且读取时掩码(self, tmp_path):
        manager = SettingsManager(config_dir=str(tmp_path))
        result = manager.update_translation_settings(
            {
                "provider": "baidu",
                "baiduAppId": "20240001",
                "baiduApiKey": "api-key-plain",
                "baiduSecretKey": "secret-plain",
                "baiduPlan": "personal",
            }
        )
        assert result["success"] is True

        on_disk = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
        stored = on_disk["translation"]
        assert stored["baiduApiKey"].startswith("encrypted:")
        assert stored["baiduSecretKey"].startswith("encrypted:")
        assert "plain" not in stored["baiduApiKey"]
        assert "plain" not in stored["baiduSecretKey"]

        # 内部运行时读取得到明文
        runtime = manager.get_translation_runtime_settings()
        assert runtime["baiduApiKey"] == "api-key-plain"
        assert runtime["baiduSecretKey"] == "secret-plain"

        # 前端读取得到掩码与已配置标记
        frontend = manager.get_settings()["settings"]["translation"]
        assert frontend["baiduApiKey"] != "api-key-plain"
        assert "*" in frontend["baiduApiKey"]
        assert frontend["hasBaiduApiKey"] is True
        assert frontend["hasBaiduSecretKey"] is True

    @pytest.mark.unit
    def test_前端回传掩码不会覆盖已有密钥(self, tmp_path):
        manager = SettingsManager(config_dir=str(tmp_path))
        manager.update_translation_settings(
            {"baiduAppId": "20240001", "baiduApiKey": "api-key-plain", "baiduSecretKey": "secret-plain"}
        )
        frontend = manager.get_settings()["settings"]["translation"]

        # 模拟设置页整表保存：掩码原样回传
        manager.update_settings(
            {
                "translation": {
                    "provider": "baidu",
                    "baiduAppId": "20240001",
                    "baiduApiKey": frontend["baiduApiKey"],
                    "baiduSecretKey": frontend["baiduSecretKey"],
                }
            }
        )

        runtime = manager.get_translation_runtime_settings()
        assert runtime["baiduApiKey"] == "api-key-plain"
        assert runtime["baiduSecretKey"] == "secret-plain"

    @pytest.mark.unit
    def test_清空字段可清除密钥(self, tmp_path):
        manager = SettingsManager(config_dir=str(tmp_path))
        manager.update_translation_settings(
            {"baiduAppId": "20240001", "baiduApiKey": "api-key-plain", "baiduSecretKey": "secret-plain"}
        )
        manager.update_settings({"translation": {"baiduApiKey": "", "baiduSecretKey": ""}})

        on_disk = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
        assert on_disk["translation"]["baiduApiKey"] == ""
        assert on_disk["translation"]["baiduSecretKey"] == ""
        frontend = manager.get_settings()["settings"]["translation"]
        assert frontend["hasBaiduApiKey"] is False
        assert frontend["hasBaiduSecretKey"] is False
