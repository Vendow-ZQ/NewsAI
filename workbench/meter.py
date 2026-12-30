"""Per-stage wall time and provider-reported chat usage."""

from contextvars import ContextVar
from functools import wraps
from time import monotonic
import os, re
from datetime import datetime

_current = ContextVar("chat_usage", default=None)


_sink = ContextVar("trace_sink", default=None)


def bind(callback):
    _sink.set(callback)


def clean(value):
    if isinstance(value, dict):
        return {
            k: clean(v)
            for k, v in value.items()
            if not re.search(
                "reasoning|thinking|api_key|password|authorization|secret|cookie",
                str(k),
                re.I,
            )
        }
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if not isinstance(value, str):
        return value
    for k, v in os.environ.items():
        if len(v) >= 6 and re.search(r"KEY|TOKEN|SECRET|PASSWORD", k, re.I):
            value = value.replace(v, "***")
    value = re.sub(
        r"(?i)(bearer +|(?:api[_-]?key|token|password|secret)\s*[:=]\s*)[^\s&]+",
        r"\1***",
        value,
    )
    return re.sub(r"(https?://[^?\s]+)\?[^\s]+", r"\1", value)


def trace(action, **data):
    sink = _sink.get()
    if sink:
        sink(
            dict(
                time=datetime.now().isoformat(timespec="milliseconds"),
                action=action,
                data=clean(data),
            )
        )


def measured(fn):
    @wraps(fn)
    def run(*args, **kwargs):
        prior = _sink.set(None)
        token = _current.set(dict(start=monotonic(), calls=0, reported=0))
        try:
            return fn(*args, **kwargs)
        except Exception as exc:
            trace("步骤中断", result=type(exc).__name__)
            exc.stage_metrics = snapshot()
            raise
        finally:
            _current.reset(token)
            _sink.reset(prior)

    return run


def request():
    state = _current.get()
    if state is not None:
        state["calls"] += 1


def record(usage):
    state = _current.get()
    if state is None or not isinstance(usage, dict):
        return

    def count(*names):
        for name in names:
            value = usage.get(name)
            if type(value) is int and value >= 0:
                return value

    inp = count("prompt_tokens", "input_tokens")
    out = count("completion_tokens", "output_tokens")
    total = count("total_tokens")
    if total is None and inp is not None and out is not None:
        total = inp + out
    if total is None:
        return
    for key, value in (("input", inp), ("output", out), ("total", total)):
        if value is not None:
            state[key] = state.get(key, 0) + value
    state["reported"] += 1


def snapshot():
    data = _current.get().copy()
    data["ms"] = max(1, round((monotonic() - data.pop("start")) * 1000))
    return data
