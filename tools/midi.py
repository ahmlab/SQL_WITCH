"""A type-0 Standard MIDI File writer and reader (prompt 11 §4: hand-over readiness).

How it works: every piece that tools/make_music.py composes is also written as a MIDI file, so a
human composer can open it in any sequencer and rearrange it with real instruments. An
Arrangement already holds its notes as (instrument, start, length, midi note, velocity) in
eighth notes, and its percussion as hits; write() turns them into one track (format 0) at 480
ticks per quarter: a tempo, a time signature and a name first, then a General MIDI program per
instrument on its own channel, and the percussion on channel 10 (index 9). read() parses a file
back into its header and events; the tests use it to check the structure a standard player
expects (chunk lengths, variable-length delta times, the end-of-track event).

Must not: no third-party library (the standard library's struct is enough); never import pygame;
never write anything outside the path it is given.

STATUS: writer, reader, General MIDI programs for every instrument and drum in make_music.
"""

from __future__ import annotations

import struct
from pathlib import Path

TPQ = 480                                   # ticks per quarter note
TICKS_PER_EIGHTH = TPQ // 2
DRUMS = 9                                   # channel 10 in a sequencer's numbering

# General MIDI programs (0-based) for each instrument the generator plays.
PROGRAMS = {"recorder": 74, "shawm": 68, "fiddle": 40, "lute": 24, "harp": 46,
            "lutebass": 32, "gurdy": 109, "gurdy_tremble": 109, "bell": 14, "choir": 52}
# General MIDI percussion notes for each hit kind.
PERCUSSION = {"dum": 45, "tek": 37, "kick": 36, "snare": 38, "jingle": 54, "shake": 70,
              "heart": 35}


def vlq(n: int) -> bytes:
    """A variable-length quantity: seven bits per byte, the high bit set on all but the last."""
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append(0x80 | (n & 0x7F))
        n >>= 7
    return bytes(reversed(out))


def _time_signature(slots: int, beat: int) -> tuple[int, int]:
    """3/4 is six eighths in beats of two; 6/8 is six eighths in beats of three."""
    if beat == 3:
        return slots, 8
    return slots // 2, 4


def _velocity(v: float) -> int:
    return max(1, min(127, round(v * 100)))


def events(arr) -> list[tuple[int, int, bytes]]:
    """(tick, order, message) for an Arrangement: note-offs sort before note-ons at a tick."""
    channels: dict[str, int] = {}
    out: list[tuple[int, int, bytes]] = []
    end = round(arr.bars * arr.slots * TICKS_PER_EIGHTH)
    for inst, start, length, m, vel in arr.notes:
        on = round(start * TICKS_PER_EIGHTH)
        if on >= end:
            continue
        if inst not in channels:
            channels[inst] = len(channels) + (1 if len(channels) >= DRUMS else 0)
        ch = channels[inst]
        # A note that rings past the last bar is let go there, so the file loops cleanly.
        off = min(end, max(on + 1, round((start + length) * TICKS_PER_EIGHTH)))
        out.append((on, 2, bytes([0x90 | ch, m, _velocity(vel)])))
        out.append((off, 0, bytes([0x80 | ch, m, 0])))
    for kit, kind, start, vel in arr.hits:
        tick = round(start * TICKS_PER_EIGHTH)
        if tick >= end:
            continue
        note = PERCUSSION[kind]
        out.append((tick, 2, bytes([0x90 | DRUMS, note, _velocity(vel)])))
        out.append((min(end, tick + TICKS_PER_EIGHTH // 4), 0, bytes([0x80 | DRUMS, note, 0])))
    head = [(0, -2, b"\xff\x03" + vlq(len(arr.title.encode())) + arr.title.encode())]
    num, den = _time_signature(arr.slots, arr.beat)
    head.append((0, -2, b"\xff\x58\x04" + bytes([num, den.bit_length() - 1, 24, 8])))
    tempo = round(arr.eighth * 2 * 1_000_000)          # microseconds per quarter
    head.append((0, -2, b"\xff\x51\x03" + tempo.to_bytes(3, "big")))
    for inst, ch in channels.items():
        head.append((0, -1, bytes([0xC0 | ch, PROGRAMS[inst]])))
    return head + sorted(out, key=lambda e: (e[0], e[1]))


def encode(arr) -> bytes:
    body = bytearray()
    last = 0
    for tick, _, message in events(arr):
        body += vlq(tick - last) + message
        last = tick
    end = round(arr.bars * arr.slots * TICKS_PER_EIGHTH)
    body += vlq(max(0, end - last)) + b"\xff\x2f\x00"
    header = b"MThd" + struct.pack(">IHHH", 6, 0, 1, TPQ)
    return header + b"MTrk" + struct.pack(">I", len(body)) + bytes(body)


def write(arr, path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = encode(arr)
    path.write_bytes(data)
    return len(data)


# ------------------------------------------------------------------ reading (for the tests)

def _read_vlq(data: bytes, i: int) -> tuple[int, int]:
    n = 0
    for _ in range(4):
        b = data[i]
        i += 1
        n = (n << 7) | (b & 0x7F)
        if not b & 0x80:
            return n, i
    raise ValueError("variable-length quantity longer than four bytes")


def read(data: bytes) -> dict:
    """Parse a type-0 file: {"format", "tracks", "division", "events": [(tick, bytes)]}.
    Raises ValueError on anything a standard player would reject."""
    if data[:4] != b"MThd":
        raise ValueError("no MThd chunk")
    size, fmt, tracks, division = struct.unpack(">IHHH", data[4:14])
    if size != 6:
        raise ValueError("header length is not 6")
    i = 8 + size
    if data[i:i + 4] != b"MTrk":
        raise ValueError("no MTrk chunk")
    (length,) = struct.unpack(">I", data[i + 4:i + 8])
    i += 8
    stop = i + length
    if stop != len(data):
        raise ValueError("track length does not match the file")
    tick, status, out = 0, None, []
    while i < stop:
        delta, i = _read_vlq(data, i)
        tick += delta
        b = data[i]
        if b == 0xFF:                                   # meta event
            kind = data[i + 1]
            n, j = _read_vlq(data, i + 2)
            out.append((tick, data[i:j + n]))
            i = j + n
            if kind == 0x2F:
                if i != stop:
                    raise ValueError("events after the end of track")
                return {"format": fmt, "tracks": tracks, "division": division, "events": out}
            continue
        if b & 0x80:
            status, i = b, i + 1
        if status is None:
            raise ValueError("running status with no status")
        n = 1 if status & 0xF0 in (0xC0, 0xD0) else 2
        msg = bytes([status]) + data[i:i + n]
        if any(x & 0x80 for x in msg[1:]):
            raise ValueError("data byte with the high bit set")
        out.append((tick, msg))
        i += n
    raise ValueError("no end-of-track event")
