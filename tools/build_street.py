#!/usr/bin/env python3
"""Builds the data files for what people say in the street.

  build_street.py <RadioStuff>/RadioSubs/GameSub <LeonidaPedia's "Ambient lines" folder> <clips.txt> <clips.bin> <out>

In:  the npc and police databases of the first: subtitles, with times for people who talk for longer.
     ambient_lines.jsonl of the second: a machine transcript of everybody. It's all there is for most clips, so what
     is plainly not a line gets left out, and the rest tidied up.
     clips.txt and clips.bin (list_clips.py, read_clips.ps1): how to recognise each clip.
Out: street.txt, every text once, and street.bin, which says who says what.
"""
import collections, re, sys, unicodedata
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_data as B, list_clips, names as N
from clips import Clips, write

# Who says it, for the mod to name them and to know how far their voice carries.
ANYONE, OFFICER, LOUDSPEAKER, TOWER, JASON, LUCIA, CALLER, CREW = range(8)
NAMES = "anyone officer loudspeaker tower Jason Lucia caller crew".split()
# How RadioStuff marks these two among the police.
SPEAKERS = {"空中警用扩音": LOUDSPEAKER, "机场塔台": TOWER}
# What it only has the way it sounds over the police radio: from an officer, and from the crew of a helicopter.
RADIO_ONLY = {frozenset(["officers_generic_candidate_v1"]): CALLER, frozenset(["officers_heli_candidate_v1"]): CREW}
# "Come out with your hands up!", and what the police's cars and boats have to say: "Pull over!"
SIEGE = ("audio", 121995264)
MEGAPHONES = (27541561344, 27546025984, 27550982144, 27555856384, 27563757568, 27568627712, 27573547008, 27579068416,
              27584102400, 27588808704)
# The two main characters have four banks each, with the same ids in both of a pair. One calls the other Lu, and is
# called Jay.
BANKS = {SIEGE: LOUDSPEAKER} | {("audio", bank): LOUDSPEAKER for bank in MEGAPHONES} | {
    ("story000", bank): who for who, banks in (
        (JASON, (7694192640, 7898091520, 7819935744, 7978950656)),
        (LUCIA, (8165449728, 8398467072, 8312258560, 8496136192))) for bank in banks}
# People begin and end here in audio.rpf. Before them is music, after them sighs, coughs and crowds. And in between is
# what a club plays, a minute and more of song per clip.
PEOPLE = range(12_400_000_000, 28_000_000_000)
CLUB = ("audio", 12786753536)
PRINTS = 2             # fingerprints per clip; a line has to be known from its start or not at all
PADDING_MS = 50        # silence at the end of most clips

HEADER = """\
# Subtitles Plus: what people in GTA VI's streets say, in English.
#
# Each line is a number, a tab and the text. If somebody talks for longer, it goes on with
#   tab  start of the next text in ms  tab  next text
# as often as it takes. Change the texts as you like; keep the numbers and the tabs."""


# --------------------------------------------------- the machine transcript

WORDS = re.compile(r"[^\W_]+(?:['*-]+[^\W_]+)*")
MASKED = [(re.compile(a, re.I), b) for a, b in (
    (r"\b(f)(?:\*\*k|\*{3}(?=ing\b|ed\b|er\b|in\b|s?\b|$|\W))", r"\1uck"),
    (r"\b((?:bull)?s)(?:h\*\*t?|\*\*t|\*{3}(?!\*))", r"\1hit"),
    (r"\b(b)(?:\*{3}h|\*\*ch)", r"\1itch"), (r"\b(a)\*\*", r"\1ss"), (r"\b(d)\*\*k\b", r"\1ick"),
    (r"(?<=motherf)(?:\*{3}|\*\*k)(?=er)", "uck"),
)]
# A word that got cut in half at the start.
HALVES = [(re.compile(a, re.I), b) for a, b in (
    (r"^-huh\b", "Uh-huh"), (r"^-hmm\b", "Mm-hmm"), (r"^-bye\b", "Bye-bye"))]
SOUNDS = re.compile(r"""(?:
    a+h+|u+g*h+|u+r*g+h+|u+m+|h*m+|o+h+|o+w+|a+r*g+h+|ga+h+|ha+h*|(?:ha){2,}h?|he+h*|hehe|wo+|o+f+|oo+|e+r*m*|e+h+|a+w+|
    a+y+e*|sigh\w*|cough\w*|ahem|gasp\w*|sniff\w*|grunt\w*|groan\w*|burp\w*|laugh\w*|p+f+t*|h+n+g+h*|n+g+h*|m
    )(?:-(?:ha|he|h*m+|a+h+|o+h+|o+w+|u+h+|m))*""", re.X | re.I)
