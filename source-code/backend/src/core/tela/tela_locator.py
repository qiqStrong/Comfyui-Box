"""
tela 可执行文件定位、版本探测、doctor 体检与 GPU 信息采集。

所有子进程调用都显式设置超时、关闭 shell，并强制 UTF-8 解码，避免中文路径/输出乱码。
"""

import json
import os
import platform
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Optional

from backend.src.utils.logger import app_logger as logger

CREATE_NO_WINDOW = 0x08000000
_VERSION_RE = re.compile(r"(\d+\.\d+\.\d+)")
_CUDA_UMD_RE = re.compile(r"CUDA (?:UMD )?Version:\s*(\d+)\.(\d+)")
_SUPPORTED_COMPUTE_CAPS = {"8.6", "8.9", "12.0", "12.1"}


def get_default_install_dir() -> Path:
    """默认安装目录：%LOCALAPPDATA%/tela（与官方 install.ps1 一致）。"""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "tela"
    return Path.home() / "AppData" / "Local" / "tela"


def _run_command(args: List[str], timeout: int) -> Optional[subprocess.CompletedProcess]:
    try:
        return subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            shell=False,
            creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except FileNotFoundError:
        return None
    except subprocess.TimeoutExpired:
        logger.warning(f"[TelaLocator] 命令超时({timeout}s): {args[0]}")
        return None
    except OSError as error:
        logger.warning(f"[TelaLocator] 命令执行失败: {error}")
        return None


def _candidate_paths(config: Dict) -> List[Path]:
    install = config.get("install", {}) if isinstance(config, dict) else {}
    candidates: List[Path] = []
    explicit_exe = str(install.get("tela_exe") or "").strip()
    if explicit_exe:
        candidates.append(Path(explicit_exe))
    install_dir = str(install.get("install_dir") or "").strip()
    if install_dir:
        candidates.append(Path(install_dir) / "bin" / "tela.exe")
    candidates.append(get_default_install_dir() / "bin" / "tela.exe")
    which_path = shutil.which("tela")
    if which_path:
        candidates.append(Path(which_path))
    return candidates


def resolve_tela_exe(config: Dict) -> Optional[Path]:
    """按优先级定位 tela.exe：显式 exe > 配置安装目录 > 默认目录 > PATH。"""
    for candidate in _candidate_paths(config):
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    return None


def get_tela_version(exe: Path) -> Dict:
    """读取 tela --version，解析语义化版本号。"""
    completed = _run_command([str(exe), "--version"], timeout=10)
    if not completed or completed.returncode != 0:
        return {"version": "", "raw": (completed.stdout or completed.stderr or "") if completed else ""}
    raw = (completed.stdout or "").strip()
    match = _VERSION_RE.search(raw)
    return {"version": match.group(1) if match else "", "raw": raw[:400]}


def run_doctor(exe: Path, timeout: int = 60) -> Dict:
    """执行 tela doctor --json，返回解析结果与原始文本。"""
    completed = _run_command([str(exe), "doctor", "--json"], timeout=timeout)
    if not completed:
        return {"success": False, "error": "tela doctor 执行失败或超时", "data": None, "raw": ""}
    raw = (completed.stdout or "").strip()
    if not raw:
        raw = (completed.stderr or "").strip()
    data = _extract_json(raw)
    if completed.returncode != 0:
        return {"success": False, "error": raw[:500] or "tela doctor 返回非零退出码",
                "data": data, "raw": raw[:20000]}
    return {"success": data is not None, "error": "" if data is not None else "无法解析 doctor 输出",
            "data": data, "raw": raw[:20000]}


def _extract_json(text: str):
    """容忍日志前缀：截取第一个 { 到最后一个 } 之间再解析。"""
    if not text:
        return None
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None


def get_gpu_info() -> Dict:
    """用 nvidia-smi 获取显卡架构/驱动信息，并给出推荐的 CUDA 变体。"""
    query = _run_command(
        ["nvidia-smi", "--query-gpu=name,driver_version,compute_cap,memory.total",
         "--format=csv,noheader,nounits"],
        timeout=8,
    )
    if not query or query.returncode != 0 or not query.stdout.strip():
        return {"available": False, "recommended_variant": "cu128", "supported": False}
    line = query.stdout.strip().splitlines()[0]
    parts = [part.strip() for part in line.split(",")]
    name = parts[0] if len(parts) > 0 else ""
    driver = parts[1] if len(parts) > 1 else ""
    compute_cap = parts[2] if len(parts) > 2 else ""
    try:
        vram_mb = int(float(parts[3])) if len(parts) > 3 else 0
    except ValueError:
        vram_mb = 0
    driver_cuda, recommended = _detect_driver_cuda()
    return {
        "available": True,
        "name": name,
        "driver_version": driver,
        "compute_cap": compute_cap,
        "vram_mb": vram_mb,
        "driver_cuda": driver_cuda,
        "recommended_variant": recommended,
        "supported": compute_cap in _SUPPORTED_COMPUTE_CAPS,
    }


