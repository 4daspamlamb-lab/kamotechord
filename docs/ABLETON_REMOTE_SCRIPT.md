# KamoteKeys Remote Script and Clip Mode

> **FM-1:** everything below applies; where it says "SMK37 Open", choose the **FM-1's own USB or Bluetooth MIDI port** instead. Clip pads are white keys 01-16, Clip Mode is the LFO button, REC is Session Record and HOME + REC is Capture MIDI (see [FM1.md](FM1.md)).

The Remote Script turns KamoteKeys into a two-way Ableton Live controller: an 8 × 2 clip launcher with live LED feedback, plus Start/Stop/Capture/Undo/Redo/Session Record without manual MIDI mapping.

> Tested against a mock Live API (`tests/remote_script`); **not yet tested inside Ableton Live.** Uses the standard `_Framework` API shipped with Live 10.1 – 12.

## Install

1. Copy the folder `remote_script/KamoteKeys` (the folder itself, containing `__init__.py` and `KamoteKeys.py`) to
   - macOS: `~/Music/Ableton/User Library/Remote Scripts/KamoteKeys`
   - Windows: `\Users\<you>\Documents\Ableton\User Library\Remote Scripts\KamoteKeys`
   Create `Remote Scripts` if it does not exist.
2. Restart Live.
3. *Settings → Link, Tempo & MIDI*:
   - **Control Surface:** `KamoteKeys`; **Input** and **Output:** the KamoteKeys port you use (USB `SMK37 Pro Open…` *or* Bluetooth `SMK37 Pro Open_BLE`), the same port for both.
   - In *MIDI Ports*, enable **Track** (and **Remote**) on that input so keys and pads still play your tracks.
4. Press **CHORD** on KamoteKeys: the header shows **LIVE** when the script answers, and the pads show your clips.

Remove any manual MIDI mappings of the KamoteKeys transport buttons; the script now handles them (otherwise actions happen twice).

## Checking that it works

