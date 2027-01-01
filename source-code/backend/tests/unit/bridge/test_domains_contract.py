"""Bridge API 领域与路由契约测试。

验证分层改造后满足以下约束：
1. 每个领域公共方法都在前端入口 `Api` 上暴露，且签名与领域类一致；
2. `Api` 只承担组合根职责：前端入口方法全部来自 routes Mixin 的单行转发
   （仅 `set_window` 为生命周期接线，属显式例外）；
3. 领域方法名在七个领域间不重复（MECE），领域实例均为 `Api` 的私有属性。
"""

import ast
import inspect
from pathlib import Path

from backend.src.bridge.api import Api
from backend.src.bridge.domains.ai_domain import AIDomain
from backend.src.bridge.domains.content_domain import ContentDomain
from backend.src.bridge.domains.environment_domain import EnvironmentDomain
from backend.src.bridge.domains.plugin_domain import PluginMarketDomain
from backend.src.bridge.domains.system_domain import SystemDomain
from backend.src.bridge.domains.tela_domain import TelaDomain
from backend.src.bridge.domains.window_domain import WindowDomain
from backend.src.bridge.routes.ai_routes import AIRoutes
from backend.src.bridge.routes.content_routes import ContentRoutes
from backend.src.bridge.routes.environment_routes import EnvironmentRoutes
from backend.src.bridge.routes.plugin_routes import PluginRoutes
from backend.src.bridge.routes.system_routes import SystemRoutes
from backend.src.bridge.routes.tela_routes import TelaRoutes
from backend.src.bridge.routes.window_routes import WindowRoutes

SRC_DIR = Path(__file__).resolve().parents[3] / "src" / "bridge"
API_PATH = SRC_DIR / "api.py"
ROUTES_DIR = SRC_DIR / "routes"

DOMAIN_ATTRS = {
    AIDomain: "_ai_domain",
    PluginMarketDomain: "_plugin_domain",
    ContentDomain: "_content_domain",
    SystemDomain: "_system_domain",
    TelaDomain: "_tela_domain",
    EnvironmentDomain: "_environment_domain",
    WindowDomain: "_window_domain",
}
ROUTE_CLASSES = {
    AIRoutes: "_ai_domain",
    PluginRoutes: "_plugin_domain",
    ContentRoutes: "_content_domain",
    SystemRoutes: "_system_domain",
    TelaRoutes: "_tela_domain",
    EnvironmentRoutes: "_environment_domain",
    WindowRoutes: "_window_domain",
}
LIFECYCLE_METHODS = {"set_window"}


def _domain_public_methods():
    mapping = {}
    for domain_cls, attr in DOMAIN_ATTRS.items():
        for name in vars(domain_cls):
            if callable(getattr(domain_cls, name)) and not name.startswith("_"):
                assert name not in mapping, f"领域方法名重复（违反 MECE）: {name}"
                mapping[name] = (domain_cls, attr)
    return mapping


