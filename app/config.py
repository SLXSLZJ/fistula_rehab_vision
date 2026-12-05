"""配置加载：读取 default_config.yaml。"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import yaml


def load_config(path: str) -> Dict[str, Any]:
    """加载 YAML 配置；文件不存在时抛出异常（由调用方提示）。"""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"配置文件不存在：{p}")
    with p.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data or {}


def default_config_path() -> Path:
    """默认配置文件路径：项目根目录 config/default_config.yaml。"""
    here = Path(__file__).resolve().parent
    return here.parent / "config" / "default_config.yaml"
