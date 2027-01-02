"""模型站点适配测试。

重点锁住两条安全底线：token 绝不发镜像站、路径穿越必须拒绝。
"""

import sys
from pathlib import Path

import pytest

_BACKEND_DIR = Path(__file__).resolve().parents[4]
_SOURCE_ROOT = _BACKEND_DIR.parent
for _path in (str(_BACKEND_DIR), str(_SOURCE_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from backend.src.core.download.gateway import sites  # noqa: E402


# ------------------------------------------------------------- URL 形态


def test_hf_url_uses_resolve_path():
    url = sites.build_url("huggingface", "owner/repo", "model.gguf")

    assert url == "https://huggingface.co/owner/repo/resolve/main/model.gguf"


def test_hf_mirror_uses_own_base():
    url = sites.build_url("hf-mirror", "owner/repo", "model.gguf")

    assert url.startswith("https://hf-mirror.com/owner/repo/resolve/main/")


def test_modelscope_url_uses_api_endpoint():
    url = sites.build_url("modelscope", "owner/repo", "model.gguf")

    assert url.startswith("https://modelscope.cn/api/v1/models/owner/repo/repo?")
    assert "Revision=main" in url
    assert "FilePath=model.gguf" in url


def test_hf_keeps_slashes_in_nested_path():
    """HF 的路径里 / 是仓库内分隔符，编码掉就下错文件了。"""
    url = sites.build_url("huggingface", "owner/repo", "sub/dir/model.gguf")

    assert url.endswith("/resolve/main/sub/dir/model.gguf")


def test_modelscope_encodes_slashes_in_file_path():
    """ModelScope 的 FilePath 是查询参数值，/ 必须编码。"""
    url = sites.build_url("modelscope", "owner/repo", "sub/dir/model.gguf")

    assert "FilePath=sub%2Fdir%2Fmodel.gguf" in url


def test_custom_revision_is_used():
    url = sites.build_url("huggingface", "owner/repo", "m.gguf", revision="v1.2")

    assert "/resolve/v1.2/" in url


def test_non_ascii_path_is_encoded():
    url = sites.build_url("huggingface", "owner/repo", "模型.gguf")

    assert "%E6%A8%A1%E5%9E%8B.gguf" in url
    assert "模型" not in url, "非 ASCII 必须编码，不能原样拼进 URL"


def test_unknown_site_raises():
    with pytest.raises(ValueError, match="未知站点"):
        sites.build_url("not-a-site", "owner/repo", "m.gguf")


# ------------------------------------------------------------- 路径穿越


@pytest.mark.parametrize("bad", ["../etc/passwd", "a/../../b", "..", "a/.."])
def test_path_traversal_rejected(bad):
    with pytest.raises(ValueError, match="非法路径段"):
        sites.build_url("huggingface", "owner/repo", bad)


@pytest.mark.parametrize("bad", ["../other", "a/../b", "..\\win"])
def test_repo_traversal_rejected(bad):
    with pytest.raises(ValueError, match="非法路径段"):
        sites.build_url("huggingface", bad, "m.gguf")


def test_backslash_traversal_rejected():
    """Windows 上 \\ 也是路径分隔符，不能只防 /。"""
    with pytest.raises(ValueError, match="非法路径段"):
        sites.build_url("huggingface", "owner/repo", "..\\..\\secret")


def test_empty_path_rejected():
    with pytest.raises(ValueError, match="不能为空"):
        sites.build_url("huggingface", "owner/repo", "  ")


# ------------------------------------------------------------- 凭据边界


def test_token_only_sent_to_official_sites():
    sources = sites.build_sources(
        "owner/repo", "m.gguf",
        site_keys=["hf-mirror", "huggingface", "modelscope"],
        tokens={"hf": "hf-secret", "ms": "ms-secret"},
    )

    by_label = {item.label: item for item in sources}
    assert "Authorization" not in by_label["HF 镜像"].headers, "镜像站绝不能拿到 token"
    assert by_label["HuggingFace 官方"].headers["Authorization"] == "Bearer hf-secret"
    assert by_label["ModelScope"].headers["Authorization"] == "Bearer ms-secret"


def test_no_token_means_no_auth_header():
    sources = sites.build_sources("owner/repo", "m.gguf", site_keys=["huggingface"])

    assert sources[0].headers == {}


def test_blank_token_is_ignored():
    sources = sites.build_sources(
        "owner/repo", "m.gguf", site_keys=["huggingface"], tokens={"hf": "   "}
    )

    assert "Authorization" not in sources[0].headers


def test_official_hosts_lists_only_official():
    hosts = sites.official_hosts()

    assert "huggingface.co" in hosts
    assert "modelscope.cn" in hosts
    assert "hf-mirror.com" not in hosts, "镜像站不是官方域"


def test_build_sources_preserves_requested_order():
    sources = sites.build_sources(
        "owner/repo", "m.gguf", site_keys=["modelscope", "hf-mirror"]
    )

    assert [item.label for item in sources] == ["ModelScope", "HF 镜像"]


def test_build_sources_skips_unknown_site():
    sources = sites.build_sources(
        "owner/repo", "m.gguf", site_keys=["hf-mirror", "bogus"]
    )

    assert [item.label for item in sources] == ["HF 镜像"]


def test_build_sources_raises_when_all_unknown():
    with pytest.raises(ValueError, match="没有可用站点"):
        sites.build_sources("owner/repo", "m.gguf", site_keys=["bogus"])


def test_default_order_prefers_domestic_mirror():
    sources = sites.build_sources("owner/repo", "m.gguf")

    assert sources[0].label == "HF 镜像", "国内直连优先，官方兜底"


def test_site_spec_host_extraction():
    assert sites.SITES["huggingface"].host == "huggingface.co"
    assert sites.SITES["hf-mirror"].host == "hf-mirror.com"