- When Live starts, its status bar (bottom of the window) briefly shows **KamoteKeys Remote Script loaded**.
- In Clip Mode, every pad press shows what happened, e.g. `KamoteKeys pad 3: Bass 3 / clip 1 - launch`, `... - stop`, `... empty slot, track not armed: nothing to do` or `... track 7 does not exist`.
- On the keyboard, the header shows **LIVE** and the pads show clip colours (grey only = no script answering).
- **Most common problem:** the Control Surface row shows Input/Output **None**. That happens when the keyboard's port name changed (for example from "Felucca" under older firmware to "SMK37 Open"). Select **SMK37 Open** for both, and tick **Remote** on the SMK37 Open output port. Live's `Log.txt` shows the current setting as `MidiRemoteScript N [Control Surface="KamoteKeys" Input=... Output=...]`.
- Nothing in the status bar when you press a pad: the script is not receiving the pads (since 0.38 the script uses Live's standard control objects; Log.txt shows `KamoteKeys: first message received from the keyboard` once input arrives). Check that the Control Surface's Input is the port the keyboard sends on (with MIDI OUT = AUTO, that is **USB** whenever USB is connected), and look for `KamoteKeys` in Live's `Log.txt` (macOS: `~/Library/Preferences/Ableton/Live <version>/Log.txt`).
- A launched clip blinks until Live's global launch quantization point (e.g. the next bar), then plays.

Without the script, clip slots can still be MIDI-mapped by hand (⌘M, click a slot, press a pad), without LED feedback.

## USB or Bluetooth: one port for both directions

Live talks to the script on **one** MIDI port. In Preferences → Link, Tempo & MIDI, set the KamoteKeys Control Surface **Input and Output to the same port**: the USB port when the keyboard is on USB, its Bluetooth port when it is on Bluetooth. If the Input is the USB port and the keyboard is on Bluetooth, the script never sees the keyboard (Step Mode keys then reach the track as plain notes); if the Output is a different port, the pads get no colours. To use both, add KamoteKeys twice (two Control Surface rows), one with the USB port and one with the Bluetooth port. Every Live command (play, record, capture, undo, Clip and Step Mode) needs a row on the port you play on: with only a USB row, notes still arrive over Bluetooth but the commands do nothing. Since 0.66 the script leaves Step Mode by itself if the keyboard stops reporting it (6 s), so a lost message never leaves it stuck.

**Check it on the keyboard (0.71):** hold BT for 1.5 s (Diagnostics). The green line `LIVE BLE` / `LIVE USB` says where the script answers; red `LIVE NONE` means the script hears nothing from this port. `IN U… B…` counts the messages arriving from the computer on USB / Bluetooth; with Live open and the script working, the Bluetooth count keeps rising on Bluetooth.

## Clip Mode (CHORD button)

[Diagram](diagrams/SMK37-Clip-Mode.png)

```
 ┌──────┬──────┬──────┬──────┬──────┬──────┬──────┬──────┐
 │ T1 C1│ T2 C1│ T3 C1│ T4 C1│ T5 C1│ T6 C1│ T7 C1│ T8 C1│  pads 1-8 : Clip 1 (scene 1)
 ├──────┼──────┼──────┼──────┼──────┼──────┼──────┼──────┤
 │ T1 C2│ T2 C2│ T3 C2│ T4 C2│ T5 C2│ T6 C2│ T7 C2│ T8 C2│  pads 9-16: Clip 2 (scene 2)
 └──────┴──────┴──────┴──────┴──────┴──────┴──────┴──────┘
```

| Press | Result (always follows Live's global launch quantization) |
|---|---|
| a stopped clip | launches it (switches clips on that track) |
| the playing or queued clip | stops it |
| the recording clip | finishes recording (Live keeps playing it) |
| an empty slot on an **armed** track | starts recording a new clip |
| an empty slot on an unarmed track | nothing (never stops a track by accident) |

**SMK-37 keys (0.65)** ([diagram](diagrams/SMK37-Clip-Mode.png)):

| Key | Does |
|---|---|
| plain pad press | **NORMAL** (default, low **G** returns to it): a clip plays / stops as in the table above and is selected; an empty slot is selected and **its track armed** (the others disarmed), so the next Session Record (KNOB BANK) records there |
| **F#** / **G#** / **F** (low) | pad modes, latched (the same key again or G = NORMAL): **PLAY** launches every clip pressed, **STOP** stops the pressed clip's track, **MUTE** mutes / unmutes the clip's track |
| **A** (low) | **SCENES** (Scene Mode): pads 1–8 = the 8 scenes in view; a press selects and launches the scene, so it plays next (Scene Arrange applies). Pads: green = all its clips play, blue = has clips, amber = queued, violet = Live's selected scene; pads 9–16 unused. The screen shows SCENE MODE, the last scene pressed with its name, and S1–S8 tiles with the names |
| **lowest C** (white) | hold + a clip: **overdub** into it (an empty slot: arm and record a new clip); the same again ends it (0.72) |
| **low E** (MOVE) held + top **G# / A#** | move Live's selected clip one scene up / down (an occupied slot is swapped); it stays selected |
| **C#** COPY | tap (or hold), then press a clip: it becomes the clipboard (replacing the last one) |
| **D#** PASTE | tap, then the next pad gets a copy of the clip (Live's Duplicate); hold PASTE to paste into several pads; tap again to cancel |
| **A#** DELETE | hold + a clip: delete it |
| **SHIFT (top C) + top F / G** | select the previous / next track. The 8-track view follows when the selection leaves it (left: the track becomes the first of the 8, right: the last) and stops at the ends. Hold the key to move one more track every 0.5 s. No session box is drawn in Live, so Live's window only scrolls to keep the selected track in sight |
| **D** (white) | **Scene Arrange** on / off (below) |
| **SHIFT + top F# / G# / A#** | launch the selected scene / scene up / scene down (the 8 × 2 grid scrolls with Live's selected scene) |
| the rest of the top octave | the Live strip, as in every mode (below) |
| **top G#** (any mode) | **finish & next track**: ends the recording on the selected track (the clip keeps playing), selects and arms the next track at the same scene |

The screen shows the clip state, **Live's selected track (number and name)**, the scene and the 8 tracks in view, and the clipboard (COPIED T3 S2), or COPY: / PASTE: while it waits for a pad, and DELETE while A# is held. The pad map shows each pad's track number and the first letters of its name. **Hold CHORD** in any mode for Clip Mode only while it is held.

**Mixing the selected track.** Fader 2 = its volume, Fader 3 = Macro 1 of its first rack (else Send A). **E1–E8 = the device selected in Live**, like Move: Live's own 8-parameter banks (`_Generic.Devices`, best-of first; a rack: its macros; a rack without mapped macros: the instrument inside). SHIFT + ◀ / ▶ = bank, SHIFT + OCT − / + = device. The script answers with the parameter's name and Live's value text (`str_for_value`), and sends the device, bank, the 8 names and their values for the full-screen view. Screen messages are paced (the keyboard buffers 128 messages): the knob's answer first, then the page, at most 32 messages per display tick; names carry an end marker and are re-sent slowly, so a lost message repairs itself. **SHIFT (top C) + E2–E5** = **filter** (Auto Filter: left = low-pass closing, centre = open, right = high-pass), **delay** amount (Delay, Echo, Ping Pong, Filter, Simple or Grain Delay: Dry/Wet), **reverb** amount (Reverb or Hybrid Reverb: Dry/Wet) and **sustain** (the reverb's Decay). The script looks at the track's devices and one level inside racks and matches them by name (old and new Auto Filter, any delay or Echo, any reverb); the screen shows the new value or `NO DELAY` etc., and Live's status bar then lists the devices it saw.

**Top-octave Live strip** (every mode, Clip and Step included): A# delete the selected clip, G# finish & next track, F# launch / stop the selected clip, B solo (only this track: other solos turn off), A mute, G arm only this track (PATCH + G: arm it as well), F quantize the selected clip (to Live's record quantization, else 1/16). Hold top **C** (SHIFT): G# / A# = scene up / down, F# = launch the scene, F / G = track left / right, A = duplicate the clip into the next empty slot below, B = double its loop, E = **fixed record length** OFF / 1 / 2 / 4 / 8 bars. With a fixed length, KNOB BANK on an empty slot of an armed track records exactly that many bars (`ClipSlot.fire(record_length)`) and the clip loops on its own ([diagram](diagrams/SMK37-Live-Keys.png)).

**Scene Arrange (low D since 0.77).** The two pad rows are two scenes. Tap a pad to turn that track **on** (green) or **off** (dim orange) in that scene; dark = the track has no clip at all. Each track keeps **one clip**: in a scene it plays its clip from that scene, or else the nearest clip above (then below). **SHIFT + top F#** launches the selected scene: if that scene has an arrangement, KamoteKeys fires exactly the chosen tracks' clips and stops the other tracks, so editing a clip once changes it in every scene. Scenes you never arranged launch normally. The choice is saved in the Live set. Live's own scene buttons (mouse) do not know about it.

**FM-1 keys** (unchanged): hold the first black key (F#) + clip = **overdub** (an empty slot: record a new clip; the same again ends it), the second (G#) = **delete**, the third (A#) = **select + arm**; C# = launch the selected scene, top D# / F# = scene up / down. A plain press launches.

**Highlighted slot (0.57).** The pad of Live's highlighted (selected) slot turns violet; a playing, queued or recording clip pulses between its colour and violet. On the FM-1 its key blinks slowly.

**Tempo (0.54).** The script sends Live's tempo to the keyboard. While Live is connected, ARP follows Live (Ableton has priority): the BPM on the screen turns green and the tempo knob shows TEMPO FOLLOWS ABLETON. Without Live, the keyboard uses its own tempo again. Update the Remote Script folder to the 0.50 version: older scripts ignore these presses.

| Clip state | Pad |
|---|---|
| Empty | very dim |
| Empty, track armed | very dim red |
| Stopped | dim blue |
| Playing | bright green |
| Queued | blinking amber |
| Queued to record | blinking red |
| Recording | bright red |

Tracks are Live's visible tracks 1–8 (as in Session View); scenes 1–2. The LEDs follow Live's real state, including changes made with the mouse or other controllers. The script polls Live ~10 times a second, sends only changes, and resends everything every ~5 s and whenever KamoteKeys asks (entering Clip Mode, USB plugged in, Bluetooth connected). Keys, ARP and the faders keep working in Clip Mode; Clip pads never use ARP.

## Recording and transport (no mapping needed with the script)

| Button | CC (ch. 15) | Script action (on press) |
|---|---|---|
| FADER BANK | 22 | Capture MIDI |
| PARA (FM-1: SAVE tap) | 23 | **Play / stop like the space bar**: stops the transport and its clips; the next press starts again and the clips that were playing resume |
| ◀ | 24 | Undo |
| PATCH + PARA or ◀ + PARA (FM-1: HOME + SAVE) | 26 | **Metronome** on/off |
| KNOB BANK | 25 | **Session Record** on/off: records new clips on armed tracks at the selected scene, or overdubs playing clips. Pressed again **while a new clip records**: the clip records on to the next bar line (launch quantization is set to 1 bar for that moment if it is None or shorter), then loops; Session Record turns off once it has finished, so nothing is overdubbed |
| ▶ | 27 | Redo |

All buttons send 127 on press and 0 on release (KNOB BANK and FADER BANK on release). GLOBE sends nothing on the SMK-37 (it is the light-show button) and SEQ PLAY switches Step Mode's AUTO; FM-1: see docs/FM1.md.

**Undo.** Everything one keyboard press does in Live (selecting and arming, a clip and its name, an automatic re-arm in Step Mode) is grouped into **one undo step**, and a knob turn is one step (it ends 0.6 s after the knob stops). So ◀ undoes one keyboard action per press.

## Step Mode: drum step sequencer (0.58)

**Press SEQ REC** (FM-1: hold **LFO**) to enter Step Mode; press SEQ REC again to leave, tap CHORD to go to Clip Mode (hold CHORD: Clip Mode while held, then back to Step Mode). It works on Live's **selected track** (ideally with a Drum Rack) and its **selected clip slot**:

- Every step is written straight into that **session clip** (Live 12 note API), so the result is an ordinary MIDI clip you can edit in the piano roll. Notes you add or remove with the mouse show up on the pads.
- An **empty slot shows an empty 1-bar pattern**; the clip (named after the track) is made by the **first step** you press, or by PARA. A clip deleted while in Step Mode is not made again.
- One Drum Rack sound is **active** at a time; steps edit that sound.

**Pads:** the 16 pads are 16 steps of the shown page (1 bar at 1/16). Tap = note on/off.

Colours: see the table below.

**Keyboard (SMK-37), like Move's drum pads and buttons** ([diagram](diagrams/SMK37-Step-Mode.png))

| Keys | Do |
|---|---|
| lowest octave, white | C = NOTE LENGTH (hold + pad n = n sixteenths; steps held at the same time get that length), D = RESOLUTION, E = FOLLOW, F = DOUBLE, G = LENGTH (hold), A = BARS (tap), B = DRUM (hold) |
| lowest octave, black | C# = COPY, D# = PASTE, F# / G# = page ◀ / ▶, A# = DELETE (tap: the page; hold + step / bar / key) |
| **key zone**: C2 up to D#3 (16 keys) | drum keys: 16 sounds from C1 (kick, rim, snare, clap …) = a Drum Rack's 16 pads; with SEQ: scale keys; with a locked chord: chord keys |
| hold a step + **E1 / E2 / E3** | that step's **velocity / length / repeats** (1× 2× 3×) |
| **SEQ PLAY** (AUTO on), hold a step + **E1–E8** | write that macro's automation at the step (no recording needed); DELETE + step clears it |
| top octave | the Live strip (as in every mode) |
| top three black keys (F# G# A#) | hold + a pad: the step plays 1× / 2× / 3× |
| OCT − / OCT + | moves the key zone by an octave (remembered per track) |
| ◀ / ▶ (left block) | page left / right (0.69; same as G# / A#; ◀ + PARA stays the metronome) |
| SEQ | key zone = drum keys / **scale keys** (remembered per track; tracks without a Drum Rack start with scale keys) |

- **Key zone**: a key **plays its sound and selects it** for the steps, like tapping a drum pad on Move. With SEQ the white keys play the scale set with E2 / E3 (black keys silent), so melodic tracks can be step-sequenced too. **Hold DRUM (B)**: the pads become Drum Mode pads (same order and colours as FX Drum Mode: pad 1 kick, pad 9 rim, pad 2 snare …, from the key zone's octave); tapping one plays it and selects it for the steps. Let go of DRUM and the pads are steps again.
- **Other sounds on a step**: an empty step of the selected sound shows a clear lilac when other sounds play there, brighter with 2 and 3+ of them.
- **LENGTH (hold) + pad n** sets the clip to **n bars** (pads show the bars while LENGTH is held). Growing a clip repeats its pattern into the new bars (if they are empty).
- **BARS (tap F#)**: pads show the clip's bars (teal = in the clip, white = the bar on the pads, green = playing); tap one to show it and return to the pattern, or tap F# again.
- **Chords**: lock a chord on the main screen (chord pads + LOCK), enter Step Mode: with scale keys (SEQ) or on a track without a Drum Rack, a key picks that chord (built on the key's note, in the scale) and a pad writes the whole chord, with the length of new steps (E2 with no step held). SEQ switches scale keys on / off without leaving Step Mode.
- **Velocity, length, repeats**: hold a step pad and turn E1 / E2 / E3. With no step held, E2 sets the length of new steps (1–16 sixteenths of a bar). New steps take the pad's velocity: Fader 1 above 10 % makes it fixed.
- **Repeats**: hold a step and turn E3: it plays 1 / 2 / 3 times (pink).
- **COPY / PASTE** (C# / D#), as in Clip Mode: tap (or hold) **COPY**, then press what to copy: a **step pad** (every note in that step), a **key** (that sound's steps on the shown page) or, in the **BARS view**, a **bar**. Tap **PASTE** and the next matching target gets it (a step pad, a key, or a bar in the BARS view); **hold PASTE** to paste onto several. The screen shows the clipboard (COPIED STEP 5 P1, COPIED C1 P1, COPIED BAR 2).
- **DELETE** (A#, 0.70): hold + a **step** clears every note in it, hold + a **bar** in the BARS view **deletes** that bar (the later bars move up and the clip gets one bar shorter; hold the bar pad 3 s to only **clear** it, 0.74), hold + a **key** deletes that sound in the whole clip (Move: Delete + pad); a plain **tap** clears the selected sound on the shown page.
- **PARA** in Step Mode plays the clip being made (making it first if the slot is empty); while Live plays it stops, like the space bar. Leaving Step Mode does not play anything and returns to the mode you came from (e.g. Clip Mode).
- **Existing clips** (0.77): entering Step Mode on a clip with notes selects a sound that is used in it, so the pads show the notes at once. **Empty clips** that Step Mode made are deleted again when you leave, or move to another track or scene, without adding notes.
- **Auto-arm**: entering Step Mode arms the sequenced track (if it was not armed) so the keys are heard; leaving disarms it again.
- **Screen**: the bar the clip is playing (BAR 2/4; when stopped its length, 4 BARS), page, resolution, FOLLOW, the selected note and SCALE when the key zone is scale keys.

| Pad colour | Meaning |
|---|---|
| amber (brighter = louder) | step with a note of the selected sound |
| dim amber | inside a longer (tied) note |
| pink | step repeated 2× / 3× |
| violet tint (stronger = more) | empty step where other sounds play |
| dim blue | empty step |
| green / white | playhead on a note / on an empty step |
| cyan | step held |
| off | past the end of the clip |

FM-1 keys (white keys = steps): DRUM F#, page G# / A#, LENGTH C#, DOUBLE D#, RESOLUTION F# (2nd), FOLLOW G# (2nd), COPY A# (2nd), CLEAR C# (2nd), velocity down / up D# / F# (top). Tie: hold a step and press a later one (pads; FM-1 white keys).

On the SMK-37 the lowest G# still plays a note. The screen also shows NO DRUM RACK (steps then use C1) or SELECT A MIDI TRACK.

**Edge cases:** no Drum Rack → steps still work on C1; the clip or track deleted, the selection or the clip length changed with the mouse → the mode rebinds itself (deferred, never inside a Live notification). Messages go to Live's `Log.txt` as `KamoteKeys step: ...` and to the status bar.

## Move-style note feedback from Ableton

In Pad Scale and Drum Mode, pads light whenever their note sounds: your own pads, ARP steps, the keyboard, **and notes played back by Live**. To see a clip's notes on the pads, set that MIDI track's *MIDI To* to the KamoteKeys port, channel 1 (melodic) or 10 (drums). Turn **Internal synth** off (Patch page) if you do not want KamoteKeys to sound those notes too.

## Protocol (firmware ⇄ script)

| Direction | Message | Meaning |
|---|---|---|
| KamoteKeys → Live | ch 16 Note On/Off 36–51 | Clip pads 1–16 pressed / released |
| KamoteKeys → Live | ch 16 CC 127 = 127 | request full state |
| KamoteKeys → Live | ch 15 CC 20/21/22/24/25/27 | transport / recording buttons |
| Live → KamoteKeys | ch 16 CC 80–95 = 0…6 | clip state of pads 1–16 |
| Live → KamoteKeys | ch 16 CC 126 = 1 | script connected (protocol 1); 0 on disconnect |

The script and firmware stay compatible across updates as long as this protocol (version 1) is unchanged.
