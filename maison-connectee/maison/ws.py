"""Client WebSocket minimal (RFC 6455), bibliothèque standard uniquement.

Suffisant pour les télés (Samsung…) : messages texte, ping/pong, TLS sans
vérification de certificat (les télés utilisent un certificat auto-signé).
"""
import base64
import os
import socket
import ssl
import struct

from .net import DeviceError


class WebSocket:
    def __init__(self, host, port, path, tls=False, timeout=5.0):
        try:
            raw = socket.create_connection((host, int(port)), timeout=timeout)
        except OSError as e:
            raise DeviceError(f"injoignable : {host}:{port} ({e})") from e
        if tls:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            raw = ctx.wrap_socket(raw, server_hostname=host)
        self.sock = raw
        key = base64.b64encode(os.urandom(16)).decode()
        request = (f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\n"
                   f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n")
        try:
            self.sock.sendall(request.encode())
            head = b""
            while b"\r\n\r\n" not in head:
                chunk = self.sock.recv(1024)
                if not chunk:
                    break
                head += chunk
        except OSError as e:
            self.close()
            raise DeviceError(f"connexion WebSocket impossible ({e})") from e
        header, _, self._buffer = head.partition(b"\r\n\r\n")
        status = header.split(b"\r\n", 1)[0]
        if b" 101 " not in status + b" ":
            self.close()
            raise DeviceError(f"connexion refusée par l'appareil ({status.decode('latin-1')})")

    def settimeout(self, timeout):
        self.sock.settimeout(timeout)

    def _read(self, n):
        while len(self._buffer) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise DeviceError("connexion fermée par l'appareil")
            self._buffer += chunk
        data, self._buffer = self._buffer[:n], self._buffer[n:]
        return data

    def _send_frame(self, opcode, payload):
        header = bytes([0x80 | opcode])
        n = len(payload)
        if n < 126:
            header += bytes([0x80 | n])
        elif n < 65536:
            header += bytes([0x80 | 126]) + struct.pack("!H", n)
        else:
            header += bytes([0x80 | 127]) + struct.pack("!Q", n)
        mask = os.urandom(4)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(header + mask + masked)

    def send(self, text):
        try:
            self._send_frame(0x1, text.encode())
        except OSError as e:
            raise DeviceError(f"envoi impossible ({e})") from e

    def recv(self):
        """Renvoie le prochain message texte (gère ping et fermeture)."""
        try:
            while True:
                b1, b2 = self._read(2)
                opcode, n = b1 & 0x0F, b2 & 0x7F
                if n == 126:
                    n = struct.unpack("!H", self._read(2))[0]
                elif n == 127:
                    n = struct.unpack("!Q", self._read(8))[0]
                mask = self._read(4) if b2 & 0x80 else None
                payload = self._read(n)
                if mask:
                    payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
                if opcode == 0x8:
                    raise DeviceError("connexion fermée par l'appareil")
                if opcode == 0x9:
                    self._send_frame(0xA, payload)
                    continue
                if opcode in (0x1, 0x0):
                    return payload.decode("utf-8", "replace")
        except socket.timeout as e:
            raise DeviceError("pas de réponse de l'appareil") from e
        except OSError as e:
            raise DeviceError(f"connexion interrompue ({e})") from e

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass
