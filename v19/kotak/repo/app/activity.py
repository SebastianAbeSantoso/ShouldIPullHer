from contextvars import ContextVar
from pathlib import Path
from sys import _getframe

case = ContextVar("case", default="")
listener = ContextVar("activity", default=None)


def emit(stage, message):
    notify = listener.get()
    if notify:
        frame = _getframe(1)
        path = Path(frame.f_code.co_filename)
        notify(
            stage,
            case.get() + message,
            f"{path.parent.name}/{path.name}",
            frame.f_code.co_qualname,
            frame.f_lineno,
        )
