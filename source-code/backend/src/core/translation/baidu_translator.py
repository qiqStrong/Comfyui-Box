"""
百度翻译器实现

支持两种鉴权/接口：
- API Key（Bearer，大模型文本翻译 API）：https://fanyi-api.baidu.com/ait/api/aiTextTranslate
- 密钥（MD5 sign，通用文本翻译 API）：https://fanyi-api.baidu.com/api/trans/vip/translate

凭据优先级：填写了 API Key 时走大模型翻译接口，否则使用密钥走通用翻译接口。
"""

import hashlib
import random
import re
import time
from typing import Any, Dict, List, Optional

import requests

from .base_translator import BaseTranslator, TranslationResult
from .baidu_usage import BaiduUsageTracker
from .html_processor import convert_html_to_readable_text, convert_text_to_html
from backend.src.utils.logger import app_logger as logger


GENERAL_API_URL = "https://fanyi-api.baidu.com/api/trans/vip/translate"
LLM_API_URL = "https://fanyi-api.baidu.com/ait/api/aiTextTranslate"
REQUEST_TIMEOUT = 15

#: 未认证标准版单次请求上限 1000 字符，取更保守的值保证各档位都能一次成功
MAX_CHUNK_CHARS = 900

#: 百度翻译错误码 → 可读提示
ERROR_CODE_MESSAGES: Dict[str, str] = {
    "52001": "请求超时，请稍后重试",
    "52002": "百度翻译系统错误，请稍后重试",
    "52003": "未授权用户：请检查 APPID 是否正确、对应翻译服务是否已开通",
    "54000": "必填参数为空，请检查百度翻译配置",
    "54001": "签名或 API Key 错误，请检查密钥配置",
    "54003": "访问频率受限（QPS 超限），请降低调用频率",
    "54004": "账户余额不足，请前往百度翻译开放平台控制台充值",
    "54005": "长文本请求过于频繁，请稍后重试",
    "58000": "客户端 IP 非法，请检查开发者信息中的 IP 白名单设置",
    "58001": "译文语言方向不支持，请检查源语言/目标语言",
    "58002": "服务当前已关闭，请前往管理控制台开启对应翻译服务",
    "58003": "此 IP 已被封禁，请明日再试或联系百度翻译",
    "58004": "模型参数错误",
    "59002": "翻译指令过长",
    "59003": "请求文本过长",
    "59004": "QPS 超限，请降低调用频率",
    "59007": "不翻译标签数量超限",
    "90107": "开发者认证未通过或未生效，请前往百度翻译开放平台完成认证",
    "20003": "请求内容存在安全风险",
}


class BaiduTranslateError(Exception):
    """百度翻译业务错误（携带错误码与可读提示）"""


