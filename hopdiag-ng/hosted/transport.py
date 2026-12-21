"""Read-only transports for the hosted lab.

Nothing here opens a serial port or sends a byte. The localhost application
keeps hopdiag-ng/host/irx4/link.py for its own receive-only instrument
workflow. Browser Web Serial is implemented in ui.html and is also read-only.
"""

from __future__ import annotations


class TransportError(Exception):
    pass


class ReadOnlyTransport:
    commands_enabled = False
    kind = "base"

    def read(self, n):
        raise NotImplementedError

    def write(self, data):
        raise TransportError("this transport is read-only and cannot send a command")

    def close(self):
        return None


class BytesTransport(ReadOnlyTransport):
    """Replay or simulated instrument. The payload is the original bytes."""

    def __init__(self, payload, kind, evidence_class):
        self._payload = bytes(payload)
        self._at = 0
        self.kind = kind
        self.evidence_class = evidence_class
        self.clocks = {
            "firmware_timestamps_are_not_rf_timestamps": True,
            "browser_timestamps_are_not_rf_timestamps": True,
            "host_timestamps_are_not_rf_timestamps": True,
        }

    def read(self, n):
        if self._at >= len(self._payload):
            return b""
        chunk = self._payload[self._at:self._at + n]
        self._at += len(chunk)
        return chunk


class ReplayTransport(BytesTransport):
    def __init__(self, payload):
        super().__init__(payload, "replay", "replay")


class SimInstrument(BytesTransport):
    def __init__(self, payload):
        super().__init__(payload, "sim", "fixture")


class NativeSerialReader(ReadOnlyTransport):
    """Read an already-open binary file. This does not construct a serial port."""

    kind = "native-serial"

    def __init__(self, reader):
        self._reader = reader
        self.evidence_class = "contributor"

    def read(self, n):
        data = self._reader.read(n)
        return data if data is not None else b""

    def close(self):
        close = getattr(self._reader, "close", None)
        if close:
            close()