# Words that nobody says alone. The transcript has them for clips that it couldn't make out.
FRAGMENTS = set("""
    a about all am an and are as at be because been but by can could did didn't do does for from get gonna got gotta
    had has have he he's her him his i i'd i'll i'm i've if in into is it it's just let let's like may me my of on or
    our she she's should some such than that that's the their them then there there's these they they're this those to
    us very wanna was we we're were what's when which while will with would you you're you've your
""".split())
# A text that stops at one of these goes on after the clip.
UNFINISHED = FRAGMENTS - set("""
    about all am because been did do does get got had has have he her him his in it like me on should some that them
    there these they this those us was were will would you
""".split())
QUESTION = re.compile(r"""(?:
    (?:what|where|why|who|how)(?:'s|'re|'d|\ is|\ are|\ do|\ does|\ did|\ was|\ were|\ can|\ could|\ would|\ will|
        \ the\ (?:fuck|hell)|\ about|\ come|\ much|\ many|\ you|\ kind|\ time|\ happened)|
    (?:is|are|am|can|could|would|will|was|were|has|isn't|aren't|won't|wasn't|did|does|didn't|doesn't)
        \ (?:i|you|he|she|it|we|they|this|that|there|the|my|your|any\w+|some\w+)|
    (?:do|have|don't)\ (?:i|you|we|they)|you\ (?:good|okay|serious|sure|wanna|want|see|know\ what)|anybody|anyone
    )\b""", re.X | re.I)


def proper_names(texts):
    """Words that keep their capital in the middle of a sentence, from the texts that have capitals."""
    small, big = collections.Counter(), collections.Counter()
    for text in texts:
        if text[:1].isupper():
            for before, word in re.findall(r"([\w,;] )([^\W\d_][\w']*)", text):
                (big if word[0].isupper() and not word.isupper() else small)[word.lower()] += 1
    return {w: w.capitalize() for w, n in big.items() if n >= 5 and n >= 9 * small[w] and "'" not in w}


def plain_words(text):
    return [w.lower() for w in WORDS.findall(text)]


def readable(text):
    """The game's subtitles have no other letters than these in every language, and what is in others is mostly a
    machine hearing words in a sigh."""
    return any(map(str.isalpha, text)) and all(ord(c) < 0x180 for c in text if c.isalpha())


def is_speech(text, ms):
    """Whether there is a line in it, and not just a sound or what a machine makes out of one."""
    found = plain_words(text)
    if not readable(text) or all(SOUNDS.fullmatch(w) for w in found) or len(found) == 1 and found[0] in FRAGMENTS:
        return False
    if max(map(len, found)) > 24 or len(found) > 3 and len(found) > 10 * ms / 1000:
        return False
    return len(found) <= 12 or len(set(found)) >= 0.3 * len(found)


def spell(text):
    """What both sources need."""
    text = unicodedata.normalize("NFKC", text).replace("。", ". ")
    text = re.sub(r"#(?!\d)|[\[\]]|(?<=\d) (?=%)|(?<=\b\w) (?=&\w\b)", "", text)
    text = re.sub(r"[“”]", '"', text)
    return N.on_screen(N.spell(B.clean(text)))


def tidy(text, names):
    """One of the machine's texts, written the way the others are."""
    text = " ".join(text.split())
    text = re.sub(r" (?=-\w)", "", text)
    apart = r"(?<=\w) (?='\w)(?!'(?:em|cause|cuz|un|uns|til|bout|round|cherry|lady|you)\b)"
    text = re.sub(apart, "", text, flags=re.I)
    for pattern, new in HALVES + MASKED:
        text = pattern.sub(new, text)
    if not re.match(r"'(?:cause|til|em|bout)\b", text, re.I):
        text = re.sub(r"^[\s.,!?'-]+(?=[^\W_])", "", text)
    if text == text.lower():
        text = re.sub(r"[^\W\d_]+", lambda m: names.get(m.group(), m.group()), text)
    text = spell(text).rstrip(" ,;:-")
    if text and text[-1] not in ".?!\"'*" or re.search(r"\w['*]$", text):
        last = plain_words(text)[-1:]
        asks = QUESTION.match(text) and not re.search(r"[.?!] ", text)
        text += "..." if last and last[0] in UNFINISHED else "?" if asks else "."
    return text


