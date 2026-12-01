# Media library playout

The Sources page has a **Media Library** view for playing finished files to master.
The first collection is TV-Thing's recordings folder. More folders can be added as
extra roots. Files play through the same worker and master path as live sources.

## Browse

Since November 30 (`static/ui/library.js`) the library is a browser. Its **collections** (the
roots: TV Recordings, Jellyfin TV, Cab Rides) are tabs, with **All**. Each collection's shows,
programmes and folders are **tiles**, each with a still from one of its files and its count
(*Seinfeld · Jellyfin TV · 9 seasons · 174 episodes · 66 h*). The tile with something on master
says **On air**; one with a file cued says **Cued**. Pressing a tile opens it below the tiles
(remembered in this browser, one per collection):

- a show has its **seasons as tabs** (*S6 · 24*, the season on air marked, and **All**), then
  its episodes in order. Each row has a still a third of the way in, the episode code and name
  read from the file name (`Seinfeld.S06E14.The.Understudy.DVDRip.x264-DiGG.mkv` is **6×14 The
  Understudy**, a double episode is **7×21–22**), its length, size, and its ad breaks on a
  little bar;
- a programme TV-Thing recorded (*Jeopardy!*) lists its recordings newest first, by day,
  channel and time;
- a folder (a cab ride region) lists its files by name.

Every row has **▶ Play now**, **+ Add to queue** and **⋯** (part of the file, schedule for
later), and a show's episode has **+ Ads**, which opens its ad-break strip as before. An open
group has **🎲 Surprise me** (a random file from the season shown, into the Play now dialog)
and **+ Add N to queue** (the season or group in order; recordings oldest first). Search
( / ) lists every file it matches, by group, the first 150.

Episode names come from `library.describe_episode`; items carry them as `episode: {series,
season, number, last, name}` and labels (Up next, the tally) use them. A file name without
`SxxEyy` keeps its title.

Stills come from `GET /v1/sources/library/frame?id=<item id>&t=<seconds>&w=<160|320|480|640>`
(`library.Frames`): one ffmpeg seek per still, two at a time at nice 15, kept in
`state/library-frames/` while the file is unchanged (the oldest go past 30,000). Rows load
theirs only as they come near the screen.

Before November 30: open **Media Library** in the source list. Files are grouped by folder. TV-Thing
recordings are listed newest first, with their title, channel, air time and
duplicate marker (`(2)`, `(full)`). Other folders are listed in episode/name order.
Search matches titles, folders, channels and file names.

Since October 20 a folder of recordings (*TV Recordings · 58 files*) is closed until opened,
like a show. Inside, a programme recorded more than once folds together (*Jeopardy! · 12
recordings*, with its own **+ Add all to queue**), where its newest recording would be; one
recorded once is a row of its own. Folds are remembered and open by themselves as for shows
(below).

Shows (a root with ad breaks: Jellyfin TV) are listed by show, then season, each closed until
opened (*How It's Made · 21 seasons · 255 episodes*, then *Season 2 · 13 episodes*, with
**+ Add all to queue** on each season). What you open or close stays that way in this browser.
Left alone, a show and season open by themselves while one of their episodes is on air, cued,
or has its ads strip open. A search opens everything it finds.

Only finished files are listed. TV-Thing writes a recording as `*.part` and renames
it into the folder when complete, so a recording in progress does not appear. The
web app checks each file once with `ffprobe` in the background and caches the
result in `library-cache.json` beside the queue. A file is re-checked when its
size or modification time changes. Master needs both video and audio, so files
without one of them are shown with the reason and cannot be played.

## Play

- **+ Queue** is the only way to put a file on air (since September 30). With nothing
  from the library on master it defaults to **Now**: the file goes to the front of Up
  next and plays from the beginning. While a file is on air it defaults to **When the
  current recording ends**.
- Up next checks that the file decodes, then parks it paused at its start. TV-Thing
  recordings begin with about 1.6 seconds of audio before the first video frame. The
  cue skips that audio-only lead-in (up to 5 seconds), so a take or back-to-back cut
  gets picture and sound at once. Files are independent of the
  tuners and the Roku: preparing a file never interrupts what is on air.
