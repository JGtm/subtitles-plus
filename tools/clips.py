"""What read_clips.ps1 found in the game's files, and what the mod gets of it."""
import hashlib, struct
import numpy as np
from list_clips import ARCHIVES

STEP = 10              # one packet in ten has a fingerprint


class Clips:
    """The clips of a list in that order: where they are, their length in packets and their fingerprints."""

    def __init__(self, wanted, found):
        data = found.read_bytes()
        assert data[:4] == b"OVX1" and hashlib.sha256(data[:-32]).digest() == data[-32:], f"{found} is damaged"
        archives = {path: name for name, path in ARCHIVES.items()}
        self.places, archive = [], None
        for line in wanted.read_text(encoding="utf-8").splitlines():
            if line.startswith(">"):
                archive = archives[line[1:].strip()]
                continue
            bank, *ids = (int(word, 16) for word in line.split())
            self.places += [(archive, bank, i) for i in ids]
        assert len(self.places) == struct.unpack_from("<I", data, 4)[0], f"{found} isn't about {wanted}"
        self.packets, self.first = [], [0]
        at, parts = 8, []
        for _ in self.places:
            packets, = struct.unpack_from("<I", data, at)
            prints = (packets + STEP - 1) // STEP
            parts.append((at + 4, prints))
            at += 4 + 8 * prints
            self.packets.append(packets)
            self.first.append(self.first[-1] + prints)
        self.prints = np.empty(self.first[-1], dtype=np.uint64)
        for (start, prints), first in zip(parts, self.first):
            self.prints[first:first + prints] = np.frombuffer(data, "<u8", prints, start)
        # Those that say which clip it is. Silence, for one, is the same everywhere.
        _, which, count = np.unique(self.prints, return_index=True, return_counts=True)
        self.telling = np.zeros(len(self.prints), dtype=bool)
        self.telling[which[count == 1]] = True

    def of(self, i):
        """The fingerprints of clip `i` that no other clip has, each with its packet's number / STEP."""
        first, last = self.first[i], self.first[i + 1]
        steps = np.flatnonzero(self.telling[first:last])
        return list(zip(self.prints[first:last][steps].tolist(), steps.tolist()))

    def firsts(self, n):
        """The first `n` of those of every clip, all in one: which clip, the packet's number / STEP, the fingerprint."""
        at, first = np.flatnonzero(self.telling), np.array(self.first)
        clip = np.searchsorted(first, at, side="right") - 1
        keep = np.arange(len(at)) - np.searchsorted(clip, clip) < n
        at, clip = at[keep], clip[keep]
        return clip, at - first[clip], self.prints[at]


def fnv(data, h=0xCBF29CE484222325):
    for x in data:
        h = (h ^ x) * 0x100000001B3 & 0xFFFFFFFFFFFFFFFF
    return h


def write(path, clips, prints):
    """A file for talk.rs. Per clip: whose voice << 29 | id, text, packets. Per fingerprint: clip, step, fingerprint."""
    clips, (which, steps, prints) = np.array(clips, dtype=np.int64), map(np.asarray, prints)
    assert len(clips) <= 1 << 21 and steps.max() < 1 << 11 and clips.min() >= 0 and clips.max() < 1 << 32
    order = np.argsort(prints)
    body = b"OVS2" + struct.pack("<II", len(clips), len(order)) + clips.astype("<u4").tobytes()
    body += prints[order].astype("<u8").tobytes() + (which << 11 | steps)[order].astype("<u4").tobytes()
    path.write_bytes(body + struct.pack("<Q", fnv(body)))