# ------------------------------------------------------------------- the text

def lines_of(cues):
    """What to show of (start, end, text), in lines that fit: [start, text]."""
    parts = [[start, end, None, text, False] for start, end, text in cues]
    B.capitals(parts)
    return [(round(start), text) for start, _, _, text, _ in B.split_long(B.join_short(parts))]


def record(lines):
    """The text of one clip as it goes into the file, without its number."""
    first = "" if lines[0][0] < 500 else "\t%d\t" % (lines[0][0] - B.LEAD_MS)
    return first + lines[0][1] + "".join(f"\t{max(0, start - B.LEAD_MS)}\t{text}" for start, text in lines[1:])


def subtitles(folder):
    """The cues of the two databases by the clip's place, and which of the police are special."""
    found, who = collections.defaultdict(list), {}
    npc = list_clips.database(folder / "npc/subtitles.zh-Hans.sqlite")
    for audio_id, a, b, src in npc.execute("select audio_id, a, b, src from subtitle_cue order by audio_id, a"):
        found[list_clips.place(audio_id)].append((a * 1000, b * 1000, src or ""))
    timed = set(found)
    officers = list_clips.police(folder)[1]
    police = list_clips.packed_database(folder / ".distribution/police/unified.subtitles.zh-Hans.sqlite.zst")
    for audio_id, a, b, src, speaker in police.execute(
            "select audio_id, a, b, src, speaker from subtitle_cue order by audio_id, a"):
        where = list_clips.place(audio_id)
        if where in officers:
            who[where] = SPEAKERS.get(speaker) or RADIO_ONLY.get(frozenset(officers[where]), OFFICER)
            if where not in timed:
                found[where].append((a * 1000, b * 1000, src or ""))
    return found, who


def of_people(where):
    archive, bank, _ = where
    return archive != "audio" or bank in PEOPLE and (archive, bank) != CLUB or (archive, bank) == SIEGE


def main(radiostuff, pack, wanted, found, out):
    clips = Clips(wanted, found)
    on_air = {where for where, _, _ in list_clips.djs(radiostuff)}
    timed, officers = subtitles(radiostuff)
    heard = {where: row["t"] for where, row in list_clips.ambient(pack)}
    names = proper_names({heard[where] for where in clips.places if where in heard and of_people(where)})
    stats, numbers, tidied = collections.Counter(), {}, {}
    voices, rows, prints = [], [], []
    for i, where in enumerate(clips.places):
        ms = clips.packets[i] * B.PACKET_MS - PADDING_MS
        if where in on_air or clips.packets[i] == 0:
            continue
        cues = [(a, min(b, ms), spell(t)) for a, b, t in timed.get(where, ()) if a < ms]
        cues = [c for c in cues if readable(c[2])]
        source = "police" if where in officers else "npc"
        if not cues:
            source, text = "transcript", heard.get(where, "")
            if not of_people(where) or not text:
                stats["left out: music, crowds, no text"] += 1
                continue
            if text not in tidied:
                tidied[text] = tidy(text, names)
            if not is_speech(tidied[text], ms):
                stats["left out: not a line"] += 1
                continue
            cues = [(0, ms, tidied[text])]
        telling = clips.of(i)[:PRINTS]
        if not telling:
            stats["left out: sounds like another one"] += 1
            continue
        who = officers.get(where, BANKS.get(where[:2], ANYONE))
        text = record(lines_of(cues))
        if where[0] == "story000":      # what everybody there calls Lucia
            text = re.sub(r"(?<!Betty )(?<!Mary )\bLou\b", "Lu", text)
        number = numbers.setdefault(text, len(numbers) + 1)
        rows += [(len(voices), step) for _, step in telling]
        prints += [h for h, _ in telling]
        voices.append((who << 29 | where[2], number, clips.packets[i]))
        stats[source] += 1
        stats["who: " + NAMES[who]] += 1
    out.mkdir(parents=True, exist_ok=True)
    text = [HEADER] + [f"{number}\t{line}" for line, number in numbers.items()]
    (out / "street.txt").write_text("\n".join(text) + "\n", encoding="utf-8", newline="\n")
    write(out / "street.bin", voices, (*np.array(rows).T, np.array(prints, dtype=np.uint64)))
    for k, v in sorted(stats.items()):
        print(f"{v:7} {k}")
    print(len(voices), "clips,", len(numbers), "texts,", len(rows), "fingerprints")


if __name__ == "__main__":
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    main(*map(Path, sys.argv[1:]))