- While a file is on air, the master notice shows position / length and a
  progress bar. Every file plays to its very end. Then the [station ID](station-id.md)
  plays, and master returns to the test card, unless a queued file is cued to follow. A cued
  file follows the ID and starts from its first frame.

Up next shows **Then · OFF AIR · test card** after the last file when nothing is scheduled before it ends.

## Part of a file, and seeking on master (November 30)

**Part of a file.** The Play now dialog of a library file (▶ Play now, or ⋯) has **Plays**: a
**From** and a **To**, each with the file's picture there, on a bar the length of the file
with the show's ad breaks marked. Drag either handle (or press on the bar: the nearer handle
comes), type a time (`12:30`, `1:02:03`), or nudge ±5 s. **Whole file** puts it back. Play now,
Add to queue and Schedule for later all send the part in the target: `start` and `end`, seconds
into the file (`library.library_target`: at least 10 s long; an end at the file's own end is
dropped). The worker cues the file at `start` (after the audio-only lead-in rule) and ends it at
`end` as if the file stopped there: the station ID, the next file and Up next follow as at a
file's end. A show's breaks before `start` are passed; those after `end` never come. Up next
counts only the part's length, and labels say *3:00–15:34 of 22:10*.

**Seeking on master.** While a library file is on master, the Sources page shows the
**transport** at the top: the file's picture where it is (every 10 s), its position, time left
and when it ends, and a scrub bar the length of the file. Hovering the bar shows the picture
under the pointer; let go to move master there. **−5m −30s +30s +5m** step from where it is
(quick presses gather into one move), **⏮ Top** goes back to the start of the part, and
**Next** plays the following episode or file (into the Play now dialog) or **+ Queue it**.
The keys: ←/→ 10 s, Shift 60 s, Page Up/Down 5 minutes, Home the top.

A seek is `POST /v1/master/seek` with `{"seconds": <into the file>}` or `{"by": <seconds>}`. The
worker makes it on its own loop (`master_worker._seek_step`) with the freeze and thaw an ad
break uses: the picture holds for a moment while the file moves under it, so master's timeline
never jumps and the publisher stays the same. Everyone watching sees the jump. A seek lands at
least 3 s before the end (of the part). A show's break plan starts again from the new place:
breaks after it are to come, those before it passed. Refused (`{"accepted": false, "reason"}`)
with no library file on air, and while a show is in one of its ad breaks.

## Until it ends: the schedule waits (November 30)

On 2026-11-30 at 20:00 the Flyers game, due on the Schedule, cut a Jeopardy! recording put on
with Play now: a recording only filled time. Now the Play now and Add to queue dialog asks a
recording how long it plays, as it asks a live source (**+ Add to queue** opens it too):

- **It ends** (the default): `until: {"kind": "end"}`. Once on, the file holds master like a
  game: shows and games due meanwhile wait (a game then joins in progress, through
  `programming.take_back`), and only a show of higher priority cuts in.
- **A time**: until then, or when it ends, if sooner.
- **The schedule's next show or game**: no `until`, as before: it fills time and whatever is
  scheduled next cuts in at its start.

A file already on air can be held the same way: Up next's **Set end time** offers **When the
file ends** for a library file. Schedule for later sends the same choice.

The queue (`source_queue.hold_for`, `_hold_step`) keeps `end: true` on the hold and lets go once
the file has been seen on master and then is not (it ended, and the station ID or the next file
followed). That rule covers any hold on a library file, a time included: a file that ends early
is not taken for a dropped feed and put back on from its start. A hold until its end has the
12-hour limit a game has. The projection (`playback.py`) draws a held file, on air or queued, as
holding: the shows behind it wait.

## Queue

**+ Queue** on a file opens the composer with **After what is on air · fills time**
selected while a file is on master, else **Now**. **At time** is also available.
**Queue all in order** adds a whole folder, oldest recording (or first episode)
first, skipping files that cannot play.

