"""不依赖 MoviePilot 宿主的测试模块加载辅助。"""

from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
PLUGIN_DIR = REPO_ROOT / "plugins.v3" / "mediaopenlistbridge"


def load_pure_package(name: str = "mediaopenlistbridge_under_test"):
    """加载不执行插件入口的合成包，用于测试纯逻辑和传输模块。"""
    if name in sys.modules:
        return sys.modules[name]
    package = types.ModuleType(name)
    package.__path__ = [str(PLUGIN_DIR)]
    package.__package__ = name
    sys.modules[name] = package
    return package


def import_pure(module_name: str):
    """导入插件目录下的纯逻辑子模块。"""
    package_name = "mediaopenlistbridge_under_test"
    load_pure_package(package_name)
    return importlib.import_module(f"{package_name}.{module_name}")
