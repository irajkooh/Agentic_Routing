from types import SimpleNamespace
import signal

import app


def test_macos_exit_quits_google_chrome(monkeypatch):
    calls = []
    monkeypatch.setattr(app, "_browser_quit_requested", False)
    monkeypatch.setattr(app.sys, "platform", "darwin")
    monkeypatch.setattr(
        app.subprocess,
        "run",
        lambda *args, **kwargs: calls.append((args, kwargs)) or SimpleNamespace(returncode=0, stderr=""),
    )

    app._quit_browser_on_exit()

    assert calls == [(
        (["pkill", "-x", "Google Chrome"],),
        {"check": False, "capture_output": True, "text": True, "timeout": 5},
    )]


def test_non_macos_exit_does_not_call_browser_control(monkeypatch):
    monkeypatch.setattr(app, "_browser_quit_requested", False)
    monkeypatch.setattr(app.sys, "platform", "linux")
    monkeypatch.setattr(app.subprocess, "run", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError()))

    app._quit_browser_on_exit()


def test_interrupt_requests_browser_shutdown(monkeypatch):
    calls = []
    monkeypatch.setattr(app, "_quit_browser_on_exit", lambda: calls.append(True))

    try:
        app._handle_interrupt(signal.SIGINT, None)
    except KeyboardInterrupt:
        pass
    else:
        raise AssertionError("Ctrl+C handler must interrupt the app")

    assert calls == [True]
