"""
tela 多模型目录管理：把多个本地 models 目录合并成一个只读视图目录。

tela 原生只支持单模型根（TELA_MODELS / --models），也不读取 ComfyUI 的
extra_model_paths.yaml。为了复用用户已有的多个 ComfyUI models 目录与 yaml 映射目录，
Box 在视图目录里用目录联接（junction）挂载分类子目录、用硬链接（同盘）或
符号链接（跨盘）挂载模型文件，不复制模型、不改动原目录。
优先级按「主目录（可写）优先，其余按列表顺序，yaml 映射目录最后」。
"""

import os
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Callable, Dict, List, Optional

from backend.src.core.tela.yaml_model_paths import TELA_MODEL_CATEGORIES, load_environment_yaml_paths
from backend.src.utils.logger import app_logger as logger

CATEGORIES = TELA_MODEL_CATEGORIES
VIEW_DIR_NAME = ".comfyui-box-tela-view"
MAX_SCAN_FILES = 500


def _is_link_like(path: Path) -> bool:
    """目录联接、符号链接或其它重解析点。"""
    try:
        if os.path.islink(path):
            return True
        stat = os.lstat(path)
        return bool(getattr(stat, "st_file_attributes", 0) & 0x400)
    except OSError:
        return False


def _remove_view_entry(path: Path) -> None:
    """只删除视图目录内 Box 创建的链接与空目录，绝不跟随链接进入原目录。"""
    if _is_link_like(path):
        try:
            os.rmdir(path)
        except OSError:
            try:
                os.unlink(path)
            except OSError as error:
                logger.warning(f"[TelaModels] 无法移除视图链接 {path}: {error}")
        return
    if path.is_dir():
        for child in list(path.iterdir()):
            _remove_view_entry(child)
        try:
            os.rmdir(path)
        except OSError:
            pass
        return
    if path.is_file():
        try:
            if os.stat(path).st_nlink > 1:
                os.unlink(path)
        except OSError:
            pass


def _create_dir_link(target: Path, link: Path) -> None:
    if link.exists() or _is_link_like(link):
        _remove_view_entry(link)
    if os.name == "nt":
        try:
            import _winapi
            _winapi.CreateJunction(str(target), str(link))
            return
        except Exception:
            subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(link), str(target)],
                capture_output=True,
                timeout=15,
                shell=False,
                creationflags=0x08000000,
            )
            if link.exists():
                return
        raise OSError(f"无法创建目录联接: {link}")
    os.symlink(target, link, target_is_directory=True)


def _create_file_link(source: Path, target: Path) -> None:
    if target.exists() or _is_link_like(target):
        _remove_view_entry(target)
    try:
        os.link(source, target)
        return
    except OSError:
        pass
    try:
        os.symlink(source, target)
    except OSError as error:
        raise OSError(f"无法链接模型文件 {source.name}: {error}")


def _list_category_files(category_dir: Path) -> List[Path]:
    """列出分类目录下的文件（跳过链接目录，避免视图循环与重复统计）。"""
    if not category_dir.is_dir():
        return []
    files: List[Path] = []
    for current_root, dirs, names in os.walk(category_dir):
        dirs[:] = [name for name in dirs if not _is_link_like(Path(current_root) / name)]
        for name in names:
            files.append(Path(current_root) / name)
            if len(files) >= MAX_SCAN_FILES:
                return files
    return files


def _summarize_yaml_sources(mappings: List[Dict]) -> List[Dict]:
    """按 yaml 文件汇总自动纳入的映射目录数。"""
    groups: Dict[str, Dict] = {}
    for mapping in mappings:
        key = str(mapping.get("yaml") or "")
        if key not in groups:
            groups[key] = {"env": mapping.get("env", ""), "yaml": key, "dirs": 0}
        groups[key]["dirs"] += 1
    return list(groups.values())


