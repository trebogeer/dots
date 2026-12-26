#!/usr/bin/env python3
"""XEmbed tray launcher icons for tastytrade and thinkorswim.

Shows real app icons in the i3bar system tray (next to nm-applet).
Left-click focuses the app if it is open, or launches it otherwise;
right-click shows a small menu.
"""

import ctypes
import json
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gtk, GdkPixbuf

import os
import signal
import subprocess
import sys
import time

HOME = os.path.expanduser("~")
PIDFILE = os.path.join(HOME, ".cache/i3-tray-apps.pid")

APPS = [
    {
        "name": "tastytrade",
        "icon": os.path.join(HOME, ".local/share/icons/hicolor/512x512/apps/tastytrade.png"),
        "cmd": [os.path.join(HOME, ".local/bin/tastytrade")],
        "wm_class": "(?i)tastytrade",
    },
    {
        "name": "thinkorswim",
        "icon": os.path.join(HOME, "thinkorswim/.install4j/thinkorswim.png"),
        "cmd": [os.path.join(HOME, "thinkorswim/thinkorswim")],
        "wm_class": "(?i)thinkorswim",
    },
    {
        "name": "intellij-idea",
        "icon": os.path.join(HOME, ".local/share/JetBrains/Toolbox/apps/intellij-idea/bin/idea.png"),
        "cmd": [os.path.join(HOME, ".local/bin/idea")],
        "wm_class": "(?i)jetbrains-idea",
    },
]


def env():
    e = os.environ.copy()
    e.setdefault("DISPLAY", ":0")
    return e


def is_running(app):
    r = subprocess.run(
        ["i3-msg", f'[class="{app["wm_class"]}"] focus'],
        env=env(), capture_output=True, text=True,
    )
    try:
        return bool(json.loads(r.stdout.strip())[0].get("success", False))
    except (ValueError, IndexError, KeyError):
        return False


def launch_or_focus(app):
    if not is_running(app):
        cmd = app["cmd"]
        exe = cmd[0]
        if not os.path.exists(exe):
            print(f"tray-apps: not launching {app['name']}: command not found: {exe}", file=sys.stderr)
            return
        try:
            subprocess.Popen(cmd, env=env(), start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            print(f"tray-apps: failed to launch {app['name']}: {e}", file=sys.stderr)


def make_icon(app):
    icon_path = app["icon"]
    if not os.path.exists(icon_path):
        print(f"tray-apps: skipping {app['name']}: icon not found: {icon_path}", file=sys.stderr)
        return None
    try:
        pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_size(icon_path, 24, 24)
    except Exception as e:
        print(f"tray-apps: skipping {app['name']}: could not load icon: {e}", file=sys.stderr)
        return None

    icon = Gtk.StatusIcon()
    icon.set_from_pixbuf(pixbuf)
    icon.set_tooltip_text(f"{app['name']} — click to launch/focus")
    icon.connect("activate", lambda _i, a=app: launch_or_focus(a))

    menu = Gtk.Menu()
    item = Gtk.MenuItem(label=f"Launch / Focus {app['name']}")
    item.connect("activate", lambda _m, a=app: launch_or_focus(a))
    menu.append(item)
    menu.show_all()
    icon.connect("popup-menu",
                 lambda _i, button, activate_time, m=menu: m.popup(
                     None, None, None, None, button, activate_time))
    icon.set_visible(True)
    return icon


def kill_previous():
    try:
        old = int(open(PIDFILE).read().strip())
        if old != os.getpid():
            os.kill(old, signal.SIGTERM)
    except (OSError, ValueError):
        pass
    with open(PIDFILE, "w") as f:
        f.write(str(os.getpid()))


class _XClientMessageEvent(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
        ("display", ctypes.c_void_p), ("window", ctypes.c_ulong),
        ("message_type", ctypes.c_ulong), ("format", ctypes.c_int),
        ("data", ctypes.c_long * 5),
    ]


def redock_orphan_icons():
    """Re-dock status-icon windows (e.g. Chrome's) left behind by an i3bar restart."""
    x = ctypes.CDLL("libX11.so.6")
    x.XOpenDisplay.restype = ctypes.c_void_p
    x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    x.XInternAtom.restype = ctypes.c_ulong
    x.XGetSelectionOwner.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    x.XGetSelectionOwner.restype = ctypes.c_ulong
    x.XGetWindowProperty.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_long, ctypes.c_long,
        ctypes.c_int, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.POINTER(ctypes.c_ubyte)),
    ]
    x.XQueryTree.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.POINTER(ctypes.c_ulong)),
        ctypes.POINTER(ctypes.c_uint),
    ]
    x.XSendEvent.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long, ctypes.c_void_p]
    x.XFlush.argtypes = [ctypes.c_void_p]
    x.XFree.argtypes = [ctypes.c_void_p]
    x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
    x.XDefaultRootWindow.restype = ctypes.c_ulong

    d = x.XOpenDisplay(None)
    if not d:
        return
    owner = x.XGetSelectionOwner(d, x.XInternAtom(d, b"_NET_SYSTEM_TRAY_S0", 0))
    opcode = x.XInternAtom(d, b"_NET_SYSTEM_TRAY_OPCODE", 0)
    role_atom = x.XInternAtom(d, b"WM_WINDOW_ROLE", 0)
    if not owner:
        return

    root = ctypes.c_ulong()
    parent = ctypes.c_ulong()
    children = ctypes.POINTER(ctypes.c_ulong)()
    count = ctypes.c_uint()
    if not x.XQueryTree(d, x.XDefaultRootWindow(d), ctypes.byref(root), ctypes.byref(parent),
                        ctypes.byref(children), ctypes.byref(count)):
        return

    for i in range(count.value):
        win = children[i]
        actual_type = ctypes.c_ulong()
        actual_format = ctypes.c_int()
        nitems = ctypes.c_ulong()
        bytes_after = ctypes.c_ulong()
        prop = ctypes.POINTER(ctypes.c_ubyte)()
        ret = x.XGetWindowProperty(d, win, role_atom, 0, 64, 0, 0,
                                   ctypes.byref(actual_type), ctypes.byref(actual_format),
                                   ctypes.byref(nitems), ctypes.byref(bytes_after),
                                   ctypes.byref(prop))
        if ret == 0 and actual_type.value == 31 and nitems.value > 0:
            role = bytes(prop[0:nitems.value]).decode("utf-8", "replace").rstrip("\x00")
            if role == "status-icon":
                ev = _XClientMessageEvent(
                    type=33, serial=0, send_event=0, display=d, window=owner,
                    message_type=opcode, format=32,
                    data=(ctypes.c_long * 5)(0, 0, win, 0, 0),
                )
                x.XSendEvent(d, owner, 0, 0, ctypes.byref(ev))
        if prop:
            x.XFree(prop)
    x.XFlush(d)


def main():
    kill_previous()
    time.sleep(2)  # wait for i3bar to claim the tray selection
    redock_orphan_icons()
    icons = [icon for icon in (make_icon(app) for app in APPS) if icon is not None]
    if not icons:
        print("tray-apps: no tray apps found, exiting", file=sys.stderr)
        return
    Gtk.main()


if __name__ == "__main__":
    main()
