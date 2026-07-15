### Task 2: 自定义异常体系

**Files:**
- Create: `codemate/core/exceptions.py`
- Test: `tests/test_exceptions.py`

**Interfaces:**
- Produces: `CodeMateError`, `ModelError(retryable)`, `ToolError`, `PathTraversalError`, `ConfigError`

Complete code for `codemate/core/exceptions.py`:

```python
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
```

Complete code for `tests/test_exceptions.py`:

```python
"""测试异常体系的构造和属性"""

import pytest
from codemate.core.exceptions import (
    CodeMateError, ModelError, ToolError, PathTraversalError, ConfigError,
)


def test_code_mate_error_is_standard_exception():
    assert issubclass(CodeMateError, Exception)


def test_model_error_default_retryable():
    e = ModelError("API timeout")
    assert e.retryable is True
    assert str(e) == "API timeout"


def test_model_error_non_retryable():
    e = ModelError("Invalid API key", retryable=False)
    assert e.retryable is False


def test_all_exceptions_inherit_from_base():
    assert issubclass(ModelError, CodeMateError)
    assert issubclass(ToolError, CodeMateError)
    assert issubclass(PathTraversalError, CodeMateError)
    assert issubclass(ConfigError, CodeMateError)


def test_exceptions_can_be_caught():
    with pytest.raises(PathTraversalError):
        raise PathTraversalError("../secret is forbidden")


def test_config_error_with_message():
    e = ConfigError("Missing DEEPSEEK_API_KEY")
    assert "DEEPSEEK_API_KEY" in str(e)
```

Steps:
1. Write `codemate/core/exceptions.py` with the code above
2. Write `tests/test_exceptions.py` with the code above
3. Run `pytest tests/test_exceptions.py -v` (Expected: 6 PASS)
4. Commit: `git add codemate/core/exceptions.py tests/test_exceptions.py` then `git commit -m "feat(core): add exception hierarchy (CodeMateError, ModelError, ToolError)"`
