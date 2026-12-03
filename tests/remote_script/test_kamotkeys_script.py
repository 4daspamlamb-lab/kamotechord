# SPDX-License-Identifier: GPL-3.0-only
"""Logic tests for remote_script/KamoteKeys against a mock Live API.
Run: python3 tests/remote_script/test_kamotkeys_script.py
This checks the script's behaviour, not Ableton itself."""
import os, sys, types, unittest

# ------------------------------------------------------------ mock Live
# Models the _Framework pieces the script uses: ControlSurface,
# component_guard and ButtonElement value listeners. Messages are delivered
# only to registered controls, as Live does.
import contextlib
fw = types.ModuleType('_Framework')
cs = types.ModuleType('_Framework.ControlSurface')
be = types.ModuleType('_Framework.ButtonElement')
ice = types.ModuleType('_Framework.InputControlElement')
ice.MIDI_NOTE_TYPE, ice.MIDI_CC_TYPE = 0, 1
registry = []
guard = [False]

class ButtonElement(object):
    def __init__(self, is_momentary, msg_type, channel, identifier):
        assert guard[0], 'controls must be created inside component_guard()'
        self.msg_type, self.channel, self.identifier = msg_type, channel, identifier
        self.listeners = []
        registry.append(self)
    def add_value_listener(self, callback, identify_sender=False):
        self.listeners.append((callback, identify_sender))
    def message_identifier(self): return self.identifier
    def receive(self, value):
        for callback, identify in self.listeners:
            callback(value, self) if identify else callback(value)
be.ButtonElement = ButtonElement

class ControlSurface(object):
    def __init__(self, c_instance): self._c_instance = c_instance; self.sent = []
    @contextlib.contextmanager
    def component_guard(self):
        guard[0] = True
        try: yield
        finally: guard[0] = False
    def song(self): return self._c_instance.song_obj
    def _send_midi(self, m): self.sent.append(tuple(m))
    def log_message(self, *a): pass
    def show_message(self, text): self.shown = getattr(self, 'shown', []) + [text]
    def update_display(self): pass
    def refresh_state(self): pass
    def disconnect(self): pass
    def schedule_message(self, delay, callback): scheduled.append(callback)
scheduled = []
def run_scheduled():
    while scheduled: scheduled.pop(0)()
cs.ControlSurface = ControlSurface
# Live 12 note API used by the step sequencer.
live = types.ModuleType('Live')
live.Clip = types.SimpleNamespace()
class MidiNoteSpecification(object):
    def __init__(self, pitch, start_time, duration, velocity=100, mute=False):
        self.pitch, self.start_time, self.duration, self.velocity, self.mute = pitch, start_time, duration, velocity, mute
live.Clip.MidiNoteSpecification = MidiNoteSpecification
sys.modules['Live'] = live
for name, mod in (('_Framework', fw), ('_Framework.ControlSurface', cs),
                  ('_Framework.ButtonElement', be), ('_Framework.InputControlElement', ice)):
    sys.modules[name] = mod

def deliver(msg):
    """Route a 3-byte message to the matching registered control (Live's job)."""
    status, d1, d2 = msg
    kind, channel = status & 0xF0, status & 0x0F
    msg_type = 0 if kind in (0x90, 0x80) else 1 if kind == 0xB0 else None
    value = 0 if kind == 0x80 else d2
    hits = [b for b in registry if b.msg_type == msg_type and b.channel == channel and b.identifier == d1]
    for b in hits: b.receive(value)
    return len(hits)

class Clip(object):
    def __init__(self, slot): self.slot = slot; self.is_playing = False; self.is_triggered = False; self.is_recording = False
    def quantize(self, grid, amount): self.slot.track.log.append(('quantize', grid, amount))
    def duplicate_loop(self): self.slot.track.log.append('double loop')
    def fire(self):
        if self.is_recording: self.is_recording = False; self.is_playing = True; self.slot.track.log.append('finish')
        else: self.is_triggered = True; self.slot.track.log.append('fire')

class Slot(object):
    def __init__(self, track): self.track = track; self.clip = None; self.is_triggered = False; self.will_record_on_start = False
    @property
    def has_clip(self): return self.clip is not None
    def fire(self, record_length=None):
        if self.clip: self.clip.fire()
        else: self.is_triggered = True; self.will_record_on_start = True; self.track.log.append('record' if record_length is None else ('record', record_length))
    @property
    def canonical_parent(self): return self.track
    def stop(self): self.track.log.append('stop')
    def delete_clip(self): self.clip = None; self.track.log.append('delete')
    def fire_logged(self): self.track.log.append('fire')
    def duplicate_clip_to(self, other): other.clip = self.clip; self.track.log.append('duplicate')

class Param(object):
    def __init__(self, name, value=0.0, lo=0.0, hi=1.0, items=None):
        self.name = name; self.value = value; self.min = lo; self.max = hi; self.value_items = items or []
    def str_for_value(self, v): return '%.3f' % v

class Device(object):
    def __init__(self, class_name, params, chains=None, name=None):
        self.class_name = class_name; self.name = name or class_name; self.parameters = [Param('Device On', 1.0)] + params
        self.can_have_chains = chains is not None; self.chains = chains or []

class Chain(object):
    def __init__(self, devices): self.devices = devices

class Track(object):
    def __init__(self): self._live_ptr = id(self); self.name = 'Track'; self.arm = False; self.solo = False; self.mute = False; self.can_be_armed = True; self.log = []; self.clip_slots = [Slot(self) for _ in range(4)]

class Scene(object):
    def __init__(self, song): self.song = song
    def fire(self): self.song.calls.append('scene %d' % self.song.scenes.index(self))

class View(object):
    selected_track = None; selected_scene = None; highlighted_clip_slot = None

class TrackProxy(object):
    """Like Live: every access returns a new object for the same track."""
    def __init__(self, track): object.__setattr__(self, '_t', track)
    def __getattr__(self, name): return getattr(self._t, name)
    def __setattr__(self, name, value): setattr(self._t, name, value)

class Song(object):
    @property
    def visible_tracks(self): return [TrackProxy(t) for t in self._tracks]
    @property
    def tracks(self): return [TrackProxy(t) for t in self._tracks]
    def __init__(self, n):
        self._tracks = [Track() for _ in range(n)]; self.calls = []; self.session_record = False; self.can_undo = True; self.can_redo = False
        self.scenes = [Scene(self) for _ in range(4)]; self.view = View(); self.view.selected_scene = self.scenes[0]
    is_playing = False; metronome = False; tempo = 120.0; signature_numerator = 4; signature_denominator = 4
    def continue_playing(self): self.calls.append('continue'); self.is_playing = True
    def start_playing(self): self.calls.append('start')
    def stop_playing(self): self.calls.append('stop')
    def stop_all_clips(self, quantized=True): self.calls.append('stop all clips')
    undo_log = None
    def begin_undo_step(self): self.undo_log is not None and self.undo_log.append('begin undo')
    def end_undo_step(self): self.undo_log is not None and self.undo_log.append('end undo')
    def capture_midi(self): self.calls.append('capture')
    def undo(self): self.calls.append('undo')
    def redo(self): self.calls.append('redo')
    data = None
    def get_data(self, key, default): return (self.data or {}).get(key, default)
    def set_data(self, key, value): self.data = dict(self.data or {}); self.data[key] = value

class CInstance(object):
    def __init__(self, song): self.song_obj = song
    def handle(self): return 1
    def set_session_highlight(self, *args): self.song_obj.calls.append(('ring',) + args)

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'remote_script'))
from KamoteKeys.KamoteKeys import KamoteKeys, STATE_CC, HELLO_CC  # noqa: E402