class BaiduTranslator(BaseTranslator):
    """百度翻译器"""

    PROVIDER_NAME = "baidu"

    #: 系统语言代码 → 百度语言代码
    LANGUAGE_MAP: Dict[str, str] = {
        "auto": "auto",
        "zh": "zh",
        "zh-cn": "zh",
        "zh-tw": "cht",
        "cht": "cht",
        "en": "en",
        "en-us": "en",
        "en-gb": "en",
        "ja": "jp",
        "jp": "jp",
        "ko": "kor",
        "kor": "kor",
        "fr": "fra",
        "fra": "fra",
        "de": "de",
        "es": "spa",
        "spa": "spa",
        "ru": "ru",
        "pt": "pt",
        "it": "it",
        "nl": "nl",
        "pl": "pl",
        "th": "th",
        "vi": "vie",
        "vie": "vie",
        "ar": "ara",
        "ara": "ara",
    }

    def __init__(
        self,
        source_language: str = "auto",
        target_language: str = "zh-CN",
        proxy_config: Optional[Dict[str, Any]] = None,
        app_id: str = "",
        api_key: str = "",
        secret_key: str = "",
        usage_tracker: Optional[BaiduUsageTracker] = None,
    ):
        super().__init__(source_language, target_language, proxy_config)
        self.app_id = (app_id or "").strip()
        self.api_key = (api_key or "").strip()
        self.secret_key = (secret_key or "").strip()
        self._usage_tracker = usage_tracker

    # ---------- 配置与语言 ----------

    def _has_credentials(self) -> bool:
        return bool(self.app_id and (self.api_key or self.secret_key))

    def _get_proxies(self) -> Optional[Dict[str, str]]:
        proxy_url = self._get_proxy_url()
        if not proxy_url:
            return None
        return {"http": proxy_url, "https": proxy_url}

    def _convert_language_code(self, lang_code: str) -> str:
        """把系统语言代码转换为百度翻译要求的语种代码。"""
        if not lang_code:
            return "auto"
        normalized = lang_code.strip()
        mapped = self.LANGUAGE_MAP.get(normalized.lower())
        if mapped:
            return mapped
        base = normalized.split("-")[0].lower()
        return self.LANGUAGE_MAP.get(base, base)

    # ---------- 请求 ----------

    def _build_sign(self, chunk: str, salt: str) -> str:
        raw = f"{self.app_id}{chunk}{salt}{self.secret_key}"
        return hashlib.md5(raw.encode("utf-8")).hexdigest()

    def _parse_response(self, response: requests.Response) -> str:
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise BaiduTranslateError("百度翻译返回了无法解析的响应")

        error_code = payload.get("error_code")
        if error_code not in (None, "", 0, "0", "52000", 52000):
            code = str(error_code)
            message = ERROR_CODE_MESSAGES.get(code) or payload.get("error_msg") or "未知错误"
            raise BaiduTranslateError(f"百度翻译错误 {code}: {message}")

        results = payload.get("trans_result") or []
        lines: List[str] = []
        for item in results:
            if isinstance(item, dict) and item.get("dst") is not None:
                lines.append(str(item.get("dst")))
        if not lines:
            raise BaiduTranslateError("百度翻译返回结果为空")
        # 百度按换行拆分 trans_result，这里还原换行结构
        return "\n".join(lines)

    def _translate_chunk_general(self, chunk: str, from_lang: str, to_lang: str) -> str:
        salt = str(random.randint(32768, 65536))
        data = {
            "q": chunk,
            "from": from_lang,
            "to": to_lang,
            "appid": self.app_id,
            "salt": salt,
            "sign": self._build_sign(chunk, salt),
        }
        response = requests.post(
            GENERAL_API_URL,
            data=data,
            timeout=REQUEST_TIMEOUT,
            proxies=self._get_proxies(),
        )
        return self._parse_response(response)

    def _translate_chunk_llm(self, chunk: str, from_lang: str, to_lang: str) -> str:
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        payload = {
            "appid": self.app_id,
            "from": from_lang,
            "to": to_lang,
            "q": chunk,
        }
        response = requests.post(
            LLM_API_URL,
            json=payload,
            headers=headers,
            timeout=REQUEST_TIMEOUT,
            proxies=self._get_proxies(),
        )
        return self._parse_response(response)

    def _translate_chunk(self, chunk: str, from_lang: str, to_lang: str) -> str:
        if self.api_key:
            return self._translate_chunk_llm(chunk, from_lang, to_lang)
        return self._translate_chunk_general(chunk, from_lang, to_lang)

    # ---------- 文本处理 ----------

    @staticmethod
    def _is_html_content(text: str) -> bool:
        patterns = [r"<[a-zA-Z][^>]*>", r"</[a-zA-Z]+>"]
        return any(re.search(pattern, text) for pattern in patterns)

    @staticmethod
    def _split_by_length(text: str, max_length: int) -> List[str]:
        chunks: List[str] = []
        lines = text.split("\n")
        current = ""
        for line in lines:
            if len(current) + len(line) + 1 <= max_length:
                current += ("\n" if current else "") + line
            else:
                if current:
                    chunks.append(current)
                    current = ""
                if len(line) > max_length:
                    for index in range(0, len(line), max_length):
                        chunks.append(line[index:index + max_length])
                else:
                    current = line
        if current:
            chunks.append(current)
        return chunks

    def _split_text(self, text: str, max_length: int = MAX_CHUNK_CHARS) -> List[str]:
        """按段落/行/长度拆分文本，保证单次请求不超过限制。"""
        if len(text) <= max_length:
            return [text]

        paragraphs = text.split("\n\n")
        chunks: List[str] = []
        current = ""
        for para in paragraphs:
            if not para or not para.strip():
                continue
            candidate = f"{current}\n\n{para}" if current else para
            if len(candidate) <= max_length:
                current = candidate
                continue
            if current:
                chunks.append(current)
            if len(para) > max_length:
                chunks.extend(self._split_by_length(para, max_length))
                current = ""
            else:
                current = para
        if current:
            chunks.append(current)
        return chunks

    def _record_usage(self, chars: int) -> None:
        tracker = self._usage_tracker
        if tracker is None:
            tracker = BaiduUsageTracker()
        try:
            tracker.record(chars)
        except Exception as exc:  # 用量统计失败不应影响翻译主流程
            logger.warning(f"[BaiduTranslator] 记录用量失败: {exc}")

    # ---------- 对外接口 ----------

    def translate(self, text: str) -> TranslationResult:
        if not text or not text.strip():
            return TranslationResult(
                success=False,
                error_message="翻译文本为空",
                provider=self.PROVIDER_NAME,
            )

        if not self._has_credentials():
            return TranslationResult(
                success=False,
                error_message="未配置百度翻译凭据，请在系统设置中填写 APPID 以及 API Key 或密钥",
                provider=self.PROVIDER_NAME,
            )

        start_time = time.time()
        try:
            from_lang = self._convert_language_code(self.source_language)
            to_lang = self._convert_language_code(self.target_language)
            if to_lang == "auto":
                return TranslationResult(
                    success=False,
                    error_message="百度翻译目标语言不能为 auto",
                    provider=self.PROVIDER_NAME,
                )

            is_html = self._is_html_content(text)
            text_to_translate = convert_html_to_readable_text(text) if is_html else text
            chunks = self._split_text(text_to_translate)

            logger.debug(
                f"[BaiduTranslator] 开始翻译，鉴权方式: {'api_key' if self.api_key else 'sign'}，"
                f"语言: {from_lang}->{to_lang}，片段数: {len(chunks)}"
            )

            translated_chunks: List[str] = []
            for chunk in chunks:
                if not chunk or not chunk.strip():
                    continue
                translated = self._translate_chunk(chunk, from_lang, to_lang)
                translated_chunks.append(translated)
                self._record_usage(len(chunk))

            translated_text = "\n\n".join(translated_chunks)
            if not translated_text.strip():
                raise BaiduTranslateError("百度翻译返回结果为空")

            if is_html:
                translated_text = convert_text_to_html(translated_text)

            latency = time.time() - start_time
            logger.debug(f"[BaiduTranslator] 翻译完成，耗时: {latency:.2f}s")
            return TranslationResult(
                success=True,
                translated_text=translated_text,
                source_language=self.source_language,
                target_language=self.target_language,
                provider=self.PROVIDER_NAME,
                latency=latency,
            )
        except BaiduTranslateError as exc:
            latency = time.time() - start_time
            logger.error(f"[BaiduTranslator] 翻译失败: {exc}")
            return TranslationResult(
                success=False,
                error_message=str(exc),
                provider=self.PROVIDER_NAME,
                latency=latency,
            )
        except requests.RequestException as exc:
            latency = time.time() - start_time
            logger.error(f"[BaiduTranslator] 网络请求失败: {exc}")
            return TranslationResult(
                success=False,
                error_message=f"百度翻译网络请求失败: {exc}",
                provider=self.PROVIDER_NAME,
                latency=latency,
            )
        except Exception as exc:
            latency = time.time() - start_time
            logger.error(f"[BaiduTranslator] 翻译异常: {exc}")
            return TranslationResult(
                success=False,
                error_message=str(exc),
                provider=self.PROVIDER_NAME,
                latency=latency,
            )

    def is_available(self) -> bool:
        return self._has_credentials()
