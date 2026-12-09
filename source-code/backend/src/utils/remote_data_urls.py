"""远程数据源 URL 统一出口。

这三个 JSON 由仓库的 GitHub Action 定期生成并提交到仓库根目录，运行时通过
GitHub raw 分发（本地不读取，只有随包的小体积兜底模板在 ``resource/config/``）。

集中在这里的原因：此前 ``node_mapper.py`` 与 ``marketplace/constants.py`` 各自
硬编码了同一份 ``comfyui_api_nodes.json`` 地址，改域名或换分支时必然漏改一处。

注意：URL 指向 ``main`` 分支意味着数据内容与代码版本无法对应 —— 回滚代码不会
回滚数据。后续应改为独立数据分支或 Release 资产并带版本号，改动只需动本文件。
"""

GITHUB_RAW_BASE = "https://raw.githubusercontent.com/qiqStrong/Comfyui-Box/main"

# ComfyUI 节点库（约 11MB，由 fetch_nodes.py 生成）
COMFYUI_API_NODES_URL = f"{GITHUB_RAW_BASE}/comfyui_api_nodes.json"

# ComfyUI 版本更新日志（由 fetch_releases.py 生成）
COMFYUI_RELEASES_URL = f"{GITHUB_RAW_BASE}/comfyui_releases.json"

# PyTorch 版本与 CUDA 版本映射表（由 update_mapping.py 生成）
PYTORCH_MAPPING_URL = f"{GITHUB_RAW_BASE}/pytorch_mapping.json"

__all__ = [
    "GITHUB_RAW_BASE",
    "COMFYUI_API_NODES_URL",
    "COMFYUI_RELEASES_URL",
    "PYTORCH_MAPPING_URL",
]
