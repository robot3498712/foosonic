# foosonic

## [0.4.3] (2026-12-29)

See the [changelog](changelog.md).


### Dependencies & preconditions

* Subsonic server
    * [gonic](https://github.com/sentriz/gonic) is very much recommended
    * ampache_subsonic: works in general, although some changes may be needed; not recommended for being too slow

* [Foobar2000](https://www.foobar2000.org/)

* Python >= 3.10 | see requirements.txt
    * py3.13 supported
    * developed on and for Windows, although should work fine on other OS with a few tweaks


### Motivation & core features

While modern desktop apps such as Sonixd look nice and work well enough, there are couple **issues**:
* Search is convoluted and laborious at best, partially malfunctional and incomplete.
* Playback via html5, and cannot be delegated easily to a native player like foobar.
* Electron and dubious framework decisions result in poor performance.

**foosonic** on the contrary provides
* Interactive cli based on prompts listing choices, i.e. albums.
* Search and lookup options including year, genre and artist, combinable (see Search below).
* Add to foobar, or remote foobar via foo_httpcontrol extension.
* Stream albums, or add playlists based on filesystem paths.
* Session management (playlists, in other words).
* History of album lists, like in a web browser: alt-left back, alt-right forward. In the genre, artist, radio and session lists alt-left returns to the album list. The last 20 lists are kept in memory (not across restarts), each with its cursor position and filter text. Sessions are re-read when returned to.
* Web app with a subset of features, displaying cover art: filter, select all, hover preview, add to foobar, sessions. The action bar switches between foobar and session actions.

[wiki](https://github.com/robot3498712/foosonic/wiki/foosonic-wiki) with sample images.

Edit _config.py to get started. alt-h to display manual.


### Search

`-s` `-y` `-g` `-ar` can be combined, e.g. `-s floyd -y 70s`, `-g "rock,!psych" -y 1975-1985`, or as keywords: `-s "wall year:1975-1985 genre:rock"`. See `--help`.

`-l` sets the list size for the start list (newest, random; default 25) and for `-s` `-y` `-g` `-ar` results (default all). Results are sorted before the cut, so `-g rock -l 50` lists the first 50 alphabetically. Genres and artists picked inside the app (alt-g, alt-a) are always listed in full.

Matching is case-insensitive and ignores accents, so plain ASCII finds accented names and vice versa:
* `motley crue` finds *Mötley Crüe*, `altin gun` finds *Altın Gün*, `agaetis` finds *Ágætis*.
* Some Latin letters are mapped explicitly: æ œ ß ø ł đ ð þ ı ħ ŧ ŋ, plus the Catalan middle dot (`collectiu` finds *Col·lectiu*). Ligatures such as ĳ ǆ ǉ ǌ ﬁ are split into their letters.

This is only a partial transliteration. Non-Latin scripts (Cyrillic, Greek, CJK, ...) are not transliterated: *Кино* is found by `кино`, but not by `kino`. The same rules apply to the filter in the web app.

Words given to `-s` and `-sa` also find songs by their words in any order across track artist, title and album, so `-s "lisa hill"` finds her track on a Various Artists compilation. This is done by the server and needs a gonic build from 2026-12-11 or later ([#785](https://github.com/sentriz/gonic/pull/785)); the 0.23.0 release doesn't have it. `-ar` and `artist:` likewise list the tracks of a matching artist on other albums, and `!` excludes them.

`-s` also finds albums by keyword, if the server supports it (a gonic build with album keywords, i.e. the `KEYWORDS` tag; not in the official gonic so far):
* `-s hammond` lists albums with that keyword, `-s "floyd psychedelic"` also those with one word in artist or title and the other as keyword, `-s "lisa hammond"` also a song by Lisa on an album with that keyword.
* These albums are listed between the albums and the songs; the web app has a heading for them. `-y` `-g` `-ar` apply as well, `-l` doesn't. In a session they are stored like any other album.
* Keywords come from the server, so new ones are found after a scan, without `-ual`.
* Non-Latin titles are also matched in the server's Latin transcription (`ost` in *костры*), and listed there too.

`-g` and `genre:` look at all genres of an album, if the server lists them (OpenSubsonic).

Album searches use a local catalog (cache/albums.obj). It picks up added and removed albums on every search, and is rebuilt after `--scan` and at least once a week (`catalogDays` in _config.py). Run `-ual` after retagging to see the changes at once (`-uall` updates the genre and artist lists as well).


### Web app

Shows the list currently shown in foosonic, with cover art; reload the page after picking another list. Songs (e.g. an artist's tracks on other albums) are listed under a heading after the albums.

**Keyboard:** Left / Right move through tiles or flip through covers and details, Up / Down move by row. Shift+Left / Shift+Right change pages. Enter / Space toggle the focused tile. `D` opens details, `I` opens the cover, and `B` focuses the action bar. `O` opens the directory of the focused tile, or the sole selected album if no tile has focus.
`/` focuses the filter, and Enter applies it and focuses the first result. Esc closes the open layer first, then clears the selection on a separate press. `H` (or **?** beside Sessions) opens shortcut help.

The pop-in (enlarged cover beside the album when the mouse rests on it) can be turned off with `'popin': False` in the `web` section of `server` in _config.py; the zoom button still works.

Selecting albums brings up the action bar. **⇄ sess** / **⇄ foo** switches between its foobar and session actions. **×** clears the selection.
* **foobar**: add to **remote** or **local** foobar with **fs** (file system) or **stream**.
* **session**: **add to…** stores the selection in a new session (type a name, Enter) or adds it to an existing one. **remove** takes it out of the session shown; removing the last album deletes the session, as in the CLI.

With one album selected, **open dir** opens its directory and **details** shows its metadata and tracks. Esc or the close button closes the details and keeps the selection. Created dates in the CLI and web details are shown in UTC.

The **starlog** is a scratchpad session: the ☆ on an album (top right, on hover) adds it, ★ takes it out again; albums in the starlog keep their ★. It is always first in the session lists (web app and alt-s), can't be renamed, and **clear** in the session list empties it. Otherwise it is a session like the others: open it, add to foobar, or move its albums into a proper session with **add to…**. In the CLI it is listed while it has entries.

In the CLI, c-s stores the list shown, or the marked entries, in a new or existing session.

Sessions store album IDs. If one no longer exists when adding to foobar (e.g. after a folder rename), it is looked up by artist, album and year; a unique match replaces it in all sessions. Albums that can't be added are reported.

**Sessions** in the header lists all sessions: click one to open it (own address, so bookmarks and the back button work), or rename / delete it. Changes are saved at once and shared with the CLI. A list already open in the CLI is not updated, though: reload it there (alt-left, or alt-s for the session list).


### Technical notes

* Focus on multiprocessing and speed / responsiveness. Memory footprint thus is rather high, but there won't be major problems with memory leaks.
* Some exceptions may result in hanging processes (should be less of an issue as of version 0.2.6). In such case, kill the process via task manager, and fix the issue.
* prompt_toolkit/InquirerPy isn't perfect. As for console host on windows, default cmd (https://math.berkeley.edu/~serganov/ilyaz.org/software/fonts/) / Windows Terminal (Consolas) work best, while conemu performed very poorly in my tests. You may try turning off fuzzy prompts and simplifying in general.
* [Special keys](https://python-prompt-toolkit.readthedocs.io/en/master/pages/advanced_topics/key_bindings.html#list-of-special-keys)


### Future plans, pending features & issues

* Feature: Dynamic sessions
    * Store originating queries and implement automatic updates.

* Bugs / Known issues
    * Minimal exception handling (py-sonic errors not dealt with yet)


### Acknowledgements

* A modified version of [py-sonic](https://github.com/crustymonkey/py-sonic) is included.
* [InquirerPy](https://github.com/kazhala/InquirerPy)


### License

foosonic is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version.
foosonic is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.
You should have received a copy of the GNU General Public License along with foosonic. If not, see <http://www.gnu.org/licenses/>
