"""业务 ID 保留表前缀和日期，随机后缀无需跨进程协调。"""
from datetime import datetime
from typing import Optional
from uuid import uuid4


class IDGenerator:
    @staticmethod
    def generate(table_prefix: str, date: Optional[datetime] = None) -> str:
        return f"{table_prefix}-{date or datetime.now():%Y%m%d}-{uuid4().hex}"

    @staticmethod
    def reset(table_prefix: str = None, date: Optional[datetime] = None):
        """兼容旧脚本。UUID 没有可重置的进程内计数器。"""


# 表前缀常量
TABLE_PREFIXES = {
    "信源配置": "SRC",
    "热帖库": "TREND",
    "选题库": "TOPIC",
    "内容资产库": "ASSET",
    "数据库": "DATA",
    "KOC人设": "KOC",
    "Agent花名册": "EMP",
    "Agent协作日志": "LOG",
}


def generate_id(table_name: str, date: Optional[datetime] = None) -> str:
    """
    根据表名生成业务ID

    Args:
        table_name: 中文表名，如 "信源配置", "热帖库" 等
        date: 日期，默认为当前时间

    Returns:
        业务ID字符串

    Raises:
        ValueError: 表名不存在时抛出
    """
    prefix = TABLE_PREFIXES.get(table_name)
    if not prefix:
        raise ValueError(f"未知的表名: {table_name}，支持的表名: {list(TABLE_PREFIXES.keys())}")

    return IDGenerator.generate(prefix, date)
