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
