"""Windows system tray icon using Infi.Processing or ctypes.
Falls back gracefully if not available.
"""


def setup_win32_tray(app):
    """Set up Windows system tray icon.
    Requires pystray package (pip install pystray).
    """
    try:
        import pystray
        from PIL import Image, ImageDraw

        def create_image():
            img = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            draw.rectangle([2, 4, 13, 12], fill=(0, 180, 0))
            draw.rectangle([5, 6, 10, 10], fill=(255, 255, 255))
            return img

        def on_show(icon, item):
            app.root.deiconify()

        def on_disconnect(icon, item):
            app._on_disconnect()

        def on_connect(icon, item):
            app._on_connect()

        def on_quit(icon, item):
            icon.stop()
            app._quit()

        menu = (
            pystray.MenuItem("显示窗口", on_show),
            pystray.MenuItem("断开电池", on_disconnect),
            pystray.MenuItem("接通电池", on_connect),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出", on_quit),
        )

        icon = pystray.Icon(APP_NAME_EN, create_image(),
                            app.APP_NAME if hasattr(app, 'APP_NAME') else "Battery Guardian",
                            menu)

        import threading
        t = threading.Thread(target=icon.run, daemon=True)
        t.start()
    except ImportError:
        pass
