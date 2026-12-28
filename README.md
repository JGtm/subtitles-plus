# Subtitles Plus

![Subtitles Plus](images/cover.png)

More subtitles for GTA VI, in the game's own style: radio, podcasts, TV, phone videos, police radio and people in the street.

## What gets subtitles

- **Radio and podcasts.** All 20 podcast episodes, talk shows, DJs, jingles, news and ads, with the speaker's name where it's known.
- **TV and phone.** 144 videos. Shows in Spanish get English lines.
- **Street.** Passers-by, clerks, gangs, the police, Jason and Lucia.
- **Police radio.** Dispatch, helicopters, and officers who call in.

Each of these has its own switch in VISE's menu. To keep the screen calm, TVs and people only count within 4 meters by default. Shouts, the police, Jason and Lucia count from 8, and megaphones from anywhere.

The text is in English, Spanish and Russian, and follows the game's language. You can also choose one in the menu. Street talk is only in English so far, and song lyrics aren't in it. Most of the street lines were written down by a machine, so expect a wrong word now and then.

## Install

You need GTA VI build 1.0.2.1 on a launcher such as Vodka or Tequila, and [VISE](https://github.com/letilav0/VISE/releases) 0.9.10 or later. Download the zip from [Releases](https://github.com/nemojinn/subtitles-plus/releases).

**With the installer:** close the game, unpack the whole zip and double-click `Install.cmd`. It finds VISE, copies the mod into the `plugins` folder, and asks before it switches off a mod that clashes with this one.

**By hand:**

1. Close the game.
2. Find VISE's `plugins` folder. It's next to `vise_core.dll`: usually beside `vodka.exe` or `tequila.exe`, sometimes in the `mods` folder there.
3. Copy `SubtitlesPlus.asi` and the `SubtitlesPlus` folder into it, next to each other.
4. If you have `radio-subs.asi`, remove it. Otherwise podcasts get two sets of subtitles.

Subtitles have to be on in the game's own settings. To uninstall, run `Uninstall.cmd` or delete the same two things.

## Settings

In the game, press F4 or Insert, then go to Extensions & Custom Menus and Subtitles Plus. The same settings are in `SubtitlesPlus\SubtitlesPlus.ini`, which the mod makes at its first start.

Want more on the screen? Raise the street distance and the TV distance. Want less? Switch off People in the street or Police radio.

## Building

With Rust 1.98.1 and mingw-w64:

```sh
RUSTFLAGS="-C target-feature=+crt-static" cargo build --release --target x86_64-pc-windows-gnu
sh package.sh target/x86_64-pc-windows-gnu/release/subtitles_plus.dll
```

`cargo test` checks the rules and the data files. `tests/fakegame/run.py` plays the finished mod against a stand-in for the game (needs Wine and Xvfb). `tools/run.sh` rebuilds the data files.

## Help improve the mod

You don't need to know how to code.

**Translations.** The Spanish was written by an AI and the Russian by one person, so a native speaker will find things to fix. If you speak one of them, corrections are very welcome, even for a single line:

- **The easy way:** open a [translation fix](https://github.com/nemojinn/subtitles-plus/issues/new?template=translation.yml) and write how the line should read.
- **With a pull request:** edit the files in [`data/es`](data/es) or [`data/ru`](data/ru). Change only the text, and leave the numbers, times and tabs as they are.
- **A new language:** open an issue first, so two people don't translate the same thing. Each language is a folder in `data/` with the same files as the English.

**Bugs.** Open a [bug report](https://github.com/nemojinn/subtitles-plus/issues/new?template=bug.md), say where in the game it happened, and attach `SubtitlesPlus\SubtitlesPlus.log`. The log says what the mod heard, and why a line came up or didn't.

**Code.** Pull requests are welcome. For something bigger, open an issue first so we can talk about it.

If your fix or report gets used, your name goes in the changelog. What you send in is shared under the same license as the mod.

## Credits and license

Made by nemo, with code and research by Claude (Anthropic). It builds on radio-subs, Veyra-LocalizationPlus, gamesub-overlay, LeonidaPedia, SixNG, VISE and others: see [credits.txt](credits.txt).

GNU GPL, version 3. An unofficial fan mod, not affiliated with Rockstar Games or Take-Two. It has no files from the game in it.
