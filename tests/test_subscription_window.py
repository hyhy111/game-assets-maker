import sys


def test_macos_subscription_window_uses_pywebview_child_window_dispatch(monkeypatch):
    from backend.main import API

    api = API()
    created = []

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(api, "_create_subscription_window", lambda url: created.append(url) or True)

    url = "https://example.com/subscription#token=test"
    assert api.open_subscription_window(url) is True
    assert created == [url]


def test_subscription_window_reports_cancelled_creation(monkeypatch):
    from backend import main

    api = main.API()
    monkeypatch.setattr(main.webview, "create_window", lambda *_args, **_kwargs: None)

    assert api.open_subscription_window("https://example.com/subscription") is False


class _LoadedEvent:
    def __init__(self) -> None:
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self


class _SubscriptionWindow:
    def __init__(self) -> None:
        self.destroyed = 0
        self.scripts = []
        self.events = type(
            "Events", (), {"loaded": _LoadedEvent(), "shown": _LoadedEvent(), "closed": _LoadedEvent()}
        )()

    def destroy(self) -> None:
        self.destroyed += 1

    def evaluate_js(self, script: str) -> None:
        self.scripts.append(script)


def test_each_subscription_window_closes_itself(monkeypatch):
    from backend import main

    windows = [_SubscriptionWindow(), _SubscriptionWindow()]
    bridges = []

    def create_window(*_args, **kwargs):
        bridges.append(kwargs["js_api"])
        return windows[len(bridges) - 1]

    monkeypatch.setattr(main.webview, "create_window", create_window)
    api = main.API()

    assert api.open_subscription_window("https://example.com/first") is True
    assert api.open_subscription_window("https://example.com/second") is True
    assert bridges[0] is not bridges[1]

    assert bridges[0].close_subscription_window() is True
    assert windows[0].destroyed == 1
    assert windows[1].destroyed == 0


def test_subscription_window_injects_visible_close_button(monkeypatch):
    from backend import main

    window = _SubscriptionWindow()
    monkeypatch.setattr(main.webview, "create_window", lambda *_args, **_kwargs: window)

    assert main.API().open_subscription_window("https://example.com/subscription") is True
    assert len(window.events.loaded.handlers) == 1

    window.events.loaded.handlers[0]()

    assert len(window.scripts) == 1
    assert "gam-subscription-close" in window.scripts[0]
    assert "close_subscription_window" in window.scripts[0]


def test_subscription_window_hides_titlebar_text_when_shown(monkeypatch):
    from backend import main

    window = _SubscriptionWindow()
    monkeypatch.setattr(main.webview, "create_window", lambda *_args, **_kwargs: window)

    scheduled = []
    monkeypatch.setattr(main, "schedule_macos_window_controls", lambda w: scheduled.append(w))

    assert main.API().open_subscription_window("https://example.com/subscription") is True
    assert len(window.events.shown.handlers) == 1

    window.events.shown.handlers[0]()

    assert scheduled == [window]


def test_only_us_checkout_uses_system_browser(monkeypatch):
    from backend import main

    api = main.API()
    opened = []
    monkeypatch.setattr(main.webbrowser, "open_new_tab", lambda url: opened.append(url) or True)
    us = "https://us.forfunerai.com/subscription/index.html?lang=en&desktop=1"
    pay = "https://pancake.waffo.ai/shop/checkout/cs_1#token=waffo.test"
    bridges = []
    for platform in ("win32", "darwin"):
        monkeypatch.setattr(sys, "platform", platform)
        for url in (us.replace("us.", "cn."), us.replace("ai.com/", "ai.com.example.org/"), us):
            window = _SubscriptionWindow()
            window.get_current_url = lambda url=url: url

            def create(*args, window=window, **kwargs):
                bridges.append(kwargs["js_api"])
                return window

            monkeypatch.setattr(main.webview, "create_window", create)
            assert api.open_subscription_window(url + "#token=app-secret")
            bridge = bridges[-1]
            if url != us:
                assert not hasattr(bridge, "open_waffo_checkout")
                continue
            for bad in (
                us,
                pay.replace("https:", "http:"),
                pay.replace(".ai/", ".ai.evil/"),
                pay.replace(".ai/", ".ai@evil/"),
                pay + "&token=app-secret",
                pay + "\\n",
                pay.replace("pancake", "cashier"),
                None,
            ):
                assert not bridge.open_waffo_checkout(bad)
            assert bridge.open_waffo_checkout(pay)
            window.get_current_url = lambda: "https://other.example/"
            assert not bridge.open_waffo_checkout(pay)
    assert opened == [pay, pay]


def test_session_change_retires_only_us_windows_even_if_native_close_fails(monkeypatch):
    from backend import main

    api = main.API()
    opened = []
    windows = []
    us = "https://us.forfunerai.com/subscription/index.html?desktop=1"
    pay = "https://pancake.waffo.ai/shop/checkout/cs_1#token=test"
    monkeypatch.setattr(main.webbrowser, "open_new_tab", lambda url: opened.append(url) or True)

    def create(_title, url, **kwargs):
        window = _SubscriptionWindow()
        window.get_current_url = lambda: url
        windows.append((window, kwargs["js_api"]))
        return window

    def failed_close():
        raise OSError("already closing")

    monkeypatch.setattr(main.webview, "create_window", create)
    for url in (us, us, us.replace("us.", "cn.")):
        assert api.open_subscription_window(url)
    windows[0][0].destroy = failed_close
    assert api.invalidate_us_subscription_windows()
    assert api.invalidate_us_subscription_windows()
    assert windows[1][0].destroyed == 1
    assert windows[2][0].destroyed == 0
    for _, bridge in windows[:2]:
        assert not bridge.open_waffo_checkout(pay)
    assert not opened
    assert api.open_subscription_window(us)
    assert windows[-1][1].open_waffo_checkout(pay)
    assert opened == [pay]


def test_session_change_during_window_creation_rejects_late_checkout(monkeypatch):
    from backend import main

    api = main.API()
    window = _SubscriptionWindow()
    us = "https://us.forfunerai.com/subscription/index.html?desktop=1"

    def create(*args, **kwargs):
        api.invalidate_us_subscription_windows()
        return window

    monkeypatch.setattr(main.webview, "create_window", create)
    assert not api.open_subscription_window(us)
    assert window.destroyed == 1


def test_checkout_open_failure_is_safe(monkeypatch):
    from backend import main

    bridge = main.USSubscriptionWindowBridge()
    window = _SubscriptionWindow()
    window.get_current_url = lambda: "https://us.forfunerai.com/subscription/index.html"
    bridge._set_window(window)

    def fail(url):
        raise OSError(url)

    monkeypatch.setattr(main.webbrowser, "open_new_tab", fail)
    assert not bridge.open_waffo_checkout("https://pancake.waffo.ai/checkout/cs_1#token=test")
