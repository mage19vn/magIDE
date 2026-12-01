"""Windowless pet startup with a tray, private settings and a local single-instance pipe."""
import argparse
import ctypes
import hashlib
import os
from pathlib import Path
import sys
import tempfile

from PySide6.QtCore import QLockFile, QSettings, QStandardPaths, QTimer
from PySide6.QtGui import QFontDatabase
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from . import VERSION
from .art import app_icon
from .controller import PetController
from .model import ASSETS


def main(argv=None):
    parser=argparse.ArgumentParser(description="Bầy Mo — chú bò nhỏ trên desktop")
    parser.add_argument("--background",action="store_true",help="Không tự mở góc nhỏ khi khởi động cùng Windows")
    parser.add_argument("--smoke-test",action="store_true",help="Isolated offline smoke; no personal settings or Windows notifications")
    parser.add_argument("--smoke-report",type=Path)
    parser.add_argument("--profile-dir",type=Path,help="Optional isolated profile directory")
    parser.add_argument("--exit-after-ms",type=int,default=0,help=argparse.SUPPRESS)
    options=parser.parse_args(argv)
    app=QApplication([sys.argv[0]])
    app.setOrganizationName("BayMoGift");app.setApplicationName("BayMo");app.setApplicationDisplayName("Bầy Mo");app.setApplicationVersion(VERSION)
    app.setQuitOnLastWindowClosed(False);app.setStyle("Fusion")
    if sys.platform=="win32":
        try:ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("BayMo.DesktopPet")
        except (AttributeError,OSError):pass
    for font in (ASSETS/"fonts").glob("*.ttf"):QFontDatabase.addApplicationFont(str(font))
    app.setWindowIcon(app_icon())
    temporary=None;lock=None;server=None
    if options.smoke_test:
        temporary=tempfile.TemporaryDirectory(prefix="baymo-smoke-")
        settings=QSettings(str(Path(temporary.name)/"preferences.ini"),QSettings.Format.IniFormat)
    else:
        data=options.profile_dir.resolve() if options.profile_dir else Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
        data.mkdir(parents=True,exist_ok=True)
        settings=QSettings(str(data/"preferences.ini"),QSettings.Format.IniFormat) if options.profile_dir else None
        name="BayMo."+hashlib.sha256(str(data).encode("utf-8")).hexdigest()[:20]
        lock=QLockFile(str(data/"instance.lock"));lock.setStaleLockTime(0)
        if not lock.tryLock(50):
            socket=QLocalSocket();socket.connectToServer(name)
            if socket.waitForConnected(800):socket.write(b"show");socket.waitForBytesWritten(300);socket.disconnectFromServer()
            return 0
        QLocalServer.removeServer(name)
        server=QLocalServer()
        server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        server.listen(name)
    controller=PetController(app,settings=settings,test_mode=options.smoke_test,background=options.background,profile_dir=options.profile_dir)
    app.controller=controller
    if server:
        def connected():
            while server.hasPendingConnections():
                connection=server.nextPendingConnection()
                def read(connection=connection):
                    if bytes(connection.readAll())[:128]==b"show":controller.set_preference("visible",True);controller.show_chat()
                    connection.disconnectFromServer()
                connection.readyRead.connect(read);connection.disconnected.connect(connection.deleteLater)
                if connection.bytesAvailable():read()
        server.newConnection.connect(connected)
    app.aboutToQuit.connect(controller.shutdown)
    if options.profile_dir and options.exit_after_ms:
        QTimer.singleShot(max(1000,min(60000,options.exit_after_ms)),controller,controller.quit)
    if options.smoke_test:
        from .smoke import run
        QTimer.singleShot(100,controller,lambda:run(controller,options.smoke_report))
        QTimer.singleShot(15000,app,lambda:app.exit(2))
    result=app.exec()
    if server:server.close()
    if lock:lock.unlock()
    if temporary:temporary.cleanup()
    return result