class T(unittest.TestCase):
    def setUp(self):
        del registry[:]
        self.song = Song(6)                       # fewer tracks than pads on purpose
        self.s = KamoteKeys(CInstance(self.song))
        self.drain()
    def knob_values(self):
        """1.09: {knob: (value text, value)} from what the script sent (text, then knob, then value)."""
        out, slot, text, knob = {}, None, {}, None
        for st, cc, v in self.s.sent:
            if st != 0xBF: continue
            if cc == 111: slot = v; text[slot] = ''
            elif cc == 112 and slot is not None: text[slot] += chr(v)
            elif cc == 118: knob = v
            elif cc == 119 and knob is not None: out[knob] = (text.get(10, ''), v); knob = None
        return out
    def drain(self):
        """1.06: send everything the knob screen has queued (paced in Live)."""
        self.s._flush_params()
        while self.s._param_q or self.s._param_fast: self.s._flush_params()
    def press(self, pad, ch=15): deliver((0x90 | ch, 36 + pad, 127)); deliver((0x80 | ch, 36 + pad, 0))
    def state(self, pad): return [m[2] for m in self.s.sent if m[0] == 0xBF and m[1] == STATE_CC + pad][-1]

    def sel(self):
        return next(i for i, t in enumerate(self.song._tracks) if t._live_ptr == getattr(self.song.view.selected_track, '_live_ptr', None))

    def test_track_keys_view_follows_first_left_last_right(self):
        right = lambda: (deliver((0xBE, 32, 127)), deliver((0xBE, 32, 0)))
        left = lambda: (deliver((0xBE, 31, 127)), deliver((0xBE, 31, 0)))
        right(); self.assertEqual((self.sel(), self.s._track), (1, 0))   # 6 tracks: view cannot move
        self.song._tracks += [type(self.song._tracks[0])() for _ in range(10)]   # 16 tracks
        for _ in range(9): right()
        self.assertEqual((self.sel(), self.s._track), (10, 3))           # right past the view: selected = last (4-11)
        for _ in range(7): left()
        self.assertEqual((self.sel(), self.s._track), (3, 3))            # inside the view: view stays
        left(); self.assertEqual((self.sel(), self.s._track), (2, 2))    # left past the view: selected = first
        for _ in range(20): right()
        self.assertEqual((self.sel(), self.s._track), (15, 8))           # end: last 8, no jump back
        self.assertIn((0xBF, 109, 8), self.s.sent)

    def test_scene_move_keeps_selected_track_in_view(self):
        self.song._tracks += [type(self.song._tracks[0])() for _ in range(10)]
        self.song.view.selected_track = self.song.visible_tracks[12]     # selected with the mouse, outside 1-8
        deliver((0xBE, 28, 127)); deliver((0xBE, 28, 0))                  # scene down
        self.assertEqual(self.s._track, 5)                                # view 6-13 now shows track 13

    def test_track_names_for_the_screen(self):
        from KamoteKeys.KamoteKeys import NAME_CC, CHAR_CC, SELTRACK_CC
        self.song._tracks[2].name = 'Bass \u00e9 very long name'
        self.song.view.selected_track = self.song.visible_tracks[2]
        self.s.sent.clear(); self.s.update_display()
        i = self.s.sent.index((0xBF, NAME_CC, 2))
        chars = ''.join(chr(m[2]) for m in self.s.sent[i + 1:i + 13])
        self.assertEqual(chars, 'Bass ? very ')                         # ASCII only, 12 characters
        self.assertIn((0xBF, NAME_CC, 8), self.s.sent); self.assertIn((0xBF, SELTRACK_CC, 3), self.s.sent)
        self.s.sent.clear(); self.s.update_display(); self.assertEqual(self.s.sent, [])   # only changes

    def test_fx_knobs_find_devices_by_type(self):
        from KamoteKeys.KamoteKeys import FX_CC
        t = self.song._tracks[1]; self.song.view.selected_track = self.song.visible_tracks[1]
        filt = Device('AutoFilter', [Param('Filter Type', 0, 0, 4, ['Lowpass', 'Highpass', 'Bandpass', 'Notch', 'Morph']),
                                     Param('Frequency', 1.0)])
        rev = Device('Reverb', [Param('Dry/Wet', 0.5), Param('Decay Time', 0.2)])
        t.devices = [filt, Device('AudioEffectGroupDevice', [], [Chain([rev])])]       # reverb inside a rack
        fx = lambda i, d: (self.s.sent.clear(), deliver((0xBE, 40 + i, 64 + d)), [m[2] for m in self.s.sent if m[1] == FX_CC + i][-1])[2]
        self.assertEqual(fx(0, 0), 63)                                     # open
        v = fx(0, -10); self.assertLess(v, 63); self.assertEqual(filt.parameters[1].value, 0)   # low-pass closing
        self.assertLess(filt.parameters[2].value, 1.0)
        for _ in range(4): fx(0, 10)
        self.assertGreater(fx(0, 1), 63); self.assertEqual(filt.parameters[1].value, 1)          # high-pass
        self.assertEqual(fx(2, 5), 76); self.assertAlmostEqual(rev.parameters[1].value, 0.6)    # reverb amount
        self.assertGreater(fx(3, 10), 30); self.assertAlmostEqual(rev.parameters[2].value, 0.4)  # sustain = decay
        self.assertEqual(fx(1, 3), 127)                                    # no delay on this track

    def test_fx_matches_newer_device_names_and_reports_missing(self):
        from KamoteKeys.KamoteKeys import FX_CC
        t = self.song._tracks[1]; t.name = 'Lead'; self.song.view.selected_track = self.song.visible_tracks[1]
        filt = Device('AutoFilter2', [Param('Filter Type', 0, 0, 3, ['Low-pass', 'High-pass', 'Band-pass', 'Notch']), Param('Frequency', 1.0)], name='Auto Filter')
        dly = Device('StereoDelay', [Param('Dry/Wet', 0.5)], name='Delay')
        t.devices = [filt, dly]
        msgs = []; self.s._status = msgs.append
        fx = lambda i, d: (self.s.sent.clear(), deliver((0xBE, 40 + i, 64 + d)), [m[2] for m in self.s.sent if m[1] == FX_CC + i][-1])[2]
        self.assertLess(fx(0, -5), 63)                  # newer Auto Filter found, low-pass
        self.assertEqual(fx(1, 5), 76)                  # Delay found by its shown name
        self.assertEqual(fx(2, 1), 127)                 # no reverb
        self.assertIn('no reverb on Lead', msgs[-1]); self.assertIn('Auto Filter (AutoFilter2)', msgs[-1])

    def test_no_session_box(self):
        deliver((0xBE, 32, 127)); deliver((0xBE, 28, 127))       # track right, scene down
        self.s.update_display()
        self.assertFalse(any(isinstance(c, tuple) and c[0] == 'ring' for c in self.song.calls))   # 0.84: Live is never told to draw / scroll to a box

    def test_scene_mode(self):
        """0.99: CC 63 = 4: pads 1-8 = scenes (launch the scene that plays next),
        scene states and names on the pads, the bottom row unused."""
        self.song.scenes[1].name = 'Chorus'
        t = self.song._tracks[0]; t.clip_slots[1].clip = Clip(t.clip_slots[1])
        self.s.sent.clear()
        deliver((0xBE, 63, 4))
        self.assertIn((0xBF, 80 + 1, 1), self.s.sent)                     # scene 2 has a clip: STOPPED
        self.assertIn((0xBF, 80 + 0, 0), self.s.sent)                     # scene 1 empty
        self.assertIn((0xBF, 80 + 9, 0), self.s.sent)                     # bottom row: empty
        text = ''.join(chr(v) for st, cc, v in self.s.sent if st == 0xBF and cc == 112)
        self.assertIn('Chorus', text)                                      # scene names for the screen
        self.press(1)
        self.assertEqual(self.song.calls[-1], 'scene 1')                  # pad 2 = scene 2 (0 based)
        self.assertIs(self.song.view.selected_scene, self.song.scenes[1])
        self.press(9); self.assertEqual(self.song.calls[-1], 'scene 1')   # bottom row: nothing
        t.clip_slots[1].clip.is_playing = True; self.s.update_display()
        self.assertIn((0xBF, 80 + 1, 2), self.s.sent)                     # all its clips play: PLAYING
        self.assertIn((0xBF, 105, 1), self.s.sent)                        # the selected scene highlighted
        deliver((0xBE, 63, 0))
        self.assertIn((0xBF, 80 + 1, 2), self.s.sent)

    def test_clip_pad_modes(self):
        t = self.song._tracks[1]; slot = t.clip_slots[0]; slot.clip = Clip(slot)
        self.press(1); self.assertIn('fire', t.log)                       # normal: a stopped clip plays
        self.assertIs(self.song.view.highlighted_clip_slot, slot)         # ... and is selected
        slot.clip.is_playing = True; t.log[:] = []; self.press(1); self.assertIn('stop', t.log)   # a playing one stops
        deliver((0xBE, 63, 1)); t.log[:] = []; self.press(1); self.assertIn('fire', t.log); self.assertNotIn('stop', t.log)   # PLAY: always launch
        deliver((0xBE, 63, 2)); t.log[:] = []; self.press(1); self.assertIn('stop', t.log)    # STOP
        deliver((0xBE, 63, 3)); self.press(1); self.assertTrue(t.mute); self.press(1); self.assertFalse(t.mute)   # MUTE toggles the track
        deliver((0xBE, 63, 0)); e = self.song._tracks[2]; self.press(2)   # normal on an empty slot: select + arm
        self.assertTrue(e.arm)

    def test_macro_page(self):
        from KamoteKeys.KamoteKeys import MACRO_CC, MACRO_VALUE_CC, NAME_CC
        t = self.song._tracks[1]; self.song.view.selected_track = self.song.visible_tracks[1]
        rack = Device('InstrumentGroupDevice', [Param('Macro %d' % i, 0.5, 0.0, 1.0) for i in range(1, 9)], chains=[])
        t.devices = [Device('Reverb', [Param('Dry/Wet', 0.5)]), rack]
        self.s.sent.clear(); deliver((0xBE, 55 + 2, 64 + 10)); self.drain()   # E3 +10; 1.06: the reply on the next ticks
        self.assertAlmostEqual(rack.parameters[3].value, 0.5 + 10 / 128.0)
        self.assertIn((0xBF, NAME_CC, 9), self.s.sent); self.assertIn((0xBF, MACRO_CC, 2), self.s.sent)
        self.assertEqual(self.knob_values()[2][1], 73)                            # 1.09: knob 3's value (the page brings all 8)
        t.devices = [Device('Operator', [Param('Osc-A Level', 0.0, 0.0, 1.0)])]   # no rack: first device's controls
        self.s.sent.clear(); deliver((0xBE, 55, 64 + 5)); self.drain(); self.assertAlmostEqual(t.devices[0].parameters[1].value, 5 / 128.0)
        t.devices = []; self.s.sent.clear(); deliver((0xBE, 55, 65)); self.drain()
        self.assertEqual(self.knob_values()[0][1], 127)                           # no device

    def test_move_style_device_banks(self):
        """1.04: the knobs follow Live's selected device, in banks of 8 (SHIFT +
        < / >), SHIFT + OCT changes the device; the screen gets the device, bank,
        the 8 names and the turned parameter's value text."""
        from KamoteKeys.KamoteKeys import NAME_CC, CHAR_CC
        t = self.song._tracks[1]; self.song.view.selected_track = self.song.visible_tracks[1]
        class TV(object): selected_device = None
        t.view = TV()
        synth = Device('Wavetable', [Param('P%d' % i, 0.0) for i in range(1, 21)], name='Wavetable')
        fx = Device('Reverb', [Param('Dry/Wet', 0.5)], name='Reverb')
        t.devices = [synth, fx]; t.view.selected_device = synth
        def texts():
            out, slot = {}, None
            for st, cc, v in self.s.sent:
                if st == 0xBF and cc == NAME_CC: slot = v; out[slot] = ''
                elif st == 0xBF and cc == CHAR_CC and slot is not None: out[slot] += chr(v)
            return out
        self.s.sent.clear(); deliver((0xBE, 55, 65)); self.drain()
        x = texts(); self.assertEqual((x[11], x[12], x[13], x[20], x[9]), ('Wavetable', 'Bank 1', 'P1', 'P8', 'P1'))
        self.assertEqual(self.knob_values()[0][0], '0.008')                # Live's value text, paired with knob 1
        self.assertEqual(self.knob_values()[7], ('0.000', 0))               # 1.09: the page brings every knob's value
        self.s.sent.clear(); self.drain(); deliver((0xBE, 14, 65)); self.drain(); x = texts()   # SHIFT + >: bank 2
        self.assertEqual((x[12], x[13]), ('Bank 2', 'P9')); self.assertIn((0xBF, 96, 1), self.s.sent); self.assertIn((0xBF, 97, 3), self.s.sent)
        deliver((0xBE, 55, 66)); self.assertAlmostEqual(synth.parameters[9].value, 2 / 128.0)   # E1 = P9 now
        sel = []
        self.song.view.select_device = lambda d: (sel.append(d), setattr(t.view, 'selected_device', d))
        self.s.sent.clear(); deliver((0xBE, 15, 65)); self.drain(); x = texts()   # SHIFT + OCT +: next device
        self.assertIs(sel[-1], fx); self.assertEqual((x[11], x[13]), ('Reverb', 'Dry/Wet'))
        deliver((0xBE, 15, 63)); self.assertIs(sel[-1], synth)
        self.s.sent.clear(); deliver((0xBE, 55, 65)); self.assertAlmostEqual(synth.parameters[9].value, 3 / 128.0)   # bank 2 remembered per device

    def test_knob_reply_is_coalesced_and_paced(self):
        """1.06: many knob steps in one tick = one reply with the latest value;
        names go out whole and at most PARAM_BUDGET messages per tick."""
        from KamoteKeys.KamoteKeys import MACRO_VALUE_CC, PARAM_BUDGET, NAME_CC
        t = self.song._tracks[1]; self.song.view.selected_track = self.song.visible_tracks[1]
        t.devices = [Device('Operator', [Param('Parameter number %d' % i, 0.0) for i in range(1, 9)])]
        for _ in range(4): self.s.update_display()
        self.s.sent.clear()
        for _ in range(10): deliver((0xBE, 55, 65))
        first = list(self.s.sent)                                          # 1.07: the first step answered at once
        self.assertLessEqual(len(first), PARAM_BUDGET + 13 + 40)         # answer + about the budget (a name is never split)
        self.assertEqual([m[2] for m in first if m[1] == MACRO_VALUE_CC], [1])   # the first step's value at once, before the page
        self.s.update_display()
        values = [m[2] for m in self.s.sent if m[1] == MACRO_VALUE_CC]
        self.assertEqual(values, [1, int(round(10 / 128.0 * 126))])       # next tick: the latest value, once
        for _ in range(8): self.s.update_display()
        self.assertEqual(len(self.s._param_q), 0)                          # the page followed
        self.s.update_display(); self.s.sent.clear(); deliver((0xBE, 55 + 1, 65))
        self.assertIn((0xBF, NAME_CC, 9), self.s.sent)                     # 1.09: another knob: its name + value at once
        self.assertIn((0xBF, 98, len('Parameter nu')), self.s.sent)        # with the commit marker (12 letters)
        self.s._reply_time = 0.0; self.s.sent.clear(); deliver((0xBE, 55 + 1, 65))
        self.assertEqual(self.knob_values()[1][1], 2)                      # 40 ms later: the value again, at once (2 steps)

    def test_unmapped_rack_shows_the_instrument(self):
        """1.05: a rack without mapped macros: the knobs control the instrument inside."""
        t = self.song._tracks[1]; self.song.view.selected_track = self.song.visible_tracks[1]
        synth = Device('Drift', [Param('P%d' % i, 0.0) for i in range(1, 11)], name='Drift'); synth.type = 1
        rack = Device('InstrumentGroupDevice', [Param('Macro %d' % i, 0.0) for i in range(1, 9)], chains=[Chain([synth])], name='Pad Rack')
        rack.macros_mapped = [False] * 8
        t.devices = [rack]
        deliver((0xBE, 55 + 7, 65)); self.assertAlmostEqual(synth.parameters[8].value, 1 / 128.0)   # E8 = P8 of Drift
        rack.macros_mapped[0] = True
        deliver((0xBE, 55, 65)); self.assertAlmostEqual(rack.parameters[1].value, 1 / 128.0)      # mapped: the macros

    def test_no_empty_knobs(self):
        """1.05: a bank with gaps is filled from the device's other parameters."""
        import sys
        mod = sys.modules['KamoteKeys.KamoteKeys']
        d = Device('X', [Param('P%d' % i, 0.0) for i in range(1, 12)])
        banks = mod.KamoteKeys._banks(d)
        self.assertTrue(all(p is not None for p in banks[1][1][:3]))       # P9-P11 ...
        self.assertTrue(all(p is not None for p in banks[0][1]))

    def test_fixed_length_duplicate_double(self):
        press = lambda cc: (deliver((0xBE, cc, 127)), deliver((0xBE, cc, 0)))
        t = self.song._tracks[1]; v = self.song.view
        v.selected_track = self.song.visible_tracks[1]; v.highlighted_clip_slot = t.clip_slots[0]; t.arm = True
        deliver((0xBE, 54, 4)); press(25)                                              # 4 bars, KNOB BANK
        self.assertIn(('record', 16.0), t.log); self.assertFalse(self.song.session_record)
        deliver((0xBE, 54, 0)); t.clip_slots[1].clip = None; v.highlighted_clip_slot = t.clip_slots[1]; press(25)
        self.assertTrue(self.song.session_record); press(25)                            # length off: normal Session Record
        slot = t.clip_slots[0]; slot.clip = Clip(slot); t.clip_slots[1].clip = Clip(t.clip_slots[1]); v.highlighted_clip_slot = slot
        press(52); self.assertIs(t.clip_slots[2].clip, slot.clip); self.assertIs(v.highlighted_clip_slot, t.clip_slots[2])   # next empty slot
        press(53); self.assertIn('double loop', t.log)

    def test_arm_only_selected_unless_patch(self):
        press = lambda cc: (deliver((0xBE, cc, 127)), deliver((0xBE, cc, 0)))
        a, b, c = self.song._tracks[0], self.song._tracks[1], self.song._tracks[2]
        a.arm = True; c.arm = True; self.song.view.selected_track = self.song.visible_tracks[1]
        press(49); self.assertEqual((a.arm, b.arm, c.arm), (False, True, False))   # top G: only this one
        self.song.view.selected_track = self.song.visible_tracks[2]
        press(51); self.assertEqual((a.arm, b.arm, c.arm), (False, True, True))    # PATCH + G: add
        press(49); self.assertEqual((b.arm, c.arm), (False, False))                # G on an armed track: disarm it (others off)

    def test_top_keys_act_on_selected_track_and_clip(self):
        press = lambda cc: (deliver((0xBE, cc, 127)), deliver((0xBE, cc, 0)))
        t = self.song._tracks[1]; v = self.song.view
        v.selected_track = self.song.visible_tracks[1]; slot = t.clip_slots[0]; v.highlighted_clip_slot = slot
        press(44); self.assertTrue(t.solo); press(44); self.assertFalse(t.solo)          # A# SOLO
        other = self.song._tracks[0]; other.solo = True
        press(44); self.assertEqual((t.solo, other.solo), (True, False))               # 0.99: exclusive: the other solo goes off
        press(44); self.assertFalse(t.solo)
        press(48); self.assertTrue(t.mute)                                              # A MUTE
        press(49); self.assertTrue(t.arm); press(49); self.assertFalse(t.arm)           # G ARM
        press(45); self.assertNotIn('record', t.log)                                    # F# on an empty, unarmed slot: nothing
        slot.clip = Clip(slot); press(45); self.assertIn('fire', t.log)                 # F# launches
        slot.clip.is_playing = True; press(45); self.assertIn('stop', t.log)            # ... and stops
        press(50); self.assertIn(('quantize', 5, 1.0), t.log)                           # E QUANTIZE (1/16)
        press(47); self.assertIsNone(slot.clip)                                         # B DELETE

    def test_selected_clip_notes_sent_for_pad_scale(self):
        class N(object):
            def __init__(self, pitch, start, duration): self.pitch = pitch; self.start_time = start; self.duration = duration; self.mute = False
        t = self.song._tracks[1]; self.song.view.selected_track = self.song.visible_tracks[1]
        slot = t.clip_slots[0]; clip = Clip(slot); slot.clip = clip
        clip.is_playing = True; clip.length = 4.0; clip.playing_position = 0.5
        clip.get_notes_extended = lambda a, b, c, d: [N(60, 0.0, 1.0), N(64, 0.25, 0.5), N(67, 2.0, 1.0)]
        self.s.sent.clear(); self.s.update_display()
        self.assertEqual(sorted(m[1] for m in self.s.sent if m[0] == 0x9F), [60, 64])         # sounding at beat 0.5
        clip.playing_position = 2.5; self.s.sent.clear(); self.s.update_display()
        self.assertEqual(sorted(m[1] for m in self.s.sent if m[0] == 0x8F), [60, 64])
        self.assertEqual([m[1] for m in self.s.sent if m[0] == 0x9F], [67])
        self.s.update_display(); self.s.update_display(); self.s.update_display()   # 1.04: the device page goes out once
        self.s.sent.clear(); self.s.update_display(); self.assertEqual(self.s.sent, [])      # only changes
        clip.is_playing = False; self.s.update_display()
        self.assertIn((0x8F, 67, 0), self.s.sent)                                            # stopped: all off

    def test_hello_and_full_state_on_load(self):
        self.assertIn((0xBF, HELLO_CC, 1), self.s.sent)
        self.assertEqual(len([m for m in self.s.sent if m[0] == 0xBF and STATE_CC <= m[1] < STATE_CC + 16]), 16)

    def test_controls_claim_only_protocol_messages(self):
        notes = sorted(b.identifier for b in registry if b.msg_type == 0 and b.channel == 15)
        self.assertEqual(notes, list(range(36, 104)))     # launch, overdub, delete, select, COPY, PASTE, ARRANGE, STOP
        steps = sorted(b.identifier for b in registry if b.msg_type == 0 and b.channel == 13)
        self.assertEqual(steps, list(range(36, 52)) + list(range(60, 88)))   # step pads, step functions
        self.assertEqual(len([b for b in registry if b.channel == 12]), 128)   # key-zone pitches (ch 13)
        self.assertTrue(all(b.channel in (12, 13, 14, 15) for b in registry))
        self.assertEqual(deliver((0x90, 60, 100)), 0)             # channel 1 notes pass to tracks

    def test_launch_stop_switch(self):
        t = self.song._tracks[2]; t.clip_slots[0].clip = Clip(t.clip_slots[0]); t.clip_slots[1].clip = Clip(t.clip_slots[1])
        self.press(2); self.assertEqual(t.log, ['fire'])
        self.s.update_display(); self.assertEqual(self.state(2), 3)   # queued
        t.clip_slots[0].clip.is_triggered = False; t.clip_slots[0].clip.is_playing = True
        self.s.update_display(); self.assertEqual(self.state(2), 2)   # playing
        self.press(2); self.assertEqual(t.log[-1], 'stop')             # same pad: stop
        self.press(10); self.assertEqual(t.log[-1], 'fire')            # clip 2 on the same track: switch

    def test_status_bar_messages(self):
        self.assertIn('KamoteKeys Remote Script loaded', self.s.shown)
        deliver((0xBE, 63, 1))                                           # 0.93: PLAY pad mode = the launch behaviour
        t = self.song._tracks[2]; t.clip_slots[0].clip = Clip(t.clip_slots[0])
        self.press(2); self.assertTrue(self.s.shown[-1].endswith('launch'), self.s.shown[-1])
        self.press(0); self.assertIn('not armed', self.s.shown[-1])
        self.press(7); self.assertIn('does not exist', self.s.shown[-1])

    def test_record_empty_armed_only(self):
        deliver((0xBE, 63, 1))                                           # 0.93: PLAY pad mode
        t = self.song._tracks[0]
        self.press(0); self.assertEqual(t.log, [])                     # unarmed empty: nothing
        t.arm = True; self.s.update_display(); self.assertEqual(self.state(0), 6)
        self.press(0); self.assertEqual(t.log, ['record'])
        self.s.update_display(); self.assertEqual(self.state(0), 5)    # queued to record
        slot = t.clip_slots[0]; slot.clip = Clip(slot); slot.clip.is_recording = True; slot.is_triggered = False
        self.s.update_display(); self.assertEqual(self.state(0), 4)    # recording
        self.press(0); self.assertEqual(t.log[-1], 'finish')           # press again: finish recording

    def test_missing_tracks_are_empty_and_safe(self):
        self.press(7); self.press(15)
        self.s.update_display(); self.assertEqual(self.state(7), 0)

    def test_one_action_per_press(self):
        t = self.song._tracks[1]; t.clip_slots[0].clip = Clip(t.clip_slots[0])
        deliver((0x9F, 37, 127)); deliver((0x8F, 37, 0))
        self.assertEqual(t.log, ['fire'])

    def test_transport_and_session_record(self):
        for cc in (20, 21, 22, 24, 27): deliver((0xBE, cc, 127)); deliver((0xBE, cc, 0))
        self.assertEqual(self.song.calls, ['start', 'stop', 'capture', 'undo'])   # redo not possible
        deliver((0xBE, 25, 127)); deliver((0xBE, 25, 0)); self.assertTrue(self.song.session_record)
        deliver((0xBE, 25, 127)); deliver((0xBE, 25, 0)); self.assertFalse(self.song.session_record)

    def tap(self, note): deliver((0x9F, note, 127)); deliver((0x8F, note, 0))

    def test_overdub_clip(self):
        t = self.song._tracks[1]; slot = t.clip_slots[0]; slot.clip = Clip(slot)
        self.tap(52 + 1)                                   # stopped clip: launch + overdub
        self.assertEqual(t.log, ['fire']); self.assertTrue(self.song.session_record)
        slot.clip.is_triggered = False; slot.clip.is_playing = True
        self.tap(52 + 1); self.assertFalse(self.song.session_record)   # again: overdub off
        self.assertIn('overdub off', self.s.shown[-1])

    def test_plain_press_ends_overdub(self):
        t = self.song._tracks[1]; slot = t.clip_slots[0]; slot.clip = Clip(slot)
        self.tap(52 + 1); slot.clip.is_triggered = False; slot.clip.is_playing = True
        self.assertTrue(self.song.session_record)
        self.press(1)                                     # plain launch note
        self.assertFalse(self.song.session_record); self.assertEqual(t.log, ['fire'])   # not stopped
        self.assertIn('overdub off', self.s.shown[-1])
        self.press(1); self.assertEqual(t.log[-1], 'stop')   # next plain press stops as before

    def test_record_until_done_whole_bars(self):
        """0.99: Session Record again while a new clip records: it ends on the bar
        line (quantization at least 1 bar), then Session Record turns off."""
        rec = lambda: (deliver((0xBE, 25, 127)), deliver((0xBE, 25, 0)))
        t = self.song._tracks[0]; slot = t.clip_slots[0]
        self.song.clip_trigger_quantization = 0                          # None in Live
        rec(); self.assertTrue(self.song.session_record)
        slot.clip = Clip(slot); slot.clip.is_recording = True             # Live records a new clip
        rec()
        self.assertIn('finish', t.log)                                    # fired: ends at the bar line
        self.assertEqual(self.song.clip_trigger_quantization, 4)          # 1 bar meanwhile
        self.s.update_display()
        self.assertFalse(self.song.session_record)                        # finished: no overdub
        self.assertEqual(self.song.clip_trigger_quantization, 0)          # quantization back

    def test_overdub_empty_slot_arms_and_records(self):
        t = self.song._tracks[3]
        self.tap(52 + 3); self.assertTrue(t.arm); self.assertEqual(t.log, ['record'])

    def test_delete_clip(self):
        t = self.song._tracks[2]; slot = t.clip_slots[1]; slot.clip = Clip(slot)
        self.tap(68 + 8 + 2); self.assertEqual(t.log, ['delete']); self.assertIsNone(slot.clip)
        self.tap(68 + 8 + 2); self.assertEqual(t.log, ['delete'])       # nothing left: no action
        self.assertIn('no clip', self.s.shown[-1])

    def test_one_undo_step_per_press_and_per_knob_turn(self):
        """1.00: a press is one undo step; a knob turn is one too (closed 0.6 s
        after the last step); Undo itself is never inside a step."""
        log = self.song.undo_log = []
        self.song.undo = lambda: log.append('undo')
        self.press(2)                                                     # select + arm: several changes
        self.assertEqual(log, ['begin undo', 'end undo'])
        log[:] = []
        for _ in range(5): deliver((0xBE, 55, 65))                        # macro 1 turned 5 steps
        self.assertEqual(log, ['begin undo'])
        self.s.update_display(); self.assertEqual(log, ['begin undo'])    # still turning
        self.s._knob_undo_at -= 1.0; self.s.update_display()
        self.assertEqual(log, ['begin undo', 'end undo'])                 # stopped: closed
        log[:] = []
        deliver((0xBE, 55, 65)); deliver((0xBE, 24, 127))                 # turn, then Undo at once
        self.assertEqual(log, ['begin undo', 'end undo', 'undo'])         # closed first, then one undo

    def test_play_pause_and_metronome(self):
        deliver((0xBE, 23, 127)); deliver((0xBE, 23, 0))
        self.assertEqual(self.song.calls[-1], 'start')                 # 0.77: like the spacebar
        self.song.is_playing = True
        deliver((0xBE, 23, 127)); deliver((0xBE, 23, 0))
        self.assertEqual(self.song.calls[-1], 'stop'); self.assertNotIn('stop all clips', self.song.calls)   # 1.03: space bar: clips resume on play
        deliver((0xBE, 26, 127)); deliver((0xBE, 26, 0)); self.assertTrue(self.song.metronome)
        deliver((0xBE, 26, 127)); deliver((0xBE, 26, 0)); self.assertFalse(self.song.metronome)

    def test_select_arms_only_that_track(self):
        a, b = self.song._tracks[0], self.song._tracks[2]; a.arm = True
        self.tap(84 + 8 + 2)                               # select: track 3, scene 2
        v = self.song.view
        self.assertIs(v.selected_track._t, b); self.assertIs(v.selected_scene, self.song.scenes[1])
        self.assertIs(v.highlighted_clip_slot, b.clip_slots[1]); self.assertTrue(b.arm); self.assertFalse(a.arm)
        self.assertIn('armed', self.s.shown[-1])

    def test_scene_scroll_and_launch(self):
        t = self.song._tracks[0]; t.clip_slots[2].clip = Clip(t.clip_slots[2])
        self.s.sent.clear(); deliver((0xBE, 28, 127)); deliver((0xBE, 28, 0))   # scene down
        self.assertIn((0xBF, 104, 1), self.s.sent); self.assertIs(self.song.view.selected_scene, self.song.scenes[1])
        self.press(8)                                       # pad 9 = track 1, scene 3 now
        self.assertEqual(t.log, ['fire'])
        deliver((0xBE, 30, 127)); deliver((0xBE, 30, 0)); self.assertEqual(self.song.calls[-1], 'scene 1')
        for _ in range(5): deliver((0xBE, 29, 127)); deliver((0xBE, 29, 0))      # up, clamped at scene 1
        self.assertIs(self.song.view.selected_scene, self.song.scenes[0]); self.assertEqual(self.s._scene, 0)

    def test_highlight_follows_selection(self):
        self.s.update_display(); self.s.sent.clear()
        self.tap(84 + 8 + 2); self.s.update_display()      # select track 3, scene 2 -> pad 11
        self.assertIn((0xBF, 105, 10), self.s.sent)
        self.s.sent.clear(); deliver((0xBE, 28, 127)); deliver((0xBE, 28, 0))   # scene down: grid 2-3
        self.assertIn((0xBF, 105, 2), self.s.sent)          # scene 2 is now the top row
        self.s.sent.clear(); self.song.view.selected_track = None; self.s.update_display()
        self.assertIn((0xBF, 105, 127), self.s.sent)        # nothing highlighted

    def test_tempo_follows_live(self):
        self.assertIn((0xBF, 102, 1200 >> 7), self.s.sent); self.assertIn((0xBF, 103, 1200 & 127), self.s.sent)
        self.s.sent.clear(); self.song.tempo = 98.5; self.s.update_display()
        self.assertEqual(self.s.sent, [(0xBF, 102, 985 >> 7), (0xBF, 103, 985 & 127)])
        self.s.sent.clear(); self.s.update_display(); self.assertEqual(self.s.sent, [])   # only changes

    def test_clip_copy_paste_and_clipboard(self):
        """0.65 Clip Mode: COPY tap + clip, PASTE tap + slot duplicates the clip there."""
        t = self.song._tracks[0]; src = t.clip_slots[0]; src.clip = Clip(src)
        deliver((0x9F, 100, 127)); deliver((0x8F, 100, 0))                  # COPY tap
        self.assertEqual([v for st, c, v in self.s.sent if st == 0xBF and c == 106][-1], 32)
        self.press(0)                                                      # copy track 1 scene 1
        self.assertEqual([v for st, c, v in self.s.sent if st == 0xBF and c in (106, 107, 108)][-3:], [1, 1, 1])
        deliver((0x9F, 101, 127)); deliver((0x8F, 101, 0)); self.press(1 + 8)   # PASTE tap, track 2 scene 2
        self.assertIs(self.song._tracks[1].clip_slots[1].clip, src.clip)
        self.assertEqual([v for st, c, v in self.s.sent if st == 0xBF and c == 106][-1], 1)   # paste done, clip kept
        self.assertNotIn('duplicate', self.song._tracks[2].log)

    def test_scene_arrange_and_track_view(self):
        """0.66: Scene Arrange stores per-scene tracks; launch plays those clips, stops the rest."""
        for i in range(3):
            slot = self.song._tracks[i].clip_slots[0]; slot.clip = Clip(slot)
        self.song._tracks[i].stop_all_clips = None
        for t in self.song._tracks: t.stop_all_clips = (lambda t=t: t.log.append('stop all'))
        for i in range(3): self.song._tracks[i].clip_slots[0].fire = (lambda i=i: self.song._tracks[i].log.append('fire'))
        deliver((0x9F, 102, 127)); deliver((0x8F, 102, 0))              # G#: Scene Arrange on
        self.assertIn((0xBF, 110, 1), self.s.sent)
        self.assertEqual(self.state(0), 7); self.assertEqual(self.state(3), 9)   # T1 on (has a clip), T4 none
        self.assertEqual(self.state(8), 8)                               # scene 2: T1 can play its scene-1 clip, off by default
        self.press(8); self.s.update_display(); self.assertEqual(self.state(8), 7)   # turned on for scene 2
        self.press(8)
        self.press(1)                                                    # T2 off in scene 1
        self.s.update_display(); self.assertEqual(self.state(1), 8)
        self.assertEqual(self.song.data['kamotekeys_arrange'], '0:0,2;1:')
        deliver((0xBE, 30, 127)); deliver((0xBE, 30, 0))                 # top F#: launch scene 1
        self.assertIn('fire', self.song._tracks[0].log); self.assertNotIn('fire', self.song._tracks[1].log)
        self.assertIn('stop all', self.song._tracks[1].log)
        self.song._tracks += [type(self.song._tracks[0])() for _ in range(4)]
        for _ in range(8): deliver((0xBE, 32, 127))                      # 0.81: select track 9 -> view 2-9
        self.assertEqual(self.s._track, 1); self.assertIn((0xBF, 109, 1), self.s.sent)
        for _ in range(8): deliver((0xBE, 31, 127))
        self.assertEqual(self.s._track, 0)

    def test_step_mode_times_out_without_heartbeat(self):
        import sys; kk_mod = sys.modules[type(self.s).__module__]
        deliver((0xBD, 127, 127)); self.assertTrue(self.s._step.active)
        self.s._step_seen -= kk_mod.STEP_TIMEOUT + 1; self.s.update_display()
        self.assertFalse(self.s._step.active)

    def test_move_clip_up_down(self):
        """0.75: G + top G# / A# moves Live's selected clip a scene up / down."""
        t = self.song._tracks[1]; src = t.clip_slots[0]; src.clip = Clip(src)
        clip = src.clip
        self.song.view.selected_track = TrackProxy(t); self.song.view.selected_scene = self.song.scenes[0]
        deliver((0xBE, 34, 127))                                         # down
        self.assertIsNone(t.clip_slots[0].clip); self.assertIs(t.clip_slots[1].clip, clip)
        self.assertIs(self.song.view.selected_scene, self.song.scenes[1])
        deliver((0xBE, 33, 127))                                         # up again
        self.assertIs(t.clip_slots[0].clip, clip); self.assertIsNone(t.clip_slots[1].clip)

    def test_k1_changes_live_tempo(self):
        """0.79: K1 sends CC 37 = 64 + steps; Live's tempo follows."""
        self.song.tempo = 120.0
        deliver((0xBE, 37, 66)); self.assertEqual(self.song.tempo, 122.0)
        deliver((0xBE, 37, 60)); self.assertEqual(self.song.tempo, 118.0)

    def test_master_finish_next_and_stop(self):
        """0.77: Fader 4 = Live master, SEQ PLAY = finish + next track, G# = STOP."""
        vol = types.SimpleNamespace(value=0.0)
        self.song.master_track = types.SimpleNamespace(mixer_device=types.SimpleNamespace(volume=vol))
        deliver((0xBE, 35, 127)); self.assertAlmostEqual(vol.value, 0.85)
        deliver((0xBE, 35, 0)); self.assertAlmostEqual(vol.value, 0.0)
        a, b = self.song._tracks[0], self.song._tracks[1]
        slot = a.clip_slots[0]; slot.clip = Clip(slot); slot.clip.is_recording = True
        slot.fire = lambda: a.log.append('finish')
        self.song.view.selected_track = TrackProxy(a); self.song.view.selected_scene = self.song.scenes[0]
        deliver((0xBE, 36, 127)); deliver((0xBE, 36, 0))
        self.assertIn('finish', a.log); self.assertTrue(b.arm); self.assertFalse(a.arm)
        self.assertIs(self.song.view.selected_track._t, b)
        c = self.song._tracks[2]; cs = c.clip_slots[0]; cs.clip = Clip(cs)
        cs.stop = lambda: c.log.append('stopped')
        deliver((0x9F, 103, 127)); self.press(2); deliver((0x8F, 103, 0))  # STOP held + clip
        self.assertIn('stopped', c.log); self.assertIsNone(cs.clip.__dict__.get('deleted'))

    def test_sync_request_resends_everything(self):
        self.s.sent.clear(); deliver((0xBF, 127, 127))
        self.assertIn((0xBF, HELLO_CC, 1), self.s.sent); self.assertEqual(len(self.s.sent), 26 + 6 * 6 + 2 + 1 + 1)   # 1.06: the device page is queued (paced); hello, scene, tracks, arrange, tempo x2, highlight, 16 states, clipboard x3; 0.81: 8 names + selected (none) + track number

    def test_only_changes_are_sent(self):
        for _ in range(4): self.s.update_display()          # 1.06: the queued device page goes out first
        self.s.sent.clear(); self.s.update_display(); self.assertEqual(self.s.sent, [])

    def test_mouse_changes_are_reflected(self):
        t = self.song._tracks[4]; t.clip_slots[1].clip = Clip(t.clip_slots[1]); t.clip_slots[1].clip.is_playing = True
        self.s.update_display(); self.assertEqual(self.state(12), 2)

