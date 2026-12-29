SUBTITLES PLUS 1.2.0
More subtitles for GTA VI: radio, podcasts, TV, phone videos, police radio and
people in the street, in the game's own subtitle style.


INSTALL

You need GTA VI build 1.0.2.1 on a launcher such as Vodka or Tequila, and VISE
0.9.10 or later (https://github.com/letilav0/VISE/releases).

With the installer:

1. Close the game and unpack the whole zip.
2. Double-click Install.cmd. It finds VISE, copies the mod into its plugins
   folder, and asks before it switches off a mod that clashes with this one.

Windows may warn about a file from the internet. Install.cmd and
installer\install.ps1 are plain text, so you can read what they do.

By hand:

1. Close the game.
2. Find VISE's plugins folder. It's next to vise_core.dll: usually beside
   vodka.exe or tequila.exe, sometimes in the mods folder there.
3. Copy what is in this zip's plugins folder in there: SubtitlesPlus.asi and the
   SubtitlesPlus folder. The two have to stay next to each other.
4. If you have radio-subs.asi, remove it. Otherwise podcasts get two sets of
   subtitles.

To uninstall, start Uninstall.cmd or delete SubtitlesPlus.asi and the
SubtitlesPlus folder.

Subtitles have to be on in the game's own settings. Size, background and speaker
names follow those settings too.


WHAT GETS SUBTITLES

    Radio          All 20 podcast episodes, talk shows, DJs, jingles, news and
                   ads, with the speaker's name where it's known.
    TV and phone   230 videos, with the ones on Snapmatic and Weazel News.
                   Shows in another language get subtitles in yours.
    Street         Passers-by, clerks, gangs, the police, Jason and Lucia.
    Police radio   Dispatch, helicopters, and officers who call in.

The text is in English, Spanish and Russian, and follows the game's language.
You can also choose one in the menu. Street talk is partly in Spanish, and not in
Russian yet. Song lyrics aren't in it. Most of the street lines were written down by a machine, so
expect a wrong word now and then.

What the game shows itself doesn't come up twice, and the radio and TV step
aside while the game shows a line of its own.


SETTINGS

In the game, open VISE's menu (F4 or Insert), then Extensions & Custom Menus and
Subtitles Plus. Every kind of subtitle has its own switch.

To keep the screen calm, TVs and people only count within 4 meters. The police,
Jason, Lucia and anybody who shouts count from 8, megaphones from anywhere. Want
more? Raise the TV distance and the street distance, up to 100 meters.

The same settings are in SubtitlesPlus\SubtitlesPlus.ini, which the mod makes
the first time the game starts. Updates leave it alone.


IF SOMETHING LOOKS OFF

SubtitlesPlus\SubtitlesPlus.log says what the mod heard, and why a line came up
or didn't. Please add it when you report a bug.

You can correct any line yourself: subtitles.txt has the radio, tv.txt the
videos, street.txt the street and police.txt the police radio. Each explains its
format at the top.


Source code and bug reports: https://github.com/nemojinn/subtitles-plus
Licensed under the GNU GPL, version 3: see LICENSE.txt. Credits: credits.txt.
An unofficial fan mod, not affiliated with Rockstar Games or Take-Two.
