from types import SimpleNamespace
import signal

import app


def test_macos_exit_closes_only_app_tab_when_chrome_was_open(monkeypatch):
    calls = []
    monkeypatch.setattr(app, "_browser_quit_requested", False)
    monkeypatch.setattr(app, "_chrome_was_running", True)
    monkeypatch.setattr(app, "_browser_url", "http://127.0.0.1:7860/")
    monkeypatch.setattr(app.sys, "platform", "darwin")
    monkeypatch.setattr(
        app.subprocess,
        "run",
        lambda *args, **kwargs: calls.append((args, kwargs)) or SimpleNamespace(returncode=0, stderr=""),
    )

    app._quit_browser_on_exit()

    args, kwargs = calls[0]
    assert args[0] == ["osascript", "-e", args[0][2]]
    assert 'URL of t) is "http://127.0.0.1:7860/"' in args[0][2]
    assert "close t" in args[0][2]
    assert kwargs == {"check": False, "capture_output": True, "text": True, "timeout": 5}


def test_macos_exit_quits_chrome_if_app_started_it(monkeypatch):
    calls = []
    monkeypatch.setattr(app, "_browser_quit_requested", False)
    monkeypatch.setattr(app, "_chrome_was_running", False)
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
