"""Length-prefixed JSON + payload frames over a local Unix socket. Standard library only."""
import json
import struct

MAX_HEADER = 64 * 1024
MAX_PAYLOAD = 8 * 1024 * 1024


def _read_exact(sock, size):
    chunks, left = [], size
    while left:
        chunk = sock.recv(min(left, 1 << 20))
        if not chunk:
            raise ConnectionError('peer closed the connection')
        chunks.append(chunk)
        left -= len(chunk)
    return b''.join(chunks)


def send(sock, header, payload=b''):
    header = dict(header, payload_bytes=len(payload))
    raw = json.dumps(header, allow_nan=False).encode()
    if len(raw) > MAX_HEADER or len(payload) > MAX_PAYLOAD:
        raise ValueError('frame too large')
    sock.sendall(struct.pack('>I', len(raw)) + raw + payload)


def receive(sock):
    (size,) = struct.unpack('>I', _read_exact(sock, 4))
    if size > MAX_HEADER:
        raise ValueError('header too large')
    header = json.loads(_read_exact(sock, size))
    count = header.get('payload_bytes', 0)
    if type(count) is not int or not 0 <= count <= MAX_PAYLOAD:
        raise ValueError('invalid payload size')
    return header, _read_exact(sock, count) if count else b''
