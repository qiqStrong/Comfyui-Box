"""
百度翻译用量统计

百度翻译开放平台未提供公开的用量查询接口（控制台用量依赖登录态 Cookie），
因此这里按自然月记录通过本应用调用百度翻译的源语言字符数，用于本地展示与额度预估。
实际额度与消费仍以百度翻译开放平台控制台为准。
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from backend.src.utils.logger import app_logger as logger


#: 百度通用翻译 API 各认证档位的每月免费字符额度
BAIDU_PLANS: Dict[str, Dict[str, Any]] = {
    "unverified": {"label": "未认证（标准版）", "monthlyQuota": 50_000},
    "personal": {"label": "个人认证（高级版）", "monthlyQuota": 1_000_000},
    "enterprise": {"label": "企业认证（尊享版）", "monthlyQuota": 2_000_000},
}

DEFAULT_PLAN = "unverified"


class BaiduUsageTracker:
    """按自然月累计百度翻译字符用量（本地统计，线程安全，原子写入）。"""

    def __init__(self, storage_path: Optional[Path] = None):
        """
        Args:
            storage_path: 统计文件路径；默认 <用户数据根>/data/translation/baidu_usage.json
        """
        self._storage_path = Path(storage_path) if storage_path is not None else None
        self._lock = threading.RLock()

    @property
    def storage_path(self) -> Path:
        """统计文件路径（延迟解析，避免测试导入时触碰真实用户目录）。"""
        if self._storage_path is not None:
            return self._storage_path
        from backend.src.utils.paths import get_data_dir

        return get_data_dir("translation") / "baidu_usage.json"

    @staticmethod
    def _current_month() -> str:
        return datetime.now().strftime("%Y-%m")

    def _load(self) -> Dict[str, Any]:
        path = self.storage_path
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {"months": {}}
        except (OSError, ValueError) as exc:
            logger.warning(f"[BaiduUsage] 读取用量统计失败，按空统计处理: {exc}")
            return {"months": {}}
        if not isinstance(raw, dict) or not isinstance(raw.get("months"), dict):
            return {"months": {}}
        return raw

    def _save(self, data: Dict[str, Any]) -> None:
        path = self.storage_path
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".baidu_usage.", suffix=".tmp")
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, path)
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

    def record(self, chars: int, requests: int = 1) -> None:
        """记录一次成功调用消耗的源语言字符数。"""
        if chars <= 0:
            return
        month = self._current_month()
        with self._lock:
            data = self._load()
            entry = data["months"].get(month) or {"chars": 0, "requests": 0}
            entry["chars"] = int(entry.get("chars", 0)) + int(chars)
            entry["requests"] = int(entry.get("requests", 0)) + max(int(requests), 0)
            data["months"][month] = entry
            data["updatedAt"] = datetime.now().isoformat()
            try:
                self._save(data)
            except OSError as exc:
                logger.warning(f"[BaiduUsage] 写入用量统计失败: {exc}")

    def get_summary(self, plan: str = DEFAULT_PLAN) -> Dict[str, Any]:
        """返回当前自然月的本地用量汇总及按套餐估算的剩余额度。"""
        month = self._current_month()
        with self._lock:
            data = self._load()
            entry = data["months"].get(month) or {"chars": 0, "requests": 0}
            updated_at = data.get("updatedAt")

        normalized_plan = plan if plan in BAIDU_PLANS else DEFAULT_PLAN
        plan_info = BAIDU_PLANS[normalized_plan]
        quota = int(plan_info["monthlyQuota"])
        used = int(entry.get("chars", 0))
        return {
            "month": month,
            "usedChars": used,
            "requests": int(entry.get("requests", 0)),
            "plan": normalized_plan,
            "planLabel": plan_info["label"],
            "quotaChars": quota,
            "remainingChars": max(quota - used, 0),
            "quotaKnown": True,
            "source": "local",
            "updatedAt": updated_at,
        }