def _route_method_nodes_by_class():
    result = {}
    for path in sorted(ROUTES_DIR.glob("*_routes.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                result[node.name] = {
                    item.name: item for item in node.body if isinstance(item, ast.FunctionDef)
                }
    return result


def test_every_domain_method_is_exposed_on_api():
    domain_methods = _domain_public_methods()
    api_public = {
        name for name in dir(Api)
        if not name.startswith("_") and callable(getattr(Api, name))
    }
    assert api_public == set(domain_methods) | LIFECYCLE_METHODS


def test_route_mixin_base_classes_are_inherited():
    for route_cls in ROUTE_CLASSES:
        assert route_cls in Api.__mro__, f"Api 未继承路由 Mixin {route_cls.__name__}"


def test_route_signatures_match_domain_methods():
    for name, (domain_cls, _attr) in _domain_public_methods().items():
        api_sig = inspect.signature(getattr(Api, name))
        domain_sig = inspect.signature(getattr(domain_cls, name))
        assert api_sig == domain_sig, f"{name} 签名不一致: {api_sig} != {domain_sig}"


def test_routes_are_single_line_delegations():
    domain_methods = _domain_public_methods()
    nodes_by_class = _route_method_nodes_by_class()
    seen = set()
    for route_cls, attr in ROUTE_CLASSES.items():
        methods = nodes_by_class.get(route_cls.__name__)
        assert methods, f"未找到路由 Mixin 源码: {route_cls.__name__}"
        for name, fn in methods.items():
            assert name in domain_methods, f"路由 {name} 没有对应的领域方法"
            seen.add(name)
            body = [
                stmt for stmt in fn.body
                if not (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant))
            ]
            assert len(body) == 1, f"{name} 路由方法体应为 1 条语句，实际 {len(body)} 条"
            ret = body[0]
            assert isinstance(ret, ast.Return) and isinstance(ret.value, ast.Call)
            func = ret.value.func
            assert isinstance(func, ast.Attribute) and func.attr == name
            assert isinstance(func.value, ast.Attribute) and func.value.attr == attr
            assert isinstance(func.value.value, ast.Name) and func.value.value.id == "self"
            call_names = [
                arg.id for arg in ret.value.args if isinstance(arg, ast.Name)
            ] + [kw.arg for kw in ret.value.keywords]
            domain_cls = domain_methods[name][0]
            params = [
                p.name for p in inspect.signature(getattr(domain_cls, name)).parameters.values()
                if p.name != "self" and p.kind not in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
            ]
            assert call_names == params, f"{name} 参数透传不一致: {call_names} != {params}"
    assert seen == set(domain_methods), f"存在未路由的领域方法: {set(domain_methods) - seen}"


def test_domain_instances_are_private_attributes():
    tree = ast.parse(API_PATH.read_text(encoding="utf-8"))
    init = next(
        node for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "__init__"
    )
    assigned = {
        target.attr
        for node in ast.walk(init)
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and target.value.id == "self"
    }
    for attr in DOMAIN_ATTRS.values():
        assert attr in assigned, f"__init__ 未初始化 {attr}"
        assert attr.startswith("_"), "领域实例必须是私有属性，避免被 pywebview 暴露为嵌套对象"


def test_routes_forward_to_domain_at_runtime_with_magicmock():
    """用 MagicMock 领域对象运行每个路由方法：只访问领域对象、参数完整透传、返回值透传。"""
    from unittest.mock import MagicMock

    dummy = Api.__new__(Api)
    domain_mocks = {}
    for _domain_cls, attr in DOMAIN_ATTRS.items():
        mock = MagicMock()
        setattr(dummy, attr, mock)
        domain_mocks[attr] = mock

    sentinel = object()
    for name, (domain_cls, attr) in _domain_public_methods().items():
        mock = domain_mocks[attr]
        method_mock = getattr(mock, name)
        method_mock.reset_mock()
        method_mock.return_value = {"sentinel": name}

        sig = inspect.signature(getattr(Api, name))
        args = []
        kwargs = {}
        for param in list(sig.parameters.values())[1:]:
            if param.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD):
                if param.default is inspect.Parameter.empty:
                    args.append(sentinel)
            elif param.kind == inspect.Parameter.KEYWORD_ONLY and param.default is inspect.Parameter.empty:
                kwargs[param.name] = sentinel

        result = getattr(dummy, name)(*args, **kwargs)
        assert result == {"sentinel": name}, f"{name} 未透传领域返回值"
        assert method_mock.call_count == 1, f"{name} 未调用领域方法"
        expected_count = len([
            p for p in inspect.signature(getattr(domain_cls, name)).parameters.values()
            if p.name != "self" and p.kind not in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
        ])
        forwarded = list(method_mock.call_args.args) + list(method_mock.call_args.kwargs)
        assert len(forwarded) == expected_count, f"{name} 转发参数数量不一致"
        assert sentinel in forwarded if args or kwargs else True, f"{name} 必填参数未透传"
