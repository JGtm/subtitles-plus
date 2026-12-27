#!/usr/bin/env python3
"""Builds tv.txt, the text of the game's videos: TV shows, ads, news, the clips in the phone.

  build_tv.py <LeonidaPedia's "TV, films and video" folder> <RadioStuff>/RadioSubs/GameSub/radio <out>

The first has every video of the game and a transcript of each, with times. The second has the phone's Snapmatic videos
again, checked by hand; those win where both have one. How long a line stays is settled here, by the same rules as for
the radio (build_data.py).
"""
import json, re, sqlite3, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_data as B, names as N

HEADER = """\
# Subtitles Plus: what GTA VI's TV shows, ads and phone videos say, in English.
#
# A video starts with an @ line:
#   @hash of its path  kind  frames  size  speaker=color;...  title
# (the size only if no other video has the same size and length) and its lines follow:
#   start ms  end ms  speaker  text
# Columns are separated by tabs. Change the text as you like; keep the rest. You can add speakers, too.
"""
CUE = re.compile(r"(?:(\d+):)?(\d\d):(\d\d)\.(\d{3}) --> (?:(\d+):)?(\d\d):(\d\d)\.(\d{3}).*\n((?:.+\n?)+)")


def joaat(name):
    h = 0
    for b in name.lower().encode():
        h = (h + b) * 1025 & 0xFFFFFFFF
        h ^= h >> 6
    h = h * 9 & 0xFFFFFFFF
    return (h ^ h >> 11) * 32769 & 0xFFFFFFFF


def cues(path):
    ms = lambda h, m, s, f: ((int(h or 0) * 60 + int(m)) * 60 + int(s)) * 1000 + int(f)
    return [(ms(*g[:4]), ms(*g[4:8]), " ".join(g[8].split())) for g in CUE.findall(path.read_text(encoding="utf-8"))]


def transcript(folder, slug, spoken):
    """The English text of a video: its own, that of the track that says the most, or a translation."""
    for name in (f"{slug}.en.vtt", *(f"{slug}.en.t{t}.vtt" for t in spoken), f"{slug}.en-tr.vtt"):
        if (folder / "subtitles" / name).exists():
            return cues(folder / "subtitles" / name)
    return []


def snapmatic(folder):
    """Hash of each phone video's path, and its lines."""
    ro = lambda name: sqlite3.connect(f"file:{folder / name}?mode=ro&immutable=1", uri=True)
    lines = ro("subtitles.zh-Hans.sqlite")
    for audio_id, info in ro("tracks.sqlite").execute("select id, info from tracks where id like 'audio_snapmatic_%'"):
        found = lines.execute("select a, b, src from subtitle_cue where audio_id = ? order by a", (audio_id,))
        yield joaat("movies/" + json.loads(info)["source_path"]), [(round(a * 1000), round(b * 1000), t) for a, b, t in found]


def chains(parts):
    """Sentences that were cut up, as lists of their pieces. The next sentence may be somebody else's."""
    out = []
    for s, e, text in parts:
        if out:
            _, end, before = out[-1][-1]
            goes_on = before[-1] in ",;:-" or before[-1] not in ".?!\"'" and text[0].islower()
            if goes_on and s - end < 350 and s - out[-1][0][0] < 20_000:
                out[-1].append((s, e, text))
                continue
        out.append([(s, e, text)])
    return out


def cuts(text):
    """Where to break a long text: few lines of about the same length, that end where a reader would pause."""
    ends = [0] + [m.end() for m in re.finditer(r"\s", text)] + [len(text)]
    best = {0: (0, [])}         # by the place reached: the cost, and the cuts up to there
    for i, b in enumerate(ends[1:], 1):
        stop = text[:b].rstrip().rstrip("\"'")[-1]
        rough = 0 if b == len(text) or stop in ".?!" else 6 if stop in ",;:-" else 18
        tries = [(best[a][0] + 12 + ((B.MAX_CHARS * 0.7 - (b - a)) / 12) ** 2 + rough, best[a][1] + [b])
                 for a in ends[:i] if a in best and len(text[a:b].strip()) <= B.MAX_CHARS]
        if tries:
            best[b] = min(tries)
    return best[len(text)][1]


def flow(chain):
    """A chain's text in lines that fit, each with its own times."""
    text, starts = "", []
    for s, e, piece in chain:
        text += " " * bool(text)
        starts.append((len(text), s, e))
        text += piece
    def when(char):
        at, s, e = [x for x in starts if x[0] <= char][-1]
        size = next((x[0] for x in starts if x[0] > char), len(text)) - at
        return B.at_char(s, e, " " * size, char - at)
    for a, b in zip([0] + cuts(text), cuts(text)):
        # A line that ends with a piece stops when that piece does, not when the next one starts.
        last = [e for at, s, e in starts if at < b]
        yield when(a), last[-1] if b == len(text) or any(x[0] == b for x in starts) else when(b), text[a:b].strip()


def lines_of(found, length):
    parts = [(s, min(e, length), N.on_screen(N.spell(B.clean(t)))) for s, e, t in found if s < length]
    parts = [line for c in chains([p for p in parts if B.readable(p[2])]) for line in flow(c)]
    # Nobody says who talks, so every line counts as another voice: a short one stays up next to the one after it.
    voices = [[s, e, voice, text, False] for voice, (s, e, text) in enumerate(parts)]
    B.capitals(voices)
    return [(s, e, text) for s, e, _, text in B.windows(voices, length)]


def main(pack, radio, out):
    rows = lambda name: [json.loads(l) for l in (pack / name).read_text(encoding="utf-8").splitlines()]
    videos, titles = rows("videos.jsonl"), {r["slug"]: r for r in rows("titles.jsonl")}
    tracks = {}
    for r in sorted(rows("captions.jsonl"), key=lambda r: (-(r["words"] or 0), r["bink_track_id"])):
        tracks.setdefault(r["slug"], []).append(r["bink_track_id"])
    checked = dict(snapmatic(radio))
    shape = lambda v: (v["source_frames"], v["source_width"], v["source_height"])
    shapes = [shape(v) for v in videos]
    text, count, by_hand = [HEADER.rstrip()], 0, 0
    order = lambda v: (titles[v["slug"]]["category"], titles[v["slug"]]["title"], v["slug"])
    for v in sorted(videos, key=order):
        slug, path = v["slug"], int(v["entry_name32"], 16)
        assert v["fps"] == 30
        found = checked.pop(path, None)
        by_hand += found is not None
        lines = lines_of(found or transcript(pack, slug, tracks.get(slug, [])), v["source_frames"] * 100 // 3)
        if not lines:
            continue
        kind = "phone" if titles[slug]["category"] == "phone_video" or v["source_width"] < v["source_height"] else "tv"
        size = f"{v['source_width']}x{v['source_height']}" if shapes.count(shape(v)) == 1 else ""
        text.append("\t".join([f"@{path:08x}", kind, str(v["source_frames"]), size, "", " ".join(titles[slug]["title"].split())]))
        text += [f"{s}\t{e}\t\t{line}" for s, e, line in lines]
        count += 1
    assert not checked, "a Snapmatic video that isn't in the other list"
    out.mkdir(parents=True, exist_ok=True)
    (out / "tv.txt").write_text("\n".join(text) + "\n", encoding="utf-8", newline="\n")
    print(count, "videos,", by_hand, "of them checked by hand,", len(text) - 1 - count, "lines")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*map(Path, sys.argv[1:]))
