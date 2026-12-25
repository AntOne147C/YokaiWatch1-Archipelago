"""Clean-room client for the Azahar/Citra RPC server (UDP).

Wire format: 16-byte little-endian header (version, request_id, type, data_size)
followed by the request payload. Replies echo the header.
"""

import enum
import random
import socket
import struct

PROTOCOL_VERSION = 2
MAX_DATA_SIZE = 32 * 1024
HEADER_SIZE = 0x10
DEFAULT_PORT = 45987


class Request(enum.IntEnum):
    READ_MEMORY = 1
    WRITE_MEMORY = 2
    PROCESS_LIST = 3
    SET_GET_PROCESS = 4
    TAKE_SCREENSHOT = 5
    READ_SCREENSHOT = 6
    GET_PERF_STATS = 7


SCREENSHOT_RAW_RGB = 1 << 1


class RpcError(Exception):
    pass


# What the player is told when nothing answers on the RPC port. Windows says
# it in its own language ("[WinError 10054] Une connexion existante a dû être
# fermée par l'hôte distant", a beta tester, 2026-12-24): on UDP that is the
# port answering "nobody here" - Azahar not running, or its RPC server off.
NO_SERVER = ("Azahar's RPC server does not answer (nothing listens on UDP "
             f"port {DEFAULT_PORT}): start Azahar, tick Emulation > "
             "Configure... > Debug > \"Enable RPC Server\", then restart "
             "Azahar")


def describe(error):
    """An error as the player reads it: always in English, whatever the
    language of Windows, with what to do about the usual ones"""
    if isinstance(error, (ConnectionResetError, ConnectionRefusedError)):
        return NO_SERVER
    if isinstance(error, OSError):
        code = getattr(error, "winerror", None)
        if code in (10054, 10061):
            return NO_SERVER
        import errno as _errno
        import os as _os
        name = _errno.errorcode.get(error.errno, "") if error.errno else ""
        english = _os.strerror(error.errno) if error.errno else ""
        what = f"Windows error {code}" if code else type(error).__name__
        where = f" ({error.filename})" if error.filename else ""
        return f"{what}{': ' + english if english else ''}" \
               f"{' [' + name + ']' if name else ''}{where}"
    return str(error) or type(error).__name__


class AzaharRPC:
    def __init__(self, host="127.0.0.1", port=DEFAULT_PORT, timeout=2.0, retries=3):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.retries = retries
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        buf = (MAX_DATA_SIZE + HEADER_SIZE) * 2
        for opt in (socket.SO_SNDBUF, socket.SO_RCVBUF):
            if self.socket.getsockopt(socket.SOL_SOCKET, opt) < buf:
                self.socket.setsockopt(socket.SOL_SOCKET, opt, buf)
        self.socket.settimeout(timeout)

    def close(self):
        self.socket.close()

    def _request(self, kind, payload=b"", timeout=None, resend=True):
        request_id = random.getrandbits(32)
        header = struct.pack("<IIII", PROTOCOL_VERSION, request_id, kind, len(payload))
        self.socket.settimeout(self.timeout if timeout is None else timeout)
        attempts = self.retries + 1 if resend else 1
        for _ in range(attempts):
            try:
                self.socket.sendto(header + payload, (self.host, self.port))
                while True:
                    raw = self.socket.recv(MAX_DATA_SIZE + HEADER_SIZE)
                    version, reply_id, reply_kind, size = struct.unpack("<IIII", raw[:HEADER_SIZE])
                    body = raw[HEADER_SIZE:]
                    if (version == PROTOCOL_VERSION and reply_id == request_id
                            and reply_kind == kind and size == len(body)):
                        return body
            except socket.timeout:
                continue
            except (ConnectionResetError, ConnectionRefusedError) as error:
                raise RpcError(NO_SERVER) from error
        raise RpcError(f"no reply to {Request(kind).name} after {attempts} attempt(s)")

    def process_list(self):
        """{process_id: (title_id, name)} for every emulated process."""
        found = {}
        read = 0
        while True:
            body = self._request(Request.PROCESS_LIST, struct.pack("<II", read, 0x7FFFFFFF))
            if not body:
                break
            (count,) = struct.unpack("<I", body[:4])
            if count == 0:
                break
            body = body[4:]
            for i in range(count):
                pid, title_id, name = struct.unpack("<IQ8s", body[i * 0x14:(i + 1) * 0x14])
                found[pid] = (title_id, name.rstrip(b"\0").decode("ascii", "replace"))
            read += count
        return found

    def get_process(self):
        body = self._request(Request.SET_GET_PROCESS, struct.pack("<II", 0, 0))
        return struct.unpack("<I", body)[0] if body else None

    def set_process(self, process_id):
        self._request(Request.SET_GET_PROCESS, struct.pack("<II", 1, process_id))

    def read(self, address, size):
        out = bytearray()
        while size > 0:
            chunk = min(size, MAX_DATA_SIZE)
            body = self._request(Request.READ_MEMORY, struct.pack("<II", address, chunk))
            if not body:
                raise RpcError(f"read failed at {address:#010x} ({chunk} bytes)")
            out += body
            address += len(body)
            size -= len(body)
        return bytes(out)

    def write(self, address, data):
        while data:
            chunk = data[:MAX_DATA_SIZE - 8]
            payload = struct.pack("<II", address, len(chunk)) + chunk
            if self._request(Request.WRITE_MEMORY, payload) is None:
                raise RpcError(f"write failed at {address:#010x}")
            address += len(chunk)
            data = data[len(chunk):]

    def read_u8(self, address):
        return self.read(address, 1)[0]

    def read_u16(self, address):
        return struct.unpack("<H", self.read(address, 2))[0]

    def read_u32(self, address):
        return struct.unpack("<I", self.read(address, 4))[0]

    def write_u8(self, address, value):
        self.write(address, struct.pack("<B", value))

    def write_u32(self, address, value):
        self.write(address, struct.pack("<I", value))

    def screenshot_png(self, res_scale=1):
        body = self._request(Request.TAKE_SCREENSHOT, struct.pack("<II", res_scale, 0),
                             timeout=max(self.timeout, 30), resend=False)
        result, width, height, size = struct.unpack("<IIII", body[:16])
        if result != 0:
            raise RpcError(f"screenshot failed (code {result})")
        chunks = []
        got = 0
        while got < size:
            want = min(size - got, MAX_DATA_SIZE)
            part = self._request(Request.READ_SCREENSHOT, struct.pack("<II", got, want))
            if not part:
                raise RpcError("screenshot transfer failed")
            chunks.append(part)
            got += len(part)
        return b"".join(chunks)
