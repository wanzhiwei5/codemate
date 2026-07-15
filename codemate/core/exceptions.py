"""CodeMate 异常体系"""

from __future__ import annotations


class CodeMateError(Exception):
    """所有 CodeMate 异常的基类"""
    pass


class ModelError(CodeMateError):
    """LLM 模型调用失败"""
    def __init__(self, message: str, retryable: bool = True) -> None:
        super().__init__(message)
        self.retryable = retryable


class ToolError(CodeMateError):
    """工具执行异常"""
    pass


class PathTraversalError(CodeMateError):
    """路径穿越 / 越界访问"""
    pass


class ConfigError(CodeMateError):
    """配置错误"""
    pass