Since September 30, *After what is on air* entries **fill time** around the timed
rundown. They play in order, back to back, whenever master is free: the test card
is up, the file on air ends, a game goes final, or the schedule reaches OFF AIR.
While a live channel or a game owns master they wait. A timed live entry (a
schedule block or show starting on time, or one queued at a time) cuts in at its
start even when recordings were queued ahead of it, and the recordings pick up
again at the next gap. The cut recording is not replayed. A schedule block that is
already under way when master frees up (for example after a game ran long) gives
way to them. See [what follows a game](source-queue.md#games-and-recordings-september-30).
The same condition can be chosen for a TV or Roku entry while a recording is on air.

The first waiting recording is cued early and armed behind the on-air file. The worker cuts to the cued file at the end of the current one:

- it starts the next file 0.4 seconds early, so its first frames are ready at the cut;
- the cut happens without fallback and on the same publisher;
- the queue then marks the entry taken without preparing it again.

*At time* library entries are also cued within five minutes of release.

Pausing the queue disarms the cue, so the next file will not start by itself. It
stays prepared for an explicit take, and is cued again on resume. After a restart,
the worker starts on fallback and nothing is replayed. Cued entries are cued again.

## Ad breaks for shows (October 20)

Shows from Jellyfin can play with **ad breaks spliced in**: the file pauses at each of its act
breaks, My ads (and station promos) play over it, and then the show goes on. This is only for
a folder set up for it (`"ad_breaks": true`, the **Jellyfin TV** root), never TV-Thing's
recordings, whose breaks were cut out live.

**On the Media Library page**, a show's row has **+ Add ads** beside Play and Queue. It opens a
strip under the row:

- **Each break**: how long each break runs, 0:15 to 3:00 in 15-second steps (remembered for
  the next show). Ads play one after another until the show is back. The show waits for the ad
  on air when the time is up if it ends within 15 s; otherwise that ad is cut. There is never
  black at the end of a break: if an ad ends before the show is back, the next one starts and is
  cut where the show comes back.
- **Scan for ad breaks**: finds the breaks in this file (about half a minute) and says how many
  there are and where: *3 ad breaks · at 5:48, 11:00, 16:35*. Nothing is ever scanned on its
  own. What a scan found is kept in `library-cache.json` until the file changes; **Scan again**
  repeats it.

With Add ads on and breaks found, **▶ Play** and **+ Queue** (and the **More** dialog) put the
show on with them. Up next shows *Recording · 21:56 · ad breaks of 1:00*, and counts the breaks'
time when it works out when a recording ends. While the show is on air, its row says how many
breaks are done and when the next one is. Until a scan has found breaks, Play and Queue put the
show on without ads.

**How the breaks are found** ([library_breaks.py](../roku_stream/library_breaks.py)). A show
made for commercial TV fades to black *and* goes silent at the same moment at each act break;
an ordinary cut keeps its narration or music going, so it never counts. The scan listens to the
whole sound track for quiet moments (seconds), then decodes only a couple of seconds of picture
around each one to check for black. Fades less than 45 s apart are one transition (the fade,
the show's "How It's Made" return bumper, the next product's title), and the break goes at the
first. None in the first or last 90 s (the open and the credits), except a long fade to black
(1.5 s or more), which can be a break anywhere but the first and last 20 s: a sitcom breaks
after its cold open and before its tag. About one break every 7 minutes (3 in a half hour),
picking the transitions nearest even spacing, at least 2.5 minutes apart. Some files (Season 31's
web copies) still have the network's ~6 s slugs of black and silence (4 s or more): those are the
breaks exactly, and the show plays on from the end of the slug's black.

Checked on six How It's Made episodes from seasons 1, 2, 10, 15, 21 and 31: every one got 3
breaks, at about 5:45, 11:00 and 16:00-16:35, each at the end of a segment just before the
return bumper. Seinfeld's DVD rips hold 2-4 s of black and silence at each of its three
original breaks (after the stand-up, mid-episode, before the closing stand-up); until
October 21 the 90 s rule and a 2 s slug left each episode one break. Checked on episodes from
seasons 1, 3, 4, 6 and 9: three each, How It's Made unchanged.

**Jeopardy! with VizelVision's ads (November 10).** The ad stripper
(`~/scratch/ad_detection/strip_watch.py`, run by `strip-ads.path` whenever a tape lands) cuts the
ads out of each Jeopardy! tape as `... (no ads).mp4`, with a `.json` of the stretches it kept. It
then files every such tape into Jellyfin's TV folder as `Jeopardy!/Season 43/Jeopardy! -
2026-10-14.mp4`, its `.json` beside it, as hard links (no second copy on the disk). There they are
a show of the Jellyfin TV root like any other, and Jellyfin lists them by air date. No scan is
needed: where a show's file has the stripper's `.json` beside it, its breaks are where one kept
stretch meets the next, so they are read as soon as the file is probed, unasked (about two
seconds: each is moved onto the two or three frames of black at the join). *Add ads* then plays
My ads exactly where the station's ads were. `strip_watch.py --jellyfin` files without stripping
anything. Jeopardy!'s seasons begin in September (2026-27 is Season 43).

**On master** ([master_worker.py](../roku_stream/master_worker.py)): 15 s before a break the
first ad is cued (any length, unlike a wait fill's), 2 s before the file is told where to stop,
and from the break's frame nothing more is passed on; the file freezes on that dark frame and
the [wait fill](my-ads.md#filling-a-wait)'s machinery shows the ads full frame over it. While
it waits, the file stays paused on the next frame (it does not decode on). At the break's length
on master's input side (or where the ad then on air ends, if within 15 s), the file seeks to
the break's resume point and plays on, with an unbroken timeline; what airs is the programme
delay (13 s) behind, and the ads carry on over it until the show's first frame airs. With none
of My ads or promos able to play, the break is skipped.

**Leaving a show mid-break** (October 22). A timed entry in Up next (a show set for 2:30, say),
and the station ID 30 s before it, wait for the ad on air to finish instead of cutting it: the
cut lands where that ad ends (`ad_break.fill_land`), no other ad starts after it, and the show
does not come back in between. Since what airs is 13 s behind, the ad that counts is the one
that will be on air when the cut airs: the one on air now, or the one cued after it. At most
90 s (`CUT_WAIT_MOST`); an ad running longer is cut as before, and so is the card. Up next's
take stays under way while it waits (its operation pending, `take_waits_for_ad` in master's
status; the ID's wait is `ident.waits_for_ad`). A take by hand, a fallback, and live TV and
recordings (ad mute over real ads, no spliced breaks) cut at once.

Fixed on the first evening (October 20): the end of a break was decided on what aired, so the
show came back a programme delay late and the held black frame filled 5-10 s; and the paused
file decoded on in the background during a break, reached its end, and "ended" (the station ID,
then the test card) as the break closed. Plays are logged with `programme_break: true` ("in a show's ad break"
on the My ads page).

**Sound tracks.** Jellyfin's files can carry a dozen dubbed tracks, Bulgarian first. A file in
a root with ad breaks that has more than one is decoded with `uridecodebin3`, which plays only
the picture and the English track (else the first). TV-Thing recordings decode as before.

## Configuration

```json
"library": {
  "enabled": true,
  "roots": [
    {"id": "tv-recordings", "name": "TV Recordings", "path": "/mnt/sda1/media/TV Recordings"}
  ]
}
```

- `id`: lowercase letters, digits and hyphens. It is the first part of every item ID
  (`tv-recordings/Jeopardy! - 7.1 WJLA - 2026-09-23 1930.mp4`) and is saved in queue
  entries, so keep it stable.
- Add a root per folder, for example `{"id": "movies", "name": "Movies", "path": "/mnt/sda1/media/Movies"}`.
  Folders are scanned recursively, up to 8 levels deep and 20,000 files, skipping
  hidden files and folders.
- Listed extensions: `.mp4 .m4v .mkv .ts .mov .webm .avi .mpg .mpeg`.
- `ad_breaks` (default false): the root's files can be scanned and queued with ad breaks
  (above). The Jellyfin TV root is
  `{"id": "jellyfin-tv", "name": "Jellyfin TV", "path": "/mnt/sda1/media/library/tv", "ad_breaks": true}`.

Both the web app and the worker read the same `library` block. Restart
`vizelvision-stack.target` after changing it.

## Safety

- The browser and the worker socket accept only item IDs, never paths or URLs.
- An ID is resolved inside its configured root. `..`, hidden components and absolute
  paths are refused, and a symlink that leads out of the root is refused at play time.
- Files are only read. The library never erases or renames anything.

## API

- `GET /v1/sources/library/programs`: `roots` and `items` (`id`, `title`, `channel`,
  `aired`, `variant`, `collection`, `bytes`, `duration`, `playable`, `reason`, `probe`).
- `POST /v1/master/prepare` with `{"source_id": "library", "channel_id": "<item id>"}`,
  then `POST /v1/master/take` with the `prepared_id` returned in status.
- `POST /v1/queue` with `{"target": {"source_id": "library", "channel_id": "<item id>"},
  "release_type": "after_current"}` (or `at_time` with `run_at`). A show adds
  `"ad_breaks": <seconds>` (15-180, steps of 15) to the target, once a scan has found breaks.
- `POST /v1/sources/library/scan` with `{"channel_id": "<item id>"}`: scan a show for ad breaks.
  Items of a root with ad breaks carry `ad_breaks: {state (not_scanned | waiting | scanning | ok |
  none | failed), at: [seconds], slugs, reason, scanned}`. On air, `break_plan` says how its
  breaks are going (`count`, `aired`, `skipped`, `state`, `next_at`, `left_seconds`).
- A library target may carry `start` and `end` (seconds into the file): part of it.
- `until: {"kind": "end"}` on `POST /v1/queue` (or `POST /v1/master/hold`) holds master while a
  library file plays to its end; refused for a live source.
- `POST /v1/master/seek` with `{"seconds": n}` or `{"by": n}`: move the library file on air.
- `GET /v1/sources/library/frame?id=<item id>&t=<seconds>&w=<160|320|480|640>`: a JPEG still.
- `GET /v1/master`: an on-air or prepared file has `media: {position_seconds,
  duration_seconds}`; playing a part, `duration_seconds` is its end, and `file_seconds`,
  `start_seconds` and `end_seconds` say the rest. A prepared file cued behind the on-air one has `after_input_id`.
  `last_completed` records the last file that ended, plus `next_input_id` when
  master cut directly to the next file.

## Validation

- `tests/test_library.py`: ID confinement and symlink refusal, name parsing, probe
  cache, file take/end/armed-cut/disarm behavior in the worker, and queue +
  coordinator cueing, arming, reuse and pause.
- `tests/library_integration.py [--hd] [--real FILE]`: real GStreamer worker and
  isolated MediaMTX. A cued file waits at 0.0 s, take starts at ~0.1 s, the armed
  second file cuts in automatically at ~0.4 s on the same publisher, and the last
  file ends on fallback. `--real` also plays 20 s of an actual recording. A 720p run
  on the Jeopardy recording played at a steady 30 fps.
- `tests/browser_ui_sources.cjs /path/to/playwright`: the collections, tiles and seasons, a
  recording's Add to queue body, add-all in order (oldest first), the From and To of a part,
  the transport (steps gathered into one seek, a seek where the bar is let go, the next
  episode), search, and phone width.
- `tests/test_library_part.py`: part targets and their checks, the projection's length,
  episode names, the worker's seek (freeze then thaw, `by`, the end margin, the latest wins,
  refused in a break, a show's break plan again from the new place) and stills.
- `tests/library_part_integration.py`: real GStreamer worker and isolated MediaMTX (x264, no low
  rendition: the default low one publishes to production's MediaMTX). A part 10–20 s cues at
  10 s and completes after 10.1 s; a whole file seeks to 30 s and back by 20 s to 12 s, plays
  on, timestamps never backwards, the same publisher throughout. Up next's OFF AIR row after the last file is drawn by
  `static/ui/queue.js`.

- `tests/test_library_breaks.py`: picking breaks, scanning only when asked and keeping the
  result, the break of a set length, and the worker's prime/arm/hold/play on; with the system
  Python for the GStreamer parts. `tests/library_breaks_integration.py FILE --scan` plays a real
  show through its first break (run as a user who can read the file). On S02E02 (12 tracks) it
  played the English one, held a black frame and played on with no gap over 113 ms; on
  S31E01 it skipped the slug's remaining black.

Not covered yet: previewing a file in the browser before playing it (the stills stand in),
audio-only files, and adding library files to Schedule shows.
