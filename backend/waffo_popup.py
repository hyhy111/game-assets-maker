"""Keep Google Pay popups attached to their Windows Waffo checkout."""

import logging
from urllib.parse import urlsplit

log = logging.getLogger(__name__)


def _trusted(url, host):
    try:
        parts = urlsplit(url)
        return parts.scheme == "https" and parts.netloc.lower() == host
    except ValueError:
        return False


def is_us_subscription(url):
    return _trusted(url, "us.forfunerai.com") and urlsplit(url).path == "/subscription/index.html"


def _is_payment_popup(source, target):
    return (
        _trusted(source, "cashier.waffo.com")
        and _trusted(target, "pay.google.com")
        and urlsplit(target).path in ("/gp/p/loading", "/gp/p/ui/pay")
    )


def attach_payment_popups(window):
    """Called from pywebview's loaded worker on each navigation."""
    from System import Action

    form = window.native

    def install():
        browser = form.browser
        if getattr(browser, "_payment_popup_installed", False):
            return
        core = browser.webview.CoreWebView2
        original = browser.on_new_window_request

        def handle(sender, args):
            frame = getattr(args, "OriginalSourceFrameInfo", None)
            source = frame.Source if frame else sender.Source
            if not _is_payment_popup(source, args.Uri):
                original(sender, args)
                return
            # Never replay the Google Pay URL in a different browser.
            args.Handled = True
            try:
                _open_child(form, sender, args)
            except Exception:
                log.warning("Could not create Google Pay window")

        core.NewWindowRequested += handle
        try:
            core.NewWindowRequested -= original
        except Exception:
            core.NewWindowRequested -= handle
            raise
        browser._payment_popup_installed = True

    if not form.IsDisposed:
        form.Invoke(Action(install))


def _popup_bounds(area):
    width = min(1200, area.Width)
    height = min(900, area.Height)
    left = area.Left + (area.Width - width) // 2
    top = area.Top + (area.Height - height) // 2
    return left, top, width, height


def _open_child(owner, parent, request):
    # A fresh, unnavigated WebView in the same environment preserves the
    # WindowProxy returned to the opener. Do not expose the desktop JS API.
    from Microsoft.Web.WebView2.WinForms import WebView2
    from System import Action
    from System.Windows.Forms import DockStyle, Form, FormStartPosition, Screen

    child = Form()
    child.Text = "Google Pay"
    child.StartPosition = FormStartPosition.Manual
    child.SetBounds(*_popup_bounds(Screen.FromControl(owner).WorkingArea))
    view = WebView2()
    view.Dock = DockStyle.Fill
    child.Controls.Add(view)
    pending = request.GetDeferral()

    def finish(*_):
        nonlocal pending
        if pending is not None:
            current, pending = pending, None
            current.Complete()

    def close(*_):
        if not child.IsDisposed:
            child.BeginInvoke(Action(child.Close))

    def guard(_, event):
        if not any(_trusted(event.Uri, host) for host in ("pay.google.com", "accounts.google.com")):
            event.Cancel = True

    def block_popup(_, event):
        event.Handled = True

    def ready(_, result):
        if pending is None:
            return
        try:
            if not result.IsSuccess:
                close()
                return
            core = view.CoreWebView2
            core.NavigationStarting += guard
            core.NewWindowRequested += block_popup
            core.WindowCloseRequested += close
            request.NewWindow = core
        except Exception:
            log.warning("Could not bind Google Pay window")
            close()
        finally:
            finish()

    try:
        child.FormClosed += finish
        view.CoreWebView2InitializationCompleted += ready
        child.Show(owner)
        view.EnsureCoreWebView2Async(parent.Environment)
    except Exception:
        finish()
        child.Dispose()
        raise
