# Changelog

## [0.4.3] (2026-12-29)

Changes since 0.4.2:
* `-s` also finds albums by keyword, if the server supports it; they are listed in their own section. See the [readme](readme.md#search).
* `-g` / `genre:` look at all genres of an album, not just the first. The album catalog is rebuilt once.
* End jumps to the last entry in lists with songs (was the one before).

## [0.4.2] (2026-12-22)

Changes since 0.4.1:
* Songs are found by their words in any order, across track artist, title and album.
* `-ar` / `artist:` also list an artist's tracks on other albums (compilations, guest spots).
* Accented search words also find the unaccented spelling on the server.
* Searching songs by track artist needs a gonic build from 2026-12-11 or later.

## [0.4.1] (2026-12-21)

Changes since 0.4.0:
* Adding albums repairs broken session IDs after folder renames when the match is unique.
* Failed adds are reported. The web app keeps failed albums selected for retry.
* Web app: `O` opens the album directory.
* c-s (store in a session): **selected** is preselected when entries are marked, **+ new session** is first in the list, and the album list's title shows what was stored.
* Dependencies updated, among them Pillow 13 and click 8.5 (see requirements.txt).

## [0.4.0] (2026-12-18)

Changes since 0.3.1:
* Web app: keyboard navigation and a shortcut help (`H`). See the [readme](readme.md#web-app).
* Web app: **details** for a selected album (metadata and tracks); more compact action bar; selection checkmark in the middle of the cover.
* Album details (CLI and web app): duration in h m s, created date in readable UTC.
* The included py-sonic is updated to 1.2.0.

Fixes:
* `-l` could list more albums than asked for.
* Albums added to the server could be missed by the local catalog.
* Cancelling the mode prompt when adding to foobar now adds nothing.
* Back (alt-left), the filter text and the session lists behave more consistently.
* Remote: gives up after 15 s if foobar doesn't fetch the playlist.
* Web app: the same album listed twice is selected as one; an album unstarred in the open starlog leaves the list.

## [0.3.1] (2026-12-05)

Changes since 0.2.7:
* Combined search: `-s` `-y` `-g` and the new `-ar` work together, also as keywords (`year:` `genre:` `artist:`), with `!` to exclude. `-s` now also matches artist names. Backed by a local album catalog, refreshed weekly (configurable), after `--scan`, or with `-ual`.
* Accent-insensitive search (`altin gun` finds *Altın Gün*).
* History of album lists, like in a browser: alt-left back, alt-right forward.
* Artists picked inside the app (alt-a) show their own albums, then their tracks on other albums (compilations, guest spots).
* Web app: filter field, select all, cover preview on hover, foobar-style action bar, faster loading.
* Web app sessions: open, rename and delete sessions, add albums to a session or a new one, remove albums. See the [readme](readme.md#web-app).
* Starlog: a scratchpad session, filled with the star on each album in the web app; always first in the session lists.
* Web app: cover pop-in beside the album, only once the mouse rests (not while scrolling); can be turned off (`popin` in _config.py). One ⇄ switch in the action bar.
* Faster: connections to the server are kept open (requests up to ~50x faster: searches, adds, covers), faster album search. `requests` no longer needed.
* Cache updates renamed for consistency and combinable: `-ug` genres, `-uar` artists (was `-ua`), `-ual` albums, `-uall` all three. Genre and artist lists are also refreshed after `--scan`.

Fixes:
* Albums or songs with the same name could be missing from search results, genre and artist lists, and sessions.
* Adding to a session could duplicate its songs.
* Genres picked inside the app were cut to the `-l` list size; they are now listed in full.
* The genre and artist lists no longer open with the album list's filter text.
* Remote: compression of the playlist removed, as foobar2000 doesn't support it.
