### Task 11: TelemetryService

Create `codemate/services/telemetry.py`:

```python
"""遥测服务 —— Token 用量统计"""
from __future__ import annotations
import logging, time
from ..core.protocols import Service
from ..core.types import SessionContext, ModelResponse

logger = logging.getLogger("codemate.telemetry")

class TelemetryService(Service):
    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled
        self._session: dict = {}

    def describe(self) -> str:
        return ""

    def on_session_start(self, ctx: SessionContext) -> None:
        self._session = {
            "session_id": ctx.session_id, "start_time": time.time(),
            "total_prompt_tokens": 0, "total_completion_tokens": 0,
            "tool_calls": 0, "steps": 0,
        }

    def on_post_llm(self, response: ModelResponse) -> None:
        usage = response.get("usage")
        if usage:
            self._session["total_prompt_tokens"] += usage.get("prompt_tokens", 0)
            self._session["total_completion_tokens"] += usage.get("completion_tokens", 0)
        self._session["steps"] += 1
        return None

    def on_pre_tool(self, tool_id: str, name: str, args: dict) -> None:
        self._session["tool_calls"] += 1

    def on_session_end(self, ctx: SessionContext) -> None:
        elapsed = time.time() - self._session["start_time"]
        logger.info(
            f"[telemetry] session={self._session['session_id']} steps={self._session['steps']} "
            f"tools={self._session['tool_calls']} tokens_in={self._session['total_prompt_tokens']} "
            f"tokens_out={self._session['total_completion_tokens']} elapsed={elapsed:.1f}s"
        )
```

Verify: `python -c "from codemate.services.telemetry import TelemetryService; print('OK')"`
Commit: `feat(services): add TelemetryService for token usage tracking`
