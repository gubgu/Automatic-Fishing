"""基于 QLocalServer 的本地单实例通道。"""

from __future__ import annotations

import hashlib

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


def instance_server_name(key: str) -> str:
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
    return f"automatic-fishing-{digest}"


class SingleInstance(QObject):
    message_received = Signal(str)

    def __init__(self, key: str) -> None:
        super().__init__()
        self.server_name = instance_server_name(key)
        self._server: QLocalServer | None = None
        self._connections: list[QLocalSocket] = []

    def acquire(self, message: str) -> bool:
        socket = QLocalSocket()
        socket.connectToServer(self.server_name)
        if socket.waitForConnected(250):
            socket.write(message.encode("utf-8"))
            socket.flush()
            socket.waitForBytesWritten(500)
            socket.disconnectFromServer()
            return False
        QLocalServer.removeServer(self.server_name)
        server = QLocalServer(self)
        if not server.listen(self.server_name):
            return False
        server.newConnection.connect(self._accept)
        self._server = server
        return True

    def _accept(self) -> None:
        server = self._server
        if server is None:
            return
        while server.hasPendingConnections():
            socket = server.nextPendingConnection()
            if socket is None:
                continue
            self._connections.append(socket)
            socket.readyRead.connect(lambda item=socket: self._read(item))
            socket.disconnected.connect(lambda item=socket: self._drop(item))

    def _read(self, socket: QLocalSocket) -> None:
        message = bytes(socket.readAll()).decode("utf-8", errors="replace").strip()
        if message:
            self.message_received.emit(message)

    def _drop(self, socket: QLocalSocket) -> None:
        if socket in self._connections:
            self._connections.remove(socket)
        socket.deleteLater()