class TelaModelRootManager:
    """模型根配置、yaml 映射扫描与视图目录构建。"""

    def __init__(self, config_manager, environments_provider: Optional[Callable[[], List[Dict]]] = None):
        self._config_manager = config_manager
        self._environments_provider = environments_provider
        self._lock = threading.RLock()

    def _yaml_mappings(self) -> List[Dict]:
        """读取已配置 ComfyUI 环境的 extra_model_paths.yaml 映射。"""
        if self._environments_provider is None:
            return []
        try:
            environments = self._environments_provider() or []
        except Exception as error:
            logger.warning(f"[TelaModels] 获取 ComfyUI 环境列表失败: {error}")
            return []
        return load_environment_yaml_paths(environments)

    def scan_root(self, path: str, mappings: Optional[List[Dict]] = None) -> Dict:
        """扫描一个 models 目录及其下归属的 yaml 映射目录。"""
        root = Path(path).expanduser()
        if not root.is_dir():
            return {"exists": False, "path": str(root), "categories": {}, "total_files": 0}
        resolved_root = root.resolve()
        categories: Dict[str, Dict] = {}
        seen_paths = set()
        for category in CATEGORIES:
            files = _list_category_files(root / category)
            seen_paths.update(item.resolve() for item in files)
            if files:
                categories[category] = {"count": len(files), "files": sorted(item.name for item in files)[:5]}
        yaml_categories = self._scan_yaml_mappings(resolved_root, mappings or [], seen_paths)
        for category, summary in yaml_categories.items():
            if category in categories:
                categories[category]["count"] += summary["count"]
                categories[category]["files"] = sorted(
                    set(categories[category]["files"]) | set(summary["files"])
                )[:5]
            else:
                categories[category] = summary
        total = sum(summary["count"] for summary in categories.values())
        return {
            "exists": True,
            "path": str(root),
            "categories": categories,
            "total_files": total,
            "yaml_mapped": bool(yaml_categories),
        }

    def _scan_yaml_mappings(self, root: Path, mappings: List[Dict], seen_paths: set) -> Dict[str, Dict]:
        """统计归属该根目录的 yaml 映射（即以该根为父目录的映射目录）。"""
        by_category: Dict[str, set] = {}
        for mapping in mappings:
            mapped = Path(mapping["path"]).resolve()
            if not mapped.is_relative_to(root):
                continue
            category = str(mapping["category"])
            by_category.setdefault(category, set())
            for file_path in _list_category_files(mapped):
                resolved = file_path.resolve()
                if resolved not in seen_paths:
                    seen_paths.add(resolved)
                    by_category[category].add(resolved)
        return {
            category: {"count": len(paths), "files": sorted(item.name for item in paths)[:5]}
            for category, paths in by_category.items() if paths
        }

    def get_roots(self, mappings: Optional[List[Dict]] = None) -> List[Dict]:
        """读取模型根列表并附带存在性、yaml 映射与扫描结果。"""
        mappings = self._yaml_mappings() if mappings is None else mappings
        with self._lock:
            config = self._config_manager.load_config()
            roots = config.get("models", {}).get("roots", [])
            enriched = []
            for index, root in enumerate(roots):
                path = str(root.get("path", ""))
                scan = self.scan_root(path, mappings) if path else {"exists": False, "total_files": 0, "categories": {}}
                enriched.append({
                    "id": root.get("id", ""),
                    "label": root.get("label") or Path(path).name,
                    "path": path,
                    "writable": bool(root.get("writable")),
                    "enabled": bool(root.get("enabled", True)),
                    "exists": scan.get("exists", False),
                    "total_files": scan.get("total_files", 0),
                    "categories": scan.get("categories", {}),
                    "yaml_mapped": bool(scan.get("yaml_mapped")),
                    "is_primary": bool(root.get("writable")) and bool(root.get("enabled", True)),
                    "order": index + 1,
                })
            return enriched

    def _save_roots(self, roots: List[Dict]) -> None:
        config = self._config_manager.load_config()
        config.setdefault("models", {})["roots"] = roots
        self._config_manager.save_config(config)

    def add_root(self, path: str, label: str = "", writable: bool = False) -> Dict:
        """新增模型根；第一个根默认成为可写主目录。"""
        candidate = Path(str(path).strip().strip('"')).expanduser()
        if not candidate.is_dir():
            return {"success": False, "message": "目录不存在"}
        with self._lock:
            config = self._config_manager.load_config()
            roots = config.setdefault("models", {}).setdefault("roots", [])
            resolved = str(candidate.resolve())
            if any(Path(item.get("path", "")).resolve() == Path(resolved) for item in roots if item.get("path")):
                return {"success": False, "message": "该目录已在列表中"}
            should_write = bool(writable) or not any(item.get("writable") for item in roots)
            if should_write:
                for item in roots:
                    item["writable"] = False
            roots.append({
                "id": uuid.uuid4().hex[:12],
                "label": (label or candidate.name).strip()[:80],
                "path": resolved,
                "writable": should_write,
                "enabled": True,
            })
            self._save_roots(roots)
        return {"success": True, "roots": self.get_roots()}

    def update_root(self, root_id: str, updates: Dict) -> Dict:
        """更新标签、启用状态或主目录标记。"""
        with self._lock:
            config = self._config_manager.load_config()
            roots = config.setdefault("models", {}).setdefault("roots", [])
            target = next((item for item in roots if item.get("id") == root_id), None)
            if not target:
                return {"success": False, "message": "未找到该模型目录"}
            if "label" in updates:
                target["label"] = str(updates.get("label") or "").strip()[:80] or Path(target.get("path", "")).name
            if "enabled" in updates:
                target["enabled"] = bool(updates.get("enabled"))
            if updates.get("writable"):
                for item in roots:
                    item["writable"] = item is target
                target["enabled"] = True
            self._save_roots(roots)
        return {"success": True, "roots": self.get_roots()}

    def remove_root(self, root_id: str) -> Dict:
        """移除模型根；若移除的是主目录，顺延第一个可用根为主目录。"""
        with self._lock:
            config = self._config_manager.load_config()
            roots = config.setdefault("models", {}).setdefault("roots", [])
            remaining = [item for item in roots if item.get("id") != root_id]
            if len(remaining) == len(roots):
                return {"success": False, "message": "未找到该模型目录"}
            if remaining and not any(item.get("writable") for item in remaining):
                remaining[0]["writable"] = True
            self._save_roots(remaining)
        return {"success": True, "roots": self.get_roots()}

    def reorder_roots(self, root_ids: List[str]) -> Dict:
        """按给定 id 顺序重排模型根。"""
        with self._lock:
            config = self._config_manager.load_config()
            roots = config.setdefault("models", {}).setdefault("roots", [])
            by_id = {item.get("id"): item for item in roots}
            ordered = [by_id[root_id] for root_id in root_ids if root_id in by_id]
            ordered.extend(item for item in roots if item.get("id") not in set(root_ids))
            self._save_roots(ordered)
        return {"success": True, "roots": self.get_roots()}

    def discover_candidates(self, environments: List[Dict]) -> List[Dict]:
        """从 ComfyUI 环境的 models 目录与 extra_model_paths.yaml 找出候选目录。"""
        existing = {str(Path(item["path"]).resolve()).lower() for item in self.get_roots() if item.get("path")}
        candidates: List[Dict] = []
        seen = set()
        yaml_paths = load_environment_yaml_paths(environments)
        for env in environments or []:
            env_path = str(env.get("path") or "").strip()
            if env_path:
                self._add_candidate(candidates, seen, existing, str(Path(env_path) / "models"),
                                    env.get("name") or Path(env_path).name, "models", yaml_paths)
        for mapping in yaml_paths:
            self._add_candidate(candidates, seen, existing, mapping["base_path"],
                                f"{mapping['env']} · {mapping['section']}", "yaml", yaml_paths)
        return candidates

    def _add_candidate(self, candidates: List[Dict], seen: set, existing: set,
                       path: str, label: str, source: str, yaml_paths: List[Dict]) -> None:
        models_dir = Path(path)
        if not models_dir.is_dir():
            return
        resolved = models_dir.resolve()
        key = str(resolved).lower()
        if key in seen:
            return
        seen.add(key)
        owned = [item for item in yaml_paths if Path(item["path"]).resolve().is_relative_to(resolved)]
        scan = self.scan_root(str(models_dir), owned)
        candidates.append({
            "label": label,
            "path": str(models_dir),
            "exists": True,
            "total_files": scan.get("total_files", 0),
            "already_added": key in existing,
            "source": source,
        })

    def _active_ordered_roots(self, config: Dict) -> List[Dict]:
        active = [
            item for item in config.get("models", {}).get("roots", [])
            if item.get("enabled", True) and Path(item.get("path", "")).is_dir()
        ]
        if not active:
            return []
        primary = next((item for item in active if item.get("writable")), active[0])
        return [primary, *[item for item in active if item is not primary]]

    def _view_signature(self, ordered: List[Dict], yaml_paths: List[Dict]) -> Dict:
        primary = ordered[0]
        return {
            "roots": [str(Path(item["path"]).resolve()) for item in ordered],
            "writable": str(Path(primary["path"]).resolve()),
            "yaml": sorted({str(mapping["path"]).lower() for mapping in yaml_paths}),
        }

    def refresh_view(self) -> Dict:
        """重建合并视图目录并返回摘要。"""
        with self._lock:
            config = self._config_manager.load_config()
            models = config.setdefault("models", {})
            ordered = self._active_ordered_roots(config)
            if not ordered:
                return {"success": False, "message": "请先添加至少一个可用的模型目录"}
            yaml_paths = self._yaml_mappings()
            view_dir = Path(models.get("view_dir") or (Path(ordered[0]["path"]) / VIEW_DIR_NAME))
            summary = self._build_view(view_dir, ordered, yaml_paths)
            summary["success"] = True
            summary["signature"] = self._view_signature(ordered, yaml_paths)
            summary["yaml_sources"] = _summarize_yaml_sources(yaml_paths)
            models["last_view"] = summary
            self._config_manager.save_config(config)
            return summary

    def _source_entries(self, ordered_roots: List[Dict], yaml_paths: List[Dict]) -> List[Dict]:
        """汇总手动根与 yaml 映射目录，按优先级去重。"""
        sources: List[Dict] = []
        seen = set()
        for root in ordered_roots:
            label = str(root.get("label") or root["path"])
            for category in CATEGORIES:
                source_dir = (Path(root["path"]) / category).resolve()
                key = (category, str(source_dir).lower())
                if key in seen or not source_dir.is_dir():
                    continue
                seen.add(key)
                sources.append({"category": category, "path": source_dir, "label": label})
        for mapping in yaml_paths:
            category = str(mapping["category"])
            source_dir = Path(mapping["path"]).resolve()
            key = (category, str(source_dir).lower())
            if key in seen or not source_dir.is_dir():
                continue
            seen.add(key)
            label = f"yaml · {mapping.get('section') or mapping.get('env') or 'extra_model_paths'}"
            sources.append({"category": category, "path": source_dir, "label": label})
        return sources

    def _build_view(self, view_dir: Path, ordered_roots: List[Dict], yaml_paths: Optional[List[Dict]] = None) -> Dict:
        view_dir.mkdir(parents=True, exist_ok=True)
        for child in list(view_dir.iterdir()):
            _remove_view_entry(child)
        linked_files = 0
        linked_dirs = 0
        conflicts: List[Dict] = []
        failed: List[Dict] = []
        seen_names: Dict[str, Dict[str, str]] = {}
        for source in self._source_entries(ordered_roots, yaml_paths or []):
            category = source["category"]
            category_dir = view_dir / category
            names = seen_names.setdefault(category, {})
            for entry in sorted(source["path"].iterdir(), key=lambda item: item.name.lower()):
                name = entry.name
                if name in names:
                    conflicts.append({"category": category, "name": name,
                                      "kept": names[name], "skipped": source["label"]})
                    continue
                target = category_dir / name
                try:
                    category_dir.mkdir(exist_ok=True)
                    if entry.is_dir():
                        _create_dir_link(entry, target)
                        linked_dirs += 1
                    elif entry.is_file():
                        _create_file_link(entry, target)
                        linked_files += 1
                    else:
                        continue
                    names[name] = source["label"]
                except OSError as error:
                    failed.append({"category": category, "name": name, "error": str(error)})
        return {
            "view_dir": str(view_dir),
            "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "roots": [str(item.get("path")) for item in ordered_roots],
            "linked_files": linked_files,
            "linked_dirs": linked_dirs,
            "conflicts": conflicts,
            "failed": failed,
        }

    def get_view_status(self) -> Dict:
        """返回合并视图状态：是否已构建、是否因目录列表或 yaml 映射变化而过期。"""
        config = self._config_manager.load_config()
        models = config.get("models", {})
        last_view = models.get("last_view") or {}
        ordered = self._active_ordered_roots(config)
        if not ordered:
            return {"built": False, "stale": False, "view_dir": "", "summary": {}}
        yaml_paths = self._yaml_mappings()
        signature = self._view_signature(ordered, yaml_paths)
        view_dir = str(Path(models.get("view_dir") or (Path(ordered[0]["path"]) / VIEW_DIR_NAME)))
        built = bool(last_view.get("view_dir")) and Path(last_view.get("view_dir")).is_dir()
        stale = not built or last_view.get("signature") != signature
        return {
            "built": built,
            "stale": stale,
            "view_dir": view_dir,
            "summary": last_view,
            "yaml_sources": _summarize_yaml_sources(yaml_paths),
        }

    def effective_model_env_dir(self) -> str:
        """返回应传给 TELA_MODELS 的目录：优先已构建视图，否则主目录。"""
        status = self.get_view_status()
        if status.get("built") and not status.get("stale"):
            return status.get("view_dir", "")
        with self._lock:
            roots = self.get_roots()
        primary = next((item for item in roots if item.get("is_primary")), None)
        return primary["path"] if primary else ""
