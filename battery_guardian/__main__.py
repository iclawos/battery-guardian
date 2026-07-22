"""电池守护大师 - cross-platform entry point."""
import sys
import os
import signal


def run_gtk():
    from .main import run as gtk_run
    gtk_run()


def run_tk():
    from .app import run as tk_run
    tk_run()


def run():
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    if sys.platform == "linux":
        try:
            import gi
            gi.require_version("Gtk", "3.0")
            from gi.repository import Gtk
            run_gtk()
            return
        except (ImportError, ValueError):
            pass
    try:
        run_tk()
    except ImportError:
        print("Error: tkinter not available. Install python3-tk on Linux "
              "or use a Python with Tcl/Tk support on your platform.",
              file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    run()
