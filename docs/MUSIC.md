# The music of SQL Witch

Seven pieces, all synthesised by `tools/make_music.py` with the Python standard library: five
battle themes, so two fights in a row do not sound alike, one danger theme for when Ada is
nearly dead (the same battle, suddenly faster and more aggressive), and the first adaptive
piece, Hearth Evening, written as stems that the game fades in and out with the moment. Every
file is generated the same way each time (byte for byte), and every piece is also written as a
MIDI file for a human composer:

```bash
python -m tools.make_music                        # write everything (and the MIDI files)
python -m tools.make_music --only lantern         # write one
python -m tools.make_music --only hearth_evening  # one stem piece: six .ogg stems
python -m tools.make_music --midi                 # only the MIDI files
python -m tools.make_music --sheet                # print the score sheets below
```

Stems are encoded to Ogg Vorbis with `ffmpeg` when it is installed (a tenth of the size of WAV);
without it, or with `--wav`, they stay WAV. The game plays either.

## The rules every track follows

- **No C#, D#/Eb or G#/Ab.** The typing sounds play C major pentatonic on every keystroke, and
  those three pitches would clash with them. Each piece stays in one key signature, from one
  flat to one sharp, and cadences modally (bVII to i, or v to i), with no harmonic-minor leading
  tone. That restriction is also what makes it sound medieval rather than classical.
  `tests/test_music.py` checks the note data of every track.
- **Medieval idiom.** A drone on the tonic and fifth, melodies doubled in parallel fourths or
  fifths (a tritone is turned into a perfect interval), dance metres (6/8, 3/4 with hemiolas,
  a march), grace notes, call and response.
- **Form.** 60 to 80 seconds before the loop: intro (drone and rhythm), the theme, the theme with
  a second voice, a contrasting section, a thin bridge (drone and a solo), the fullest statement,
  a turnaround. Voices enter and drop out; that is where the dynamics come from. Every bridge is
  the quietest part of its piece, every last statement the loudest.
- **Mix.** Each group of instruments is set relative to the lead: plucked strings -8 dB, bass
  -9 dB, percussion -8 dB, bells -9 dB, drone -15 dB. Every instrument is first brought to the
  same loudness, so "velocity 1" means the same thing on a recorder and a shawm. Every battle
  theme is mastered to the same loudness (-18.8 dBFS RMS); the danger theme is a little louder
  (-18.1 dBFS), so the fight feels like it escalates.
- **Seamless loops.** Rendering is circular: what still rings after the last bar (a lute note,
  the echo) is added to the first bars. The jump at the seam is no bigger than the steps the
  music already makes around it.

## The instruments

| Instrument | How it is made | Used for |
|---|---|---|
| Lute, harp | Karplus-Strong: a burst of noise circulating in a tuned delay line (an all-pass filter fixes the fraction of a sample) | arpeggios, ostinatos, the plucked bass, solos in the bridges |
| Recorder | a nearly pure wavetable, slow attack, delayed vibrato, breath and a "chiff" of noise at the start | the singing lead |
| Shawm | a narrow pulse rich in middle harmonics (nasal), two voices 5 cents apart, softened by a low-pass | the bold lead, the answering voice |
| Fiddle | a band-limited sawtooth with a body resonance, vibrato, bow noise | the dancing lead of the Estampie |
| Hurdy-gurdy | many harmonics, two voices 4 cents apart, a slow swell (it trembles in the danger theme) | the drone under everything |
| Tabor, field drum, tambourine | a falling sine "thump" plus filtered noise for the skin, the snares or the jingles; rolls of four strokes | the pulse, fills at the end of every section |
| Bell | a sine with inharmonic partials (2.76, 5.4, 8.93), each fading at its own speed | the magic colour, used sparingly |
| Heartbeat | a muffled low thump, twice, racing | the opening of the danger theme |
| Choir | an "ah" wavetable (the fundamental and two vowel formants), slow attack, two voices 7 cents apart | the humming chords of the Hearth |

## Where each piece plays

`assets/audio/sounds.json` decides, not the code. An entry lists several files; each battle
picks one with the game's visual random generator (never the battle's, so the same seed always
replays the same fight), and never the one that played just before.