# --------------------------------------------------------- step sequencer
class Listened(object):
    """add_X_listener / remove_X_listener / X_has_listener, as in Live."""
    def __init__(self): object.__setattr__(self, '_cbs', {})
    def __getattr__(self, name):
        if name.startswith('add_') and name.endswith('_listener'):
            return lambda cb, n=name[4:-9]: self._cbs.setdefault(n, []).append(cb)
        if name.startswith('remove_') and name.endswith('_listener'):
            return lambda cb, n=name[7:-9]: self._cbs.get(n, []).remove(cb)
        if name.endswith('_has_listener'):
            return lambda cb, n=name[:-13]: cb in self._cbs.get(n, [])
        raise AttributeError(name)
    def fire(self, name):
        for cb in list(self._cbs.get(name, [])): cb()

class Note(object):
    _ids = [0]
    def __init__(self, spec):
        Note._ids[0] += 1; self.note_id = Note._ids[0]
        self.pitch, self.start_time, self.duration, self.velocity, self.mute = spec.pitch, spec.start_time, spec.duration, spec.velocity, spec.mute
    def copy(self):
        n = Note.__new__(Note); n.__dict__.update(self.__dict__); return n

class MClip(Listened):
    def __init__(self, length=4.0):
        Listened.__init__(self)
        self.is_midi_clip = True; self.name = ''; self.loop_start = 0.0; self.loop_end = length; self.end_marker = length
        self.is_playing = False; self.playing_position = 0.0; self.notes = []
        self.is_recording = False; self.is_triggered = False
    def get_notes_extended(self, from_pitch, pitch_span, from_time, time_span):
        return tuple(n.copy() for n in self.notes if from_pitch <= n.pitch < from_pitch + pitch_span
                     and from_time <= n.start_time < from_time + time_span)
    def add_new_notes(self, specs):
        self.notes += [Note(x) for x in specs]; self.fire('notes')
    def remove_notes_extended(self, from_pitch, pitch_span, from_time, time_span):
        self.notes = [n for n in self.notes if not (from_pitch <= n.pitch < from_pitch + pitch_span
                                                     and from_time <= n.start_time < from_time + time_span)]
        self.fire('notes')
    def apply_note_modifications(self, notes):
        by_id = dict((n.note_id, n) for n in notes)
        for n in self.notes:
            if n.note_id in by_id: n.__dict__.update(by_id[n.note_id].__dict__)
        self.fire('notes')
    def duplicate_loop(self):
        length = self.loop_end - self.loop_start
        self.notes += [Note(MidiNoteSpecification(n.pitch, n.start_time + length, n.duration, n.velocity)) for n in self.notes]
        self.loop_end += length; self.end_marker = self.loop_end; self.fire('notes')

