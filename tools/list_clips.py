#!/usr/bin/env python3
"""Lists the clips that need a fingerprint, for read_clips.ps1 to look up in the game's files.

  list_clips.py <RadioStuff>/RadioSubs/GameSub <LeonidaPedia's "Ambient lines" folder> <clips.txt> <police-radio.txt>

The first list has the DJs and the people in the street, the second one what comes over the police radio.
A line that starts with > names one of the game's archives. The lines after it each have a bank, by its offset in the
archive, and the ids of the sounds that we want from it. Everything is in the order in which it lies in the archive.
"""
import collections, json, sqlite3, sys, tempfile
from pathlib import Path

ARCHIVES = {
    "audio": "audio.rpf",
    "story000": "pack/story000/story000.rpf",
    "minigame000": "pack/shared_minigame000/shared_minigame000.rpf",
}
# RadioStuff's names for the two on the police radio.
RADIO = {"central_approx_v1": "dispatch", "heli_approx_v1": "helicopter"}


def database(path):
    return sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)


def place(audio_id):
    """'audio_306966000_008ad557', LeonidaPedia's 'aud-audio-306966000-008ad557': archive, bank and id."""
    archive, bank, sound = audio_id.replace("-", "_").removeprefix("aud_").split("_")[:3]
    return archive, int(bank, 16), int(sound, 16)


def packed_database(path):
    import zstandard
    with tempfile.NamedTemporaryFile(suffix=".sqlite") as unpacked:
        with open(path, "rb") as packed:
            zstandard.ZstdDecompressor().copy_stream(packed, unpacked)
        unpacked.flush()
        return database(unpacked.name)          # stays readable after the name is gone


def police(folder):
    """The clips of the police: who makes which of the calls on the radio, and those that an officer says or shouts.
    RadioStuff has those the way they sound in person, over the radio, or both."""
    radio, officers = {}, collections.defaultdict(set)
    tracks = packed_database(folder / ".distribution/police/unified.tracks.sqlite.zst")
    for (name,) in tracks.execute("select id from tracks"):
        variant, audio_id = name.split(":")
        if variant in RADIO:
            radio[place(audio_id)] = RADIO[variant]
        else:
            officers[place(audio_id)].add(variant)
    return radio, officers


def djs(folder):
    """What DJs say over a song: the clip and what we know about it."""
    for audio_id, info in database(folder / "radio/tracks.sqlite").execute("select id, info from tracks"):
        info = json.loads(info)
        if "speech" in info.get("categories", ()):
            yield place(audio_id), audio_id, info


def people(folder):
    for audio_id, info in database(folder / "npc/fingerprints.sqlite").execute("select id, info from tracks"):
        yield place(audio_id), audio_id, json.loads(info)


def ambient(pack):
    with open(pack / "ambient_lines.jsonl", encoding="utf-8") as lines:
        for row in map(json.loads, lines):
            yield place(row["i"]), row


def write(wanted, out):
    banks = collections.defaultdict(list)
    for archive, bank, sound in sorted(wanted):
        banks[archive, bank].append(f"{sound:08x}")
    text = []
    for archive, path in ARCHIVES.items():
        found = [f"{bank:x} {' '.join(sounds)}" for (a, bank), sounds in banks.items() if a == archive]
        text += [f"> {path}"] * bool(found) + found
    out.write_text("\n".join(text) + "\n", encoding="utf-8", newline="\n")
    print(out.name, "has", len(wanted), "clips in", len(banks), "banks")


def main(radiostuff, pack, clips, radio):
    on_air = {where for where, _, _ in djs(radiostuff)}
    over_radio, officers = police(radiostuff)
    wanted = on_air | officers.keys() | {where for where, _, _ in people(radiostuff)}
    others = {where[:2] for where in on_air | over_radio.keys()}
    wanted |= {where for where, _ in ambient(pack) if where[:2] not in others}
    write(wanted, clips)
    write(over_radio, radio)


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    main(*map(Path, sys.argv[1:]))