| Entry | Plays |
|---|---|
| `dummy` (the tutorial) | Lantern over Codd, the calm one |
| `slime` | Glade Jig, Estampie of Sparks, Lantern over Codd |
| `knight` | The Filter Keep, Saltarello of the Spire, Estampie of Sparks |
| `battle` (any other fight) | all five |
| `danger` | Last Candle |
| `classic_slime`, `classic_knight` | the two original chiptunes, kept for comparison |

**The danger switch.** When Ada's HP bar (as shown, after the narration has caught up) drops
below a quarter, the battle theme fades out and pauses while Last Candle fades in (600 ms each
way). When the bar climbs back above 35%, Last Candle fades out and the battle theme resumes
where it was paused. The gap between 25% and 35% keeps it from flapping. Staying low never
restarts it; leaving the battle stops everything; the tutorial never plays it; F2 still mutes.

## Adaptive music: stems, states, leitmotifs

A piece written as **stems** is kept as one file per group of instruments, all exactly the same
length: `drone`, `rhythm` (bass and percussion), `lead`, `counter` (harp, lute), `bells` and
`choir`, in `assets/audio/stems/<piece>/`. The game starts them in the same frame on six reserved
mixer channels and loops them; because they are equally long they stay sample-aligned forever.
Added together at full volume they are the whole piece (they share one master gain), so the
mix you hear at full gain is the mix the score sheet describes.

A **music state** is a volume per stem. `data/music.json` holds them, and you change the music's
behaviour there, never in code:

- `pieces`: each stem piece, its folder, its stems, its bar length in milliseconds and its
  number of bars (the generator's score decides those; a test checks they agree).
- `states`: a gain from 0 to 1 per stem, and `fade_ms`, how long the cross-fade lasts. A change
  of state always starts on the **next bar line**, so a stem never swells mid-phrase. A state can
  instead be a battle theme (`"theme": "theme"` or `"danger"`, the switch below), a short sound
  (`"sting": "victory"`), or `"compose": true`, a place kept for music not written yet (it
  leaves whatever is playing alone).
- `contexts`: how the game chooses. Each rule has an `enter` and a `leave` condition in the
  same little language as the dialogue scripts (`hp < 0.25`, `integrity == damaged`,
  `time == night`, `reading`). A state is entered when `enter` holds and kept until `leave`
  holds; the gap between the two keeps the music from flapping. The first rule that applies
  wins, and the `default` plays otherwise.

What each context can test:

| Context | Names | Where it is asked |
|---|---|---|
| `battle` | `hp` (Ada's HP bar, 0 to 1, as shown), `integrity` (`intact`, `altered`, `damaged`, `broken`), `fatigue` (`rested`, `tired`, `exhausted`, `spent`) | every frame of a battle |
| `hearth` | `time` (`dawn`, `day`, `dusk`, `night`), `reading` (a letter is open) | entering the Hearth, opening a letter |

A script can also set a state directly with a stage direction: `[music letter]`. A name that is
not a state is still a theme of `sounds.json` (`[music knight]`), as before.

| State | Plays now |
|---|---|
| `hearth_evening` | Hearth Evening, everyone (the choir a little back) |
| `hearth_night` | the rhythm gone, the lead faint, the choir and the drone forward |
| `letter` | the recorder and the drone alone, a breath of choir |
| `battle_calm`, `battle_tense` | the battle theme (they differ once battle stems exist) |
| `battle_danger` | Last Candle (the danger switch) |
| `battle_victory_sting` | the victory sound |
| `battle_defeat_sting` | the defeat sound (prompt 12) |
| `explore`, `revelation`, `finale_direct`, `finale_doubt` | not composed yet |

**Memory.** The mixer runs at the files' own rate (22.05 kHz) so that no resampling touches the
loop seams; a stem takes about 5.3 MB a minute once decoded, so the Hearth's six stems hold
about 36 MB while it plays. They load the first time the Hearth is entered (about half a
second) and stay loaded.

### Leitmotifs

Each companion, the family, the Automaton and NULL have a short motif, in `data/motifs.json`,
written in the score tokens below (`-` holds the note before, `.` is a rest, one token per
eighth note; bars are separated by `|`). A piece quotes one with `motif("marta")`, so changing
the motif in the file changes every piece that quotes it. They are the hand-over for a human
composer: the note names are all there is.

| Who | Notes | Key, metre | What it says |
|---|---|---|---|
| Marta Quill | A4 C5 D5 F5 E5 C5 | F Ionian, 3/4 | a quick climb that turns back on itself, like a hand checking the same shelf twice |
| Sam (the letters) | F5 - A5 G5 - F5 \| C5 - - - - . | F Ionian, 3/4 | a small rising question, and a long held answer (the family waits) |
| Brother Ottokar | G3 A3 C4 A3 G3 - - . | G Mixolydian, 4/4 | low and plain, a chant that will not hurry |
| Juno Vale | D5 F5 A5 G5 F5 D5 E5 - | D Dorian, 4/4 | an arpeggio thrown upwards, then a careful step down |
| The Automaton | C5 C5 G5 G5 C5 C5 G5 - | C Ionian, 4/4 | a perfect fifth repeated like a piston: perfect, and empty until someone edits it |
| NULL | D4 . . A3 - - . . | D Aeolian, 4/4 | a falling fourth and silence: the missing notes are the motif |

Hearth Evening quotes Marta (bars 11-14, on the fiddle) and Sam (bars 15-18, on the recorder).
The finale pair will be built from the Automaton's and NULL's motifs, with the companions'
quoted over them.

### MIDI for a composer

Every piece is also written to `assets/audio/midi/<piece>.mid`: a type-0 Standard MIDI File at
480 ticks per quarter, with the tempo, the metre and the title, one General MIDI program per
instrument (recorder, oboe for the shawm, violin, nylon guitar for the lute, harp, acoustic
bass, bagpipe for the hurdy-gurdy, tubular bells, choir "aahs") and the percussion on channel
10. Open it in any sequencer, rearrange it with real instruments, render the stems to `.ogg`
files with the same names and the same length, and drop them into the stem folder: the engine
does not care how they were made.

## Score sheets

### Glade Jig

D Dorian, 6/8, dotted quarter = 126. 66 bars, 62.9 s. File: `theme_glade_jig.wav`. MIDI: `midi/glade_jig.mid`.

**Motif:** D5 A4 D5 E5 | F5 E5 D5 C5 (a hop down a fourth and back, then a falling answer)

| Role | Instrument |
|---|---|
| lead | recorder (A'' adds a second recorder a fourth below) |
| accompaniment | lute arpeggios; lute bass on the beats |
| bed | hurdy-gurdy drone on D and A |
| percussion | tabor, tambourine |
| colour | bell on the strong bars of the last section |

| Bars | Section | Who plays | What the listener should feel |
|---|---|---|---|
| 1-6 | intro | drone, tabor; lute arpeggios from bar 3, bass from bar 5 | a clearing wakes up: something is about to start dancing |
| 7-14 | A | recorder states the motif over lute, bass and tabor | the tune arrives: cheeky, light on its feet |
| 15-22 | A' | recorder with a new ending; tambourine joins | the same tune, a little bolder, reaching higher at the end |
| 23-30 | B | recorder high, lute bass walks, tambourine shakes | a change of light: brighter, in F major, singing more than dancing |
| 31-38 | B' | B again, climbing to C6 at the end; drone returns | lifted up: the phrase climbs and hangs on A, unresolved |
| 39-46 | bridge | drone and a lute solo (the motif slowed down); soft tabor | a breath: the dance stops and the lute remembers the tune |
| 47-54 | A'' | fullest: two recorders in fourths, lute, bass, tabor, tambourine, bells | everyone dances: the tune at its fullest |
| 55-62 | A''' | the varied answer, with fourths and bells; tabor fill | a last flourish up to C6, then home to D |
| 63-66 | turnaround | lute on C then D, drone and tabor alone | the dance winds down to the drone it started from, and begins again |

### The Filter Keep

D Aeolian, 4/4 march, quarter = 104. 30 bars, 69.2 s. File: `theme_filter_keep.wav`. MIDI: `midi/filter_keep.mid`.

**Motif:** D5 . . A4 D5 . F5 | E5 D5 C5 A4 (a dotted call up the D minor chord, then a step down)

| Role | Instrument |
|---|---|
| lead | shawm, doubled a fifth below from A'' on |
| accompaniment | lute strumming on the beats; lute bass in halves |
| bed | hurdy-gurdy drone on D and A |
| percussion | field drum: bass drum, snare, rolls at every section end |
| colour | bell on the downbeats of the last section |

| Bars | Section | Who plays | What the listener should feel |
|---|---|---|---|
| 1-2 | intro | drone and field drum alone, a roll into the theme | the gate of a keep: armour clinks, something solemn approaches |
| 3-10 | A | shawm alone states the motif over lute, bass and drum | a proud call, plain and confident |
| 11-18 | B | shawm high in F major; lute arpeggios instead of strums | the banners lift: brighter and higher, ending on a question (A minor) |
| 19-22 | bridge | drone and a low recorder alone; a short roll at the end | the hall goes quiet before the last charge |
| 23-30 | A'' | fullest: shawm doubled in fifths, strums, bass, drone, drum, bells | the whole garrison marches: heavy, proud, unstoppable |

### Estampie of Sparks

G Mixolydian, 3/4, hemiola in bars 3-4 of every phrase, quarter = 152. 56 bars, 66.3 s. File: `theme_estampie.wav`. MIDI: `midi/estampie.mid`.

**Motif:** G5 B5 D6 | C6 B5 A5 G5 (a leap up the G chord, then a dancing fall)

| Role | Instrument |
|---|---|
| lead | fiddle (A'' adds a recorder a fifth below) |
| accompaniment | harp arpeggios; lute bass on the hemiola accents |
| bed | hurdy-gurdy drone on G and D |
| percussion | tabor, tambourine on the busy sections |
| colour | bells on the high points |

| Bars | Section | Who plays | What the listener should feel |
|---|---|---|---|
| 1-4 | intro | drone and tabor; harp arpeggios from bar 3 | sparks crackle: a bright courtyard, a dance about to begin |
| 5-12 | A | fiddle states the motif over harp and tabor | a heroic leap and a whirling fall: bright and sure |
| 13-20 | A' | fiddle again; tambourine joins; bells on the peaks | the dance gathers dancers |
| 21-28 | B | fiddle lower, in C; harp thins to the beats | a turn of the dance: warmer and lower, ending open on D |
| 29-36 | bridge | drone and harp solo (the motif slowed down) | the dancers catch their breath; the harp hums the tune |
| 37-44 | A'' | fullest: fiddle with a recorder a fifth below, harp, bass, drone, tabor, tambourine, bells | everyone in the ring at once |
| 45-52 | B' | fiddle and harp, tambourine shakes | the last turn of the dance |
| 53-56 | turnaround | a cadential hemiola on fiddle, then drone and tabor | a bow to the partner, and the dance starts over |

### Lantern over Codd

E Aeolian, 4/4, half-time drum, quarter = 92. 26 bars, 67.8 s. File: `theme_lantern.wav`. MIDI: `midi/lantern.mid`.

**Motif:** E5 . G5 F#5 | E5 D5 B4 (a lifted third that sinks back, like a held breath)

| Role | Instrument |
|---|---|
| lead | recorder (soft, singing; A'' adds a second one a fourth below) |
| accompaniment | harp ostinato in eighths |
| bed | hurdy-gurdy drone on E and B |
| percussion | tabor in half time (dum on 1, rim on 3) |
| colour | bells, sparse, in the bridge and the last section |

| Bars | Section | Who plays | What the listener should feel |
|---|---|---|---|
| 1-2 | intro | harp ostinato and drone | a lantern is lit in the dark: calm, steady, a little sad |
| 3-10 | A | recorder sings the motif; harp; half-time tabor from bar 3 | a quiet resolve: this is worth fighting for |
| 11-14 | B | recorder higher in G major; bells on the downbeats | a glimpse of hope, warmer, ending open on D |
| 15-18 | bridge | harp and drone alone, a few bells | stillness: the lantern flickers, then holds |
| 19-26 | A'' | fullest: two recorders in fourths, harp, drone, tabor, bells | the same resolve, steadier now, and home to E |

### Saltarello of the Spire

A Dorian, 6/8, dotted quarter = 150. 78 bars, 62.4 s. File: `theme_saltarello.wav`. MIDI: `midi/saltarello.mid`.

**Motif:** A5 B5 C6 B5 | A5 G5 E5 (the recorder asks), E5 F#5 G5 F#5 | E5 D5 A4 (the shawm answers)

| Role | Instrument |
|---|---|
| lead | recorder calls, shawm answers; together in fourths at the end |
| accompaniment | harp arpeggios; lute bass |
| bed | hurdy-gurdy drone on A and E |
| percussion | tabor, tambourine, all of it |
| colour | bells on the peaks |

| Bars | Section | Who plays | What the listener should feel |
|---|---|---|---|
| 1-8 | intro | drone and tabor; harp from bar 3, bass and tambourine from bar 5 | the spire's stairs: running steps, quickening pulse |
| 9-16 | A | recorder calls, shawm answers, over harp, bass and tabor | a chase: two voices daring each other |
| 17-24 | A' | the same, with tambourine | faster feet, the same dare |
| 25-32 | B | the leads trade single bars, in G and D | the chase turns a corner: quicker exchanges, brighter |
| 33-40 | B' | B again with tambourine shakes and the drone | breathless, ending open on E |
| 41-48 | bridge | drone, harp solo (the motif slowed down), a quiet pulse | a landing on the stairs: one deep breath |
| 49-56 | A'' | call and answer again over everything | the chase resumes at full speed |
| 57-64 | B'' | B with bells on the peaks | almost at the top |
| 65-72 | A''' | fullest: both leads together, the shawm a fourth below; everything plays | the top of the spire: both voices as one |
| 73-78 | turnaround | a falling cadence, then harp, drone and tabor wind down | a leap back down the stairs, and up again |

### Last Candle

E Phrygian, 4/4, quarter = 176. 28 bars, 38.2 s. File: `danger_last_candle.wav`. MIDI: `midi/last_candle.mid`.

**Motif:** E5 . F5 E5 G5 . F5 E5 | D5 . E5 F5 E5 (a stabbing half step, again and again)

| Role | Instrument |
|---|---|
| lead | shawm attacking, doubled a fifth below; the fiddle answers with nervous tremolos |
| accompaniment | lute hammering E-F in sixteenths; lute bass on every beat |
| bed | hurdy-gurdy drone on E and B |
| percussion | racing heartbeat, field drum and tabor without a pause, rolls into every section |
| colour | bells clashing E against F in the final charge |

| Bars | Section | Who plays | What the listener should feel |
|---|---|---|---|
| 1-2 | alarm | a racing heartbeat, the drone, the lute starts hammering E-F | your heart jumps: the fight has just turned against you |
| 3-10 | assault | shawm attacks the motif over hammering lute, bass and every drum | the enemy presses: fast, relentless, no room to think |
| 11-18 | counterattack | the fiddle takes the motif higher, the shawm stabs back in fifths; tambourine | you fight back, but it is not enough yet |
| 19-22 | breaking point | drums, drone and the fiddle trembling upwards; a long roll | everything tightens: one more hit and it is over |
| 23-28 | final charge | fullest: shawm in fifths, fiddle an octave up, hammering lute, all drums, clashing bells | all or nothing |

### Hearth Evening

*The first adaptive piece. Listen to it before the next one is composed (prompt 11: one piece at
a time). Questions for the team: is the major mode right for the Hearth, or too sweet? Does
Marta's motif sound like her? Should the night state keep a little more of the melody?*

F Ionian, 3/4, a slow waltz, quarter = 80. 30 bars, 67.5 s. Stems: `stems/hearth_evening/` (`drone`, `rhythm`, `lead`, `counter`, `bells`, `choir`). MIDI: `midi/hearth_evening.mid`.

**Motif:** C5 - - F5 - G5 | A5 - G5 F5 (a rising fourth, then a step home: the door opens, someone is back)

| Role | Instrument |
|---|---|
| lead | recorder (the theme, Sam's letter); fiddle (Marta's motif) |
| counter | harp rocking in eighths |
| rhythm | lute bass on each downbeat; a soft tabor in the last section |
| drone | hurdy-gurdy on F and C, very low |
| choir | a choir humming the chords ("ah"), long notes |
| bells | a few bells, like the kettle and the clock |

| Bars | Section | Who plays | What the listener should feel |
|---|---|---|---|
| 1-2 | intro | harp and drone, the choir breathes in | the door closes behind you; warmth |
| 3-10 | A | recorder sings the theme; harp; lute bass; choir | home: nothing has to be solved tonight |
| 11-14 | Marta | the fiddle plays Marta's motif twice; harp; bass | Marta is still tidying, of course; a smile |
| 15-18 | Sam's letter | recorder quotes Sam's motif; bells answer; choir | a letter from home: someone is waiting, and proud |
| 19-22 | bridge | recorder low and slow; the choir fuller; harp; no bass | the fire burns down a little; thoughts of the road |
| 23-30 | A' | the theme again, a second recorder a third below in its second half; soft tabor; bells; everyone | together, at rest, and ready for tomorrow; home to F |
