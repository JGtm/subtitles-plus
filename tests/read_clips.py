#!/usr/bin/env python3
"""Tries tools/read_clips.ps1 on archives made up here: read_clips.py <pwsh or powershell>."""
import hashlib, random, struct, subprocess, sys, tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "read_clips.ps1"


def fnv(data):
    h = 0xCBF29CE484222325
    for x in data:
        h = (h ^ x) * 0x100000001B3 & (1 << 64) - 1
    return h


def blocks(packets):
    """Packets in blocks of 2 KB, as the game has them. The last block isn't filled up."""
    out = b""
    for p in packets:
        room = 2048 - len(out) % 2048
        if len(p) + 2 > room:
            out += bytes(room)
        out += struct.pack("<H", len(p)) + p
    return out


def bank(sounds, flags):
    """The bytes of a bank with these sounds: {id: packets}. `flags` says which optional tables it has."""
    n, head = len(sounds), b""
    if flags & 0x400000:
        head += b"\xee" * 4
    if flags & 0x10000:
        head += struct.pack(f"<{n}H", *range(0, 2 * n, 2))
    if flags & 0x200000:
        head += b"\xdd" * 4 * (n + 1)
    head += struct.pack(f"<{n}I", *(2 << 29 | i for i in sounds))
    size, table, data = 16 + len(head) + 16 * n, b"", b""
    for packets in sounds.values():
        for kind, piece in ((0x76, bytes(32)), (0x55, blocks(packets))):
            table += struct.pack("<Q", kind << 56 | len(piece) << 28 | size + len(data))
            data += piece
    return b"ADAT" + struct.pack("<III", 0xFF000001 | flags, n, size) + head + table + data


def main(shell):
    r = random.Random(5)
    packet = lambda: bytes([r.choice([0xF8, 0xF8, 0xFC])]) + r.randbytes(r.randrange(2, 400))
    sound = lambda: [packet() for _ in range(r.randrange(1, 90))]
    with tempfile.TemporaryDirectory() as folder:
        game, wanted, expected = Path(folder, "the game"), [], []
        (game / "pack").mkdir(parents=True)
        for archive in ("a.rpf", "pack/b.rpf"):
            wanted.append(f"> {archive}")
            data = r.randbytes(3000)
            for flags in (0, 0x400000, 0x10000, 0x200000, 0x610000):
                sounds = {i: sound() for i in sorted(r.sample(range(1 << 29), 6))}
                ids = sorted(sounds)[1:5] + [0x1FFFFFFF]
                wanted.append(f"{len(data):x} " + " ".join(f"{i:08x}" for i in ids))
                expected += [sounds.get(i, []) for i in ids]
                data += bank(sounds, flags) + r.randbytes(r.randrange(5000))
            wanted.append(f"{len(data):x} 00000001")     # past the end
            wanted.append("5 00000001 00000002")         # not a bank
            expected += [[]] * 3
            (game / archive).write_bytes(data)
        listed, out = Path(folder, "clips.txt"), Path(folder, "clips.bin")
        listed.write_text("\n".join(wanted) + "\n")
        command = [shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", SCRIPT]
        command += ["-Game", game, "-List", listed, "-Out", out]
        print(subprocess.run(list(map(str, command)), check=True, capture_output=True, text=True).stdout)
        found = out.read_bytes()
    clips = [struct.pack("<I", len(p)) + b"".join(struct.pack("<Q", fnv(x)) for x in p[::10]) for p in expected]
    body = b"OVX1" + struct.pack("<I", len(clips)) + b"".join(clips)
    assert found == body + hashlib.sha256(body).digest()
    print("all", len(clips), "as expected")


if __name__ == "__main__":
    main(*sys.argv[1:])