class MSlot(Listened):
    def __init__(self): Listened.__init__(self); self.clip = None; self.is_triggered = False; self.will_record_on_start = False
    @property
    def has_clip(self): return self.clip is not None
    def create_clip(self, length): self.clip = MClip(length); self.fire('has_clip')
    def delete_clip(self): self.clip = None

class DrumPad(object):
    def __init__(self, note): self.note = note; self.chains = []; self.name = 'Pad %d' % note

class DrumRack(object):
    can_have_drum_pads = True
    def __init__(self):
        self.drum_pads = [DrumPad(n) for n in range(128)]
        for n in (36, 38, 42, 46): self.drum_pads[n].chains = ['chain']
        self.drum_pads[36].name, self.drum_pads[38].name = 'Kick', 'Snare'
        self.visible_drum_pads = self.drum_pads[36:52]
        self.view = types.SimpleNamespace(selected_drum_pad=self.drum_pads[36])
        self.chains = []

class MTrack(Listened):
    def __init__(self, rack=True):
        Listened.__init__(self); self.name = 'Drums'; self.has_midi_input = True; self.arm = False; self.can_be_armed = True
        object.__setattr__(self, 'data', {})
        self.devices = [DrumRack()] if rack else []; self.clip_slots = [MSlot() for _ in range(4)]

