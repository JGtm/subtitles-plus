#!/usr/bin/env python3
"""Builds the data files for the police radio.

  build_police.py <RadioStuff>/RadioSubs/GameSub <police-radio.txt> <police-radio.bin> <out>

In:  the police database of the first, for the text.
     police-radio.txt and police-radio.bin (list_clips.py, read_clips.ps1): how to recognise each clip.
Out: police.txt and police.bin.

There are over a million different texts, but few ways to begin or to end one. So police.txt has both halves of each
text in lines of their own, and police.bin says which two belong together.
"""
import collections, re, sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import list_clips
from build_street import spell
from clips import Clips, write

VOICES = {"dispatch": 6, "helicopter": 7}       # as in talk.rs
PRINTS = 2             # fingerprints per clip
ROUNDS = 5             # by then hardly any text changes its halves

# What a text needs a closer look for. The rest is letters, digits and the usual signs.
ODD = re.compile(r"[^ -~]|[\[\]~/#]|\.\.|Ammunation")
UNKNOWN = re.compile(r"\[[^\]]* unresolved\]")  # a street or a building that RadioStuff couldn't name

HEADER = """\
# Subtitles Plus: what comes over GTA VI's police radio, in English.
#
# The game has over a million of these calls, all of them made of the same few beginnings and endings. So each line
# here is one half of a call: a number, a tab and the text. Change the texts as you like; keep the numbers and the tabs.
"""


def tidy(text):
    if ODD.search(text):
        text = spell(UNKNOWN.sub("...", text).replace("–", "-"))
        text = re.sub(r"(?<!\.)\.\.(?!\.)", ".", re.sub(r"\.{4,}", "...", text))    # "Dock Coal Co.."
    text = text[0].upper() + text[1:]
    return text if text[-1] in ".?!" else text + "."


def hashes(data, starts, ends, spaces, which):
    """Of everything before each space, and of everything after it."""
    rng = np.random.default_rng(1)
    found = []
    for back in (False, True):
        odd = rng.integers(1 << 62, 1 << 63, dtype=np.uint64) | np.uint64(1)
        powers = np.cumprod(np.full((ends - starts).max() + 1, odd))
        text = np.repeat(np.arange(len(starts)), ends - starts + 1)
        place = np.arange(len(data))
        place = ends[text] - place if back else place - starts[text]
        total = np.cumsum((data.astype(np.uint64) + np.uint64(1)) * powers[place])
        found.append(total[ends[which]] - total[spaces] if back else total[spaces - 1] - total[starts[which]])
    return found


def halves(texts):
    """Cuts every text at one of its spaces, so that few different halves are left. Returns where, or -1."""
    where, uses = np.full(len(texts), -1), []
    sizes = np.array([len(t) for t in texts])
    parts, befores, afters, spots = [], [], [], []
    for first in range(0, len(texts), 100_000):          # a piece at a time, to save memory
        some = sizes[first:first + 100_000]
        data = np.frombuffer(("\n".join(texts[first:first + 100_000]) + "\n").encode("utf-16-le"), dtype="<u2")
        ends = np.cumsum(some + 1) - 1
        starts = ends - some
        spaces = np.flatnonzero(data == ord(" "))
        which = np.searchsorted(ends, spaces)
        before, after = hashes(data, starts, ends, spaces, which)
        parts.append(which + first)
        spots.append(spaces - starts[which])
        befores.append(before)
        afters.append(after)
    which, spots = np.concatenate(parts), np.concatenate(spots)
    both = [np.unique(np.concatenate(h), return_inverse=True)[1] for h in (befores, afters)]
    uses = [np.bincount(h) for h in both]
    first = np.flatnonzero(np.r_[True, which[1:] != which[:-1]])
    count = np.diff(np.r_[first, len(which)])
    for _ in range(ROUNDS):
        cost = sum(1 / np.maximum(u, 0.01)[h] for u, h in zip(uses, both))
        lowest = np.flatnonzero(cost == np.repeat(np.minimum.reduceat(cost, first), count))
        chosen = lowest[np.unique(which[lowest], return_index=True)[1]]
        uses = [np.bincount(h[chosen], minlength=len(u)) for u, h in zip(uses, both)]
    where[which[chosen]] = spots[chosen]
    return where


def main(radiostuff, wanted, found, out):
    clips = Clips(wanted, found)
    voices = list_clips.police(radiostuff)[0]
    heard = collections.defaultdict(list)
    database = list_clips.packed_database(radiostuff / ".distribution/police/unified.subtitles.zh-Hans.sqlite.zst")
    for audio_id, text in database.execute("select audio_id, src from subtitle_cue order by audio_id, a"):
        where = list_clips.place(audio_id)
        if where in voices and text not in heard[where]:
            heard[where].append(text)
    said = [tidy(" ".join(heard[where])) if where in heard else None for where in clips.places]
    texts = sorted(set(said) - {None})
    cuts = dict(zip(texts, halves(texts).tolist()))
    cut = {t: (t, "") if at < 0 else (t[:at], t[at + 1:]) for t, at in cuts.items()}
    begins, ends = (sorted({c[i] for c in cut.values()} - {""}) for i in (0, 1))
    numbers = [{t: n for n, t in enumerate(some, start)} for some, start in ((begins, 1), (ends, len(begins) + 1))]
    numbers[1][""] = 0
    assert len(begins) + len(ends) < 1 << 16
    rows, places = [], np.full(len(said), -1)
    for i, (where, text, packets) in enumerate(zip(clips.places, said, clips.packets)):
        if text:
            places[i] = len(rows)
            a, b = cut[text]
            rows.append((VOICES[voices[where]] << 29 | where[2], numbers[1][b] << 16 | numbers[0][a], packets))
    which, steps, prints = clips.firsts(PRINTS)
    known = places[which] >= 0
    which, steps, prints = places[which][known], steps[known], prints[known]
    out.mkdir(parents=True, exist_ok=True)
    text = [HEADER, "# How they begin"] + [f"{n}\t{t}" for t, n in numbers[0].items()]
    text += ["", "# And how they end"] + [f"{n}\t{t}" for t, n in numbers[1].items() if n]
    (out / "police.txt").write_text("\n".join(text) + "\n", encoding="utf-8", newline="\n")
    write(out / "police.bin", rows, (which, steps, prints))
    print(len(rows), "clips,", len(texts), "texts,", len(begins), "beginnings,", len(ends), "endings,",
          len(prints), "fingerprints;", len(rows) - len(np.unique(which)), "clips sound like others all along,",
          len(said) - len(rows), "have no text")


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    main(*map(Path, sys.argv[1:]))