def _detect_driver_cuda() -> tuple:
    """解析 nvidia-smi 头部 CUDA UMD 版本，决定 cu134 还是 cu128。"""
    completed = _run_command(["nvidia-smi"], timeout=8)
    text = completed.stdout if completed and completed.returncode == 0 else ""
    match = _CUDA_UMD_RE.search(text or "")
    if not match:
        return "", "cu128"
    major = int(match.group(1))
    return f"{match.group(1)}.{match.group(2)}", "cu134" if major >= 13 else "cu128"


_HARDWARE_CACHE = {"at": 0.0, "data": None}
_HARDWARE_TTL_SECONDS = 180


def _nvidia_compute_caps() -> Dict[int, str]:
    """从 nvidia-smi 获取每张 NVIDIA 卡的 compute capability。"""
    completed = _run_command(
        ["nvidia-smi", "--query-gpu=index,compute_cap", "--format=csv,noheader"],
        timeout=8,
    )
    caps: Dict[int, str] = {}
    if not completed or completed.returncode != 0:
        return caps
    for line in completed.stdout.strip().splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) >= 2 and parts[0].isdigit():
            caps[int(parts[0])] = parts[1]
    return caps


def get_hardware_info(force: bool = False) -> Dict:
    """采集本机 GPU（含核显）、内存与 CPU 信息，供前端按真实硬件生成参数选项。"""
    now = time.time()
    cached = _HARDWARE_CACHE.get("data")
    if cached is not None and not force and now - _HARDWARE_CACHE.get("at", 0.0) < _HARDWARE_TTL_SECONDS:
        return {"gpus": [dict(item) for item in cached["gpus"]],
                "ram_total_mb": cached["ram_total_mb"], "cpu": dict(cached["cpu"])}
    gpus = _collect_gpus()
    ram_mb, cpu = _collect_host_info()
    data = {"gpus": gpus, "ram_total_mb": ram_mb, "cpu": cpu}
    _HARDWARE_CACHE.update({"at": now, "data": data})
    return {"gpus": [dict(item) for item in gpus], "ram_total_mb": ram_mb, "cpu": dict(cpu)}


def _collect_gpus() -> List[Dict]:
    try:
        from backend.src.core.env.device_detector import DeviceDetector
        raw_devices = DeviceDetector.get_compute_devices()
    except Exception as error:
        logger.warning(f"[TelaLocator] 设备探测失败，回退 nvidia-smi: {error}")
        raw_devices = []
    caps = _nvidia_compute_caps()
    gpus: List[Dict] = []
    for device in raw_devices:
        device_type = str(device.get("type") or "")
        index = int(device.get("index", 0))
        is_nvidia = device_type == "nvidia"
        compute_cap = caps.get(index, "") if is_nvidia else ""
        cuda_supported = is_nvidia and bool(device.get("compatible", True))
        if is_nvidia and compute_cap and compute_cap not in _SUPPORTED_COMPUTE_CAPS:
            cuda_supported = False
        gpus.append({
            "index": index,
            "name": str(device.get("name") or "未知设备"),
            "type": device_type or "unknown",
            "driver": str(device.get("driver") or ""),
            "memory_mb": int(device.get("memory") or 0),
            "compute_cap": compute_cap,
            "cuda_supported": cuda_supported,
        })
    return gpus


def _collect_host_info() -> tuple:
    ram_mb = 0
    cpu = {"name": platform.processor() or "", "cores": 0, "threads": 0}
    try:
        import psutil
        ram_mb = int(psutil.virtual_memory().total // (1024 * 1024))
        cpu = {
            "name": platform.processor() or "未知",
            "cores": psutil.cpu_count(logical=False) or 0,
            "threads": psutil.cpu_count(logical=True) or 0,
        }
    except Exception as error:
        logger.debug(f"[TelaLocator] 读取 CPU/内存信息失败: {error}")
    return ram_mb, cpu