def _get_data(self, key, default): return self.data.get(key, default)
def _set_data(self, key, value): self.data[key] = value
MTrack.get_data = _get_data; MTrack.set_data = _set_data

class StepSong(object):
    signature_numerator = 4; signature_denominator = 4
    def __init__(self, rack=True):
        self.track = MTrack(rack)
        self.view = Listened()
        object.__setattr__(self.view, 'selected_track', self.track)
        object.__setattr__(self.view, 'highlighted_clip_slot', self.track.clip_slots[0])
        self.visible_tracks = [self.track]; self.scenes = []

class StepTest(unittest.TestCase):
    def setUp(self):
        del registry[:]; del scheduled[:]
        self.song = StepSong()
        self.s = KamoteKeys(CInstance(self.song))
        self.s.sent.clear()
    def mode(self, on): deliver((0xBD, 127, 127 if on else 0))
    def pad(self, i, down=True): deliver(((0x9D if down else 0x8D), 36 + i, 127 if down else 0))
    def tap(self, i): self.pad(i); self.pad(i, False)
    def fn(self, note, down=True): deliver(((0x9D if down else 0x8D), note, 127 if down else 0))
    def press(self, note): self.fn(note); self.fn(note, False)
    def codes(self):
        out = {}
        for st, cc, v in self.s.sent:
            if st == 0xBD and 80 <= cc < 96: out[cc - 80] = v
        return out
    def info(self, cc): return [v for st, c, v in self.s.sent if st == 0xBD and c == cc][-1]
    @property
    def clip(self): return self.song.track.clip_slots[0].clip

    def started(self):
        """Step Mode with a clip (0.66: the first step makes it)."""
        self.mode(True); self.tap(0); self.tap(0)

    def test_entering_creates_a_named_one_bar_clip(self):
        self.mode(True)                                                    # 1.00: no clip until the first step
        self.assertIsNone(self.clip)
        c = self.codes(); self.assertEqual(len(c), 16)
        self.assertEqual(c[0], 1); self.assertEqual(c[15], 1)            # yet the empty 1-bar pattern shows
        self.assertEqual(self.info(100), 3)                               # status: press a step to start
        self.tap(0)
        self.assertIsNotNone(self.clip); self.assertEqual(self.clip.loop_end, 4.0); self.assertEqual(self.clip.name, 'Drums')
        self.assertEqual([n.pitch for n in self.clip.notes], [36])
        self.s.update_display(); self.assertEqual(self.info(100), 0); self.assertEqual(self.info(97), 1)

    def test_step_automation_auto(self):
        class Env(object):
            def __init__(self, v): self.steps = []; self.base = v
            def value_at_time(self, t):
                for a, d, v in reversed(self.steps):
                    if a <= t < a + d: return v
                return self.base
            def insert_step(self, t, d, v): self.steps.append((t, d, v))
        envs = {}
        rack = self.song.track.devices[0]
        rack.can_have_chains = True; rack.parameters = [Param('Device On', 1.0)] + [Param('Macro %d' % i, 0.5) for i in range(1, 9)]
        self.mode(True); self.tap(4)                                       # a note on step 5
        self.clip.automation_envelope = lambda p: envs.get(p.name)
        def create(p): envs[p.name] = Env(p.value); return envs[p.name]
        self.clip.create_automation_envelope = create
        deliver((0xBD, 38, 127))                                           # AUTO on
        self.pad(4); deliver((0xBD, 30 + 1, 64 + 5)); self.pad(4, False)  # step 5 + E2 +5
        env = envs['Macro 2']; self.assertEqual(len(env.steps), 1)
        t, d, v = env.steps[0]; self.assertAlmostEqual(t, 1.0); self.assertAlmostEqual(d, 0.25); self.assertAlmostEqual(v, 0.6)
        self.assertEqual(sorted(n.start_time for n in self.clip.notes), [1.0])   # the step stayed on
        self.fn(68); self.pad(4); self.pad(4, False); self.fn(68, False)   # AUTO + DELETE + step: automation cleared
        self.assertAlmostEqual(env.steps[-1][2], 0.5)
        self.assertEqual(sorted(n.start_time for n in self.clip.notes), [1.0])   # notes untouched

    def test_hold_step_knobs_edit_it(self):
        self.mode(True); deliver((0x9D, 36, 90)); deliver((0x8D, 36, 0))           # pad velocity -> new step velocity
        self.assertEqual([n.velocity for n in self.clip.notes], [90])
        self.pad(0); deliver((0xBD, 20, 64 - 5)); deliver((0xBD, 21, 65)); self.pad(0, False)
        n = self.clip.notes[0]; self.assertEqual((n.velocity, n.duration), (70, 0.5))   # E1 -20, E2 +1 step; still on
        self.pad(0); deliver((0xBD, 22, 65)); self.pad(0, False)
        self.assertEqual(len(self.clip.notes), 2)                                       # E3: repeats 2x
        deliver((0xBD, 21, 65)); self.assertEqual(self.s._step._note_len, 2)             # nothing held: new-step length

    def test_steps_write_real_notes(self):
        self.mode(True); self.tap(0); self.tap(4)
        notes = sorted((n.pitch, n.start_time, n.duration) for n in self.clip.notes)
        self.assertEqual(notes, [(36, 0.0, 0.25), (36, 1.0, 0.25)])
        self.s.update_display()
        self.assertTrue(3 <= self.codes()[0] <= 8)                       # note colour (sent on the press)
        self.tap(0); self.assertEqual([n.start_time for n in self.clip.notes], [1.0])   # off again

    def test_mouse_edits_show_on_pads(self):
        self.started()
        self.clip.add_new_notes((MidiNoteSpecification(36, 0.5, 0.25, 127),))
        self.s.sent.clear(); self.s.update_display()
        self.assertEqual(self.codes().get(2), 8)                          # loudest = brightest

    def test_existing_clip_is_read(self):
        slot = self.song.track.clip_slots[0]; slot.clip = MClip(8.0)
        slot.clip.notes = [Note(MidiNoteSpecification(36, 5.0, 0.25, 64))]
        self.mode(True)
        self.assertEqual(self.info(97), 2)                                # 2 bars = 2 pages
        self.press(62); self.s.update_display()                           # page next
        self.assertEqual(self.info(96), 1); self.assertTrue(3 <= self.codes()[4] <= 8)

    def test_drum_view_selects_the_active_drum(self):
        self.mode(True); self.fn(60)
        c = self.codes()
        self.assertEqual(c[8], 22); self.assertEqual(c[10], 21); self.assertEqual(c[9], 20)   # active, loaded, empty
        self.tap(10); self.fn(60, False)                                  # pad 11 = note 38 (snare)
        self.assertIs(self.song.track.devices[0].view.selected_drum_pad, self.song.track.devices[0].drum_pads[38])
        self.tap(3); self.assertEqual([n.pitch for n in self.clip.notes], [38])

    def drum(self, i): deliver((0x9C, 36 + i, 127)); deliver((0x8C, 36 + i, 0))   # key-zone key = ch 13 pitch
    def pitches(self): return sorted((n.pitch, n.start_time) for n in self.clip.notes)

    def test_drum_keys_clear_and_auto_arm(self):
        """Move-style: drum keys select the sound (kick = drum key 0 too),
        CLEAR + drum key deletes that sound, a CLEAR tap clears the page,
        the track is armed while Step Mode is on."""
        self.mode(True)
        self.assertTrue(self.song.track.arm); self.assertEqual(self.info(103), 64); self.assertEqual(self.info(104), 0)
        self.drum(2); self.s.update_display(); self.assertEqual(self.info(102), 38)     # snare
        self.tap(0); self.tap(4)
        self.drum(0); self.s.update_display(); self.assertEqual(self.info(102), 36)     # kick, then a pad
        self.tap(2)
        self.assertEqual(self.pitches(), [(36, 0.5), (38, 0.0), (38, 1.0)])
        self.fn(68); self.drum(2); self.fn(68, False)                     # CLEAR + snare key
        self.assertEqual(self.pitches(), [(36, 0.5)]); self.assertEqual(self.info(102), 36)
        self.press(68); self.assertEqual(self.clip.notes, [])              # CLEAR tap = clear page
        self.mode(False); self.assertFalse(self.song.track.arm)           # auto-arm released

    def clipboard(self):
        return tuple([v for st, c, v in self.s.sent if st == 0xBF and c == cc][-1] for cc in (106, 107, 108))

    def test_copy_paste(self):
        """0.65: COPY tap, then what to copy; PASTE tap = once, PASTE held = several."""
        self.mode(True); self.tap(0); self.drum(2); self.tap(4)            # kick step 1, snare step 5
        self.press(67); self.assertEqual(self.clipboard()[0], 32)          # COPY armed
        self.tap(4); self.assertEqual(self.clipboard(), (2, 5, 1))          # copied step 5 (page 1)
        self.press(77); self.tap(8)                                        # PASTE tap, then step 9
        self.assertEqual(self.pitches(), [(36, 0.0), (38, 1.0), (38, 2.0)])
        self.tap(12); self.assertEqual(len(self.clip.notes), 4)            # paste ended: step 13 toggles a note
        self.fn(77); self.tap(10); self.tap(14); self.fn(77, False)        # PASTE held: steps 11 and 15
        self.assertIn((38, 2.5), self.pitches()); self.assertIn((38, 3.5), self.pitches())
        self.press(67); self.drum(2)                                       # COPY + snare key = snare lane
        self.assertEqual(self.clipboard()[:2], (3, 38))
        self.press(77); self.drum(6)                                       # PASTE + key 6 (42) = onto the hat
        self.assertEqual(sorted(t for p, t in self.pitches() if p == 42), sorted(t for p, t in self.pitches() if p == 38))
        self.fn(63); self.pad(1); self.pad(1, False); self.fn(63, False)   # 2 bars
        self.press(78)                                                     # BARS view
        self.press(67); self.tap(0); self.assertEqual(self.clipboard()[:2], (4, 1))   # copy bar 1
        self.clip.remove_notes_extended(0, 128, 4.0 - 1e-4, 4.0)
        self.press(77); self.tap(1)                                        # paste onto bar 2
        self.assertEqual(sorted(t for p, t in self.pitches() if p == 36), [0.0, 4.0])
        self.press(77); self.press(77); self.assertEqual(self.clipboard()[0] & 64, 0)   # tap twice: cancelled

    def test_length_bars_double_resolution_and_follow(self):
        self.mode(True)
        self.tap(0); self.tap(4)                                          # kick on beats 1 and 2
        self.fn(63); self.s.update_display()
        c = self.codes(); self.assertEqual((c[0], c[1], c[2]), (19, 18, 18))   # LENGTH held: bar view (shown, past end)
        self.pad(1); self.pad(1, False); self.fn(63, False)               # LENGTH + pad 2 = 2 bars
        self.assertEqual(self.clip.loop_end, 8.0)
        self.assertEqual(sorted(n.start_time for n in self.clip.notes), [0.0, 1.0, 4.0, 5.0])   # pattern repeated
        self.fn(63); self.pad(0); self.pad(0, False); self.fn(63, False)  # back to 1 bar
        self.assertEqual(self.clip.loop_end, 4.0)
        self.press(64)                                                    # DOUBLE
        self.assertEqual(self.clip.loop_end, 8.0); self.s.update_display(); self.assertEqual(self.info(106), 2)   # 2 bars
        self.press(65); self.s.update_display(); self.assertEqual(self.info(98), 1)          # 1/8
        self.press(65); self.press(65); self.press(65); self.press(65); self.assertEqual(self.info(98), 0)
        self.press(66); self.clip.is_playing = True; self.clip.playing_position = 4.5
        self.s.sent.clear(); self.s.update_display()
        self.assertEqual(self.info(96), 1); self.assertEqual(self.codes().get(2), 10)        # followed, playhead
        self.assertEqual(self.info(105), 2)                                                   # playing bar 2

    def test_chord_pick_note_length_and_bar_toggle(self):
        self.mode(True)
        for n in (48, 51, 55): deliver((0x9C, n, 127))                     # a locked Cm chord: all on ...
        for n in (48, 51, 55): deliver((0x8C, n, 0))                       # ... then all off
        self.s.update_display(); self.assertEqual(self.info(102), 48)
        self.fn(85); self.s.update_display(); self.assertEqual(self.codes()[0], 25)   # note length view
        self.pad(3); self.pad(3, False); self.fn(85, False)               # 4/16 = a quarter bar
        self.tap(0)
        self.assertEqual(sorted((n.pitch, n.duration) for n in self.clip.notes), [(48, 1.0), (51, 1.0), (55, 1.0)])
        self.tap(0); self.assertEqual(self.clip.notes, [])                  # the whole chord comes off
        self.tap(2)                                                        # 0.99: step 3, then hold it +
        self.pad(2); self.fn(85); self.pad(7); self.pad(7, False); self.fn(85, False); self.pad(2, False)   # NOTE LENGTH + pad 8
        self.assertEqual(sorted(set(n.duration for n in self.clip.notes)), [2.0])   # 8/16 = half a bar, the step stays
        self.tap(2); self.assertEqual(self.clip.notes, [])
        self.press(78); self.s.update_display(); self.assertEqual(self.codes()[0], 19)   # BARS tap: bar view stays
        self.tap(0); self.s.update_display(); self.assertIn(self.codes()[0], (1, 13, 14, 15))   # bar picked: pattern again

    def test_clear_step_and_play_on_exit(self):
        self.mode(True); self.tap(0); self.drum(2); self.tap(0); self.tap(1)
        self.fn(68); self.pad(0); self.pad(0, False); self.fn(68, False)  # CLEAR + step 1: kick and snare go
        self.assertEqual(self.pitches(), [(38, 0.25)])
        slot = self.song.track.clip_slots[0]; slot.fired = 0
        slot.fire = lambda: setattr(slot, 'fired', slot.fired + 1)
        slot.stop = lambda: setattr(slot, 'fired', slot.fired - 1)
        self.press(87); self.assertEqual(slot.fired, 1)                   # 0.67: PARA (F_PLAY) plays the clip
        self.clip.is_playing = True; self.press(87); self.assertEqual(slot.fired, 0)   # and stops it
        self.clip.is_playing = False; deliver((0xBD, 127, 0)); self.assertEqual(slot.fired, 0)   # leaving does not play

    def test_delete_bar_in_bar_view(self):
        """0.74: DELETE + bar: a short press deletes the bar (later bars move up,
        the clip gets shorter); held 3 s it only clears the bar."""
        import sys; mod = sys.modules[type(self.s._step).__module__]
        self.mode(True); self.tap(0)
        self.fn(63); self.pad(2); self.pad(2, False); self.fn(63, False)   # 3 bars, kick on beat 1 of each
        self.drum(2); self.tap(8)                                          # bar 1 snare at beat 3
        self.press(62); self.drum(6); self.tap(4)                          # page 2: hat at bar 2 beat 2
        self.press(61)
        self.assertEqual(self.clip.loop_end, 12.0)
        self.press(78)                                                     # BARS view
        self.fn(68); self.pad(1); self.pad(1, False); self.fn(68, False)  # DELETE + bar 2 (short)
        self.assertEqual(self.clip.loop_end, 8.0)                          # one bar shorter
        self.assertEqual(self.pitches(), [(36, 0.0), (36, 4.0), (38, 2.0)])   # bar 3 moved up, hat gone
        self.assertTrue(self.s._step._bars_view)
        self.fn(68); self.pad(1)                                           # DELETE + bar 2 held 3 s
        self.s._step._bar_delete[1] -= mod.BAR_CLEAR_HOLD + 0.1; self.s.update_display()
        self.pad(1, False); self.fn(68, False)
        self.assertEqual(self.clip.loop_end, 8.0)                          # length kept
        self.assertEqual(self.pitches(), [(36, 0.0), (38, 2.0)])          # bar 2 cleared only

    def test_existing_clip_shows_its_notes_and_empty_clip_removed(self):
        """0.77: entering on an existing clip selects a pitch that has notes;
        an empty clip made by Step Mode is deleted on leaving."""
        slot = self.song.track.clip_slots[0]; slot.clip = MClip(4.0)
        slot.clip.notes = [Note(MidiNoteSpecification(42, 0.0, 0.25, 100)), Note(MidiNoteSpecification(42, 1.0, 0.25, 100))]
        self.mode(True); self.s.update_display()
        self.assertEqual(self.info(102), 42); self.assertTrue(3 <= self.codes()[0] <= 8)
        self.mode(False)
        self.assertIsNotNone(slot.clip)                                    # not ours: kept
        other = self.song.track.clip_slots[1]
        object.__setattr__(self.song.view, 'highlighted_clip_slot', other)
        self.mode(True); self.assertIsNone(other.clip)                    # 1.00: no clip on entering
        self.tap(0); self.assertIsNotNone(other.clip)                     # made by the first step
        self.press(68)                                                     # DELETE tap: the page's notes go
        self.mode(False); self.assertIsNone(other.clip)                   # empty again: removed
        # 0.99: moving to another slot while in Step Mode removes the empty clip it made
        self.mode(True); self.tap(0); self.press(68); self.assertIsNotNone(other.clip)
        third = self.song.track.clip_slots[2]
        object.__setattr__(self.song.view, 'highlighted_clip_slot', third)
        self.song.view.fire('selected_scene'); run_scheduled()
        self.assertIsNone(other.clip); self.assertIsNone(third.clip)     # left behind: gone; none made here
        self.tap(0)                                                        # a step: the clip has a note now
        object.__setattr__(self.song.view, 'highlighted_clip_slot', other)
        self.song.view.fire('selected_scene'); run_scheduled()
        self.assertIsNotNone(third.clip)                                   # not empty: kept
        self.mode(False)

    def test_bars_key_ghosts_repeats_and_key_prefs(self):
        self.mode(True)
        self.fn(63); self.pad(3); self.pad(3, False); self.fn(63, False)  # 4 bars
        self.fn(78); self.pad(2); self.pad(2, False); self.fn(78, False)  # BARS + pad 3 = show bar 3
        self.s.update_display(); self.assertEqual(self.info(96), 2)
        self.press(62); self.press(61); self.press(61); self.press(61)    # page back to 1
        self.drum(2); self.tap(0); self.drum(6); self.tap(0); self.drum(10); self.tap(0)   # snare, hat, open hat on step 1
        self.drum(0); self.s.update_display()
        self.assertEqual(self.codes()[0], 15)                            # kick view: 3 other sounds = strongest tint
        self.drum(6); self.s.update_display(); self.assertEqual(self.codes()[0] in (3, 4, 5, 6, 7, 8), True)
        self.fn(84); self.pad(4); self.pad(4, False); self.fn(84, False)  # repeat 3 + step 5
        hits = sorted(n.start_time for n in self.clip.notes if n.pitch == 42 and 1.0 <= n.start_time < 1.25)
        self.assertEqual(len(hits), 3); self.s.update_display(); self.assertEqual(self.codes()[4], 16)
        self.press(80); self.s.update_display(); self.assertEqual(self.info(103), 65)     # OCT + (remembered)
        self.press(81); self.s.update_display(); self.assertEqual(self.info(104), 1)      # SEQ: scale keys
        self.assertEqual(self.song.track.data['kamotekeys_step'], '1,1')
        self.mode(False); self.mode(True); self.s.update_display()
        self.assertEqual((self.info(103), self.info(104)), (65, 1))       # same track: same keys

    def test_playhead_only_on_shown_page_and_light(self):
        self.started(); self.s.update_display(); self.clip.is_playing = True; self.clip.playing_position = 1.0
        self.s.sent.clear(); self.s.update_display(); self.assertEqual(self.codes(), {4: 10})   # only the change
        self.s.sent.clear(); self.s.update_display(); self.assertEqual(self.s.sent, [])           # nothing new

    def test_velocity_tie_copy_clear(self):
        self.mode(True); self.tap(0)
        self.pad(0); self.press(69); self.pad(0, False)                   # hold step + velocity 1
        self.assertEqual([n.velocity for n in self.clip.notes], [32])
        self.pad(4); self.pad(7); self.pad(7, False); self.pad(4, False)  # tie steps 5-8
        tie = [n for n in self.clip.notes if n.start_time == 1.0][0]; self.assertEqual(tie.duration, 1.0)
        self.s.update_display(); self.assertEqual(self.codes().get(5), 9)   # inside the long note
        self.press(68); self.assertEqual(self.clip.notes, [])              # CLEAR tap = the page

    def test_no_drum_rack_and_deleted_clip(self):
        self.song = StepSong(rack=False); del registry[:]
        self.s = KamoteKeys(CInstance(self.song)); self.s.sent.clear()
        self.mode(True); self.tap(0); self.s.update_display(); self.assertEqual(self.info(100), 1)
        self.assertEqual([n.pitch for n in self.clip.notes], [36])   # still sequences C1
        slot = self.song.track.clip_slots[0]; slot.clip = None; slot.fire('has_clip')
        self.assertEqual(len(scheduled), 1)                               # rebind deferred, not in the listener
        run_scheduled(); self.assertIsNone(slot.clip)                      # 1.00: deleted: no new clip
        self.s.update_display(); self.assertEqual(self.codes()[0], 1)       # the step pads still show
        self.tap(0); self.assertIsNotNone(slot.clip)                       # the first step makes one

    def test_leaving_stops_listening(self):
        self.started(); clip = self.clip; self.mode(False)
        self.assertFalse(clip._cbs.get('notes')); self.s.sent.clear(); self.s.update_display()
        self.assertFalse([m for m in self.s.sent if m[0] == 0xBD])

if __name__ == '__main__':
    unittest.main(verbosity=1)
