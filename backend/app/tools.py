"""工具（Function Calling）的定义与执行。

模型只能"请求"调用工具，真正执行的是这里。
参数格式遵循 OpenAI 兼容的 function calling 规范。
"""

from datetime import datetime

# 传给模型的工具清单（JSON Schema）
TOOL_SPECS = [
    {
        "type": "function",
        "function": {
            "name": "get_current_time",
            "description": (
                "获取当前的日期和时间（精确到秒，含星期）。"
                "当用户问'现在几点''今天几号''今天星期几'时使用。"
            ),
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
]


def execute_tool(name: str, arguments: dict) -> str:
    """执行一个工具，返回给模型看的文本结果。"""
    if name == "get_current_time":
        now = datetime.now()
        weekdays = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
        return f"{now:%Y-%m-%d %H:%M:%S} {weekdays[now.weekday()]}"

    return f"未知工具：{name}"
