/* SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
 * Main screen: piano, pad map, header, big text, status line.
 * Part of core/screen.c: #included there, never compiled on its own (the
 * hash-locked SDK build gives -Oz only to that file). */
/* --------------------------------------------------------------- piano */
static const int8_t white_of_pc[12] = {0, -1, 1, -1, 2, 3, -1, 4, -1, 5, -1, 6};
static int note_center(int note)    /* world pixels */
{
    int octave = note / 12, pc = note % 12;
    if (white_of_pc[pc] >= 0) return (octave * 7 + white_of_pc[pc]) * WK + WK / 2;
    return (octave * 7 + white_of_pc[pc - 1] + 1) * WK;
}
/* 0.93: the piano stays put while the notes are on screen; when one is not,
 * it moves so the view starts on the C below the lowest note (or, for a
 * chord too wide for that, just left of it). Gentle 0.3 s ease-in-out. */
enum { PIANO_GLIDE_MS = 300 };
static void piano_target(uint32_t now)
{
    if (!sounding_n) return;   /* nothing sounding: stay where the last notes were */
    int lo = note_center(sounding[0]), hi = note_center(sounding[sounding_n - 1]);
    int left = view_to16 / 16;
    if (lo - WK / 2 >= left && hi + WK / 2 <= left + 240) return;   /* all visible: no move */
    int octave_c = (sounding[0] / 12) * 7 * WK;                      /* the C at or below the lowest note */
    int target = hi + WK / 2 <= octave_c + 240 ? octave_c : lo - WK;
    if (target * 16 == view_to16) return;
    view_from16 = view_x16; view_to16 = target * 16; view_started = now;
}
static void piano_animate(uint32_t now)
{
    uint32_t t = now - view_started;
    if (t >= PIANO_GLIDE_MS) { view_x16 = view_to16; return; }
    /* Smoothstep (ease in and out); redirection restarts from here. */
    int32_t k = (int32_t)(t * 1024U / PIANO_GLIDE_MS);
    int32_t e = (int32_t)((int64_t)k * k / 1024 * (3 * 1024 - 2 * k) / 1024);
    view_x16 = view_from16 + (int32_t)((int64_t)(view_to16 - view_from16) * e / 1024);
}
static uint16_t note_colour(int note)
{
    if (sounding_n > 1 && chord_root_shown >= 0) return note == chord_root_shown ? CYAN : ORANGE;
    return GREEN;
}
static unsigned is_sounding(int note)
{
    for (unsigned i = 0; i < sounding_n; ++i) if (sounding[i] == note) return 1;
    return 0;
}
static void draw_piano(void)
{
    const struct widget *w = &widgets[W_PIANO];
    fill(0, w->y, 240, w->h, BG);
    fill(0, PIANO_TOP - 2, 240, 1, PANEL2);
    int offset = piano_offset;
    /* 0.84: Normal Mode with nothing sounding also marks the chosen scale
     * (root cyan, other scale notes teal). */
    unsigned scale_view = kk.mode == KK_MODE_KEY_SCALE || kk_pad_scale_on_keys() || kk.mode == KK_MODE_NORMAL || kk.mode == KK_MODE_PAD_SCALE;   /* 0.93: also while keys sound (no blinking) */
    /* 1.10: once per band, not per pixel: which notes sound, which pitch
     * classes are in the scale, and the four tint colours. */
    uint32_t on[4] = {0, 0, 0, 0};
    for (unsigned i = 0; i < sounding_n; ++i) if (sounding[i] < 128) on[sounding[i] >> 5] |= 1U << (sounding[i] & 31U);
    unsigned in_scale = 0;
    for (unsigned pc = 0; pc < 12; ++pc) if (kk_in_scale(&kk.scale, 60 + (int)pc)) in_scale |= 1U << ((60U + pc) % 12U);
    if (!scale_view) in_scale = 0;
    unsigned root = kk.scale.root % 12U;
    const uint16_t black_tint[2][2] = {{blend565(BLACK_KEY, TEAL, 60), blend565(BLACK_KEY, TEAL, 200)}, {blend565(BLACK_KEY, CYAN, 60), blend565(BLACK_KEY, CYAN, 200)}};
    const uint16_t white_tint[2] = {blend565(WHITE_KEY, TEAL, 34), blend565(WHITE_KEY, CYAN, 34)};
#define SOUNDING(n) ((on[(n) >> 5] >> ((n) & 31)) & 1U)
    for (int y = clip_y0; y < clip_y1; ++y) {
        if (y < PIANO_TOP || y >= PIANO_TOP + WHITE_H) continue;
        int ky = y - PIANO_TOP;
        for (int x = clip_x0; x < clip_x1; ++x) {
            int wx = x + offset;
            if (wx < 0) { dot(x, y, BG); continue; }
            int wi = wx / WK, within = wx - wi * WK;
            int octave = wi / 7, idx = wi % 7;
            static const uint8_t white_pc[7] = {0, 2, 4, 5, 7, 9, 11};
            int note = octave * 12 + white_pc[idx];
            uint16_t c = WHITE_KEY;
            /* Black keys sit centred on the boundary after C, D, F, G, A. */
            int black = -1;
            if (ky < BLACK_H) {
                if (within >= WK - BK / 2 && idx != 2 && idx != 6) black = note + 1;
                else if (within < BK - BK / 2 && idx != 0 && idx != 3) black = note - 1;
            }
            if (black >= 0) {
                c = black <= 127 && SOUNDING(black) ? note_colour(black) : BLACK_KEY;
                if (c == BLACK_KEY && black <= 127 && ((in_scale >> (black % 12)) & 1U)) {
                    /* 0.89: the whole scale key is tinted, with a brighter mark at its tip. */
                    unsigned mark = ky > BLACK_H - 9 && ky < BLACK_H - 3 && within != WK - BK / 2 && within != BK - BK / 2 - 1;
                    c = black_tint[(unsigned)black % 12 == root][mark];
                }
            } else {
                if (note > 127) c = FAINT;
                else if (SOUNDING(note)) c = note_colour(note);
                else if ((in_scale >> (note % 12)) & 1U) {
                    /* 0.89: a soft tint over the whole key and a clear mark near the bottom. */
                    unsigned is_root = (unsigned)note % 12 == root;
                    unsigned mark = ky > WHITE_H - 11 && ky < WHITE_H - 4 && within > 3 && within < WK - 3;
                    c = mark ? (is_root ? CYAN : TEAL) : white_tint[is_root];
                }
                if (within == 0) c = KEY_LINE;
                if (ky == WHITE_H - 1) c = KEY_LINE;
            }
            /* C labels along the bottom edge keep orientation while scrolling. */
            dot(x, y, c);
        }
    }
#undef SOUNDING
    /* Octave labels under each C ("C4"). */
    int first = offset / (7 * WK);
    for (int octave = first; octave <= first + 3; ++octave) {
        int x = octave * 7 * WK - offset;
        char label[5]; kk_note_label(label, octave * 12);
        if (x > -20 && x < 240 && octave * 12 <= 127) text(x + 3, PIANO_TOP + WHITE_H - 14, label, 1, DIM);
    }
}
/* 2 x 8 pad map for Pad Scale and Drum modes. */
static void draw_pads(void)
{
    const struct widget *w = &widgets[W_PIANO];
    fill(0, w->y, 240, w->h, BG);
    for (unsigned pad = 0; pad < KK_PADS; ++pad) {
        int x = 1 + (int)(pad % 8) * 30, y = kk.mode == KK_MODE_CLIP ? w->y + 2 + (int)(pad / 8) * 38 : w->y + 3 + (int)(pad / 8) * 32;
        unsigned channel;
        int note = kk_pad_note(pad, &channel);
        uint16_t base = c565(kk_led_pad_base(pad));
        unsigned lit = kk_pad_lit(pad);
        pill(x, y, 28, 30, note < 0 ? PANEL : blend565(PANEL, base, lit ? 230 : 70));
        char label[6];
        if (kk.mode == KK_MODE_STEP) {
            /* Step number on the shown page (D1..D16 while picking a drum). */
            unsigned code = kk_midi_step_code(pad), drum = kk_midi_step_info(KK_STEP_DRUMVIEW_CC);
            unsigned n = drum ? pad + 1 : kk_midi_step_info(KK_STEP_PAGE_CC) * 16U + pad + 1;
            char *q = label; if (drum) *q++ = 'D';
            decimal(q, (int)(n > 999 ? 999 : n));
            unsigned strong = lit || (code >= KK_STEPC_NOTE_1 && code <= KK_STEPC_PLAY_NOTE) || code == KK_STEPC_DRUM_ACTIVE;
            pill(x, y, 28, 30, blend565(PANEL, base, strong ? 220 : code == KK_STEPC_OUTSIDE ? 20 : 70));
            text_center(x + 14, y + 12, label, 1, strong ? BG : TEXT);
            continue;
        }
        if (kk.mode == KK_MODE_CLIP) {
            /* 0.81: real track number (follows the 8-track view) and the first
             * letters of the track's name on taller tiles. 0.99 Scene Mode:
             * the top row is S1..S8 (the scene names), the bottom row unused. */
            unsigned scenes = kk.clip_pads == KK_CLIP_PADS_SCENES;
            if (scenes && pad >= 8) { pill(x, y, 28, 36, PANEL); continue; }
            unsigned track = scenes ? kk_midi_host_scene() + pad + 1 : kk_midi_host_tracks() + pad % 8 + 1;
            { char *q = label; if (scenes && track < 100) *q++ = 'S'; decimal(q, (int)(track > 999 ? 999 : track)); }
            char shortname[5]; const char *full = kk_midi_track_name(pad % 8);
            unsigned k = 0; while (k < 4 && full[k]) { shortname[k] = full[k]; ++k; } shortname[k] = 0;
            unsigned level, st = kk_midi_clip_state(pad);
            uint16_t c = c565(kk_led_pad_base(pad));
            (void)level;
            unsigned strong = st == KK_CLIP_PLAYING || st == KK_CLIP_RECORDING || st == KK_CLIP_QUEUED ||
                              st == KK_CLIP_QUEUED_RECORD || lit;
            pill(x, y, 28, 36, blend565(PANEL, c, strong ? 220 : st == KK_CLIP_STOPPED ? 110 : 25));
            text_center(x + 14, y + 7, label, 1, strong ? BG : TEXT);
            if (shortname[0]) text_center(x + 14, y + 21, shortname, 1, strong ? BG : DIM);
            continue;
        }
        if (note < 0) strcpy(label, "--");
        else if (kk.mode == KK_MODE_DRUM) strcpy(label, kk_drum_label(note));
        else kk_note_label(label, note);
        text_center(x + 14, y + 12, label, 1, lit ? BG : TEXT);
    }
}

/* ----------------------------------------------------------- widgets */
static void draw_header(void)
{
    fill(0, 0, 240, 20, BG);
    fill(0, 19, 240, 1, PANEL);
    text(6, 6, KAMOTKEYS_TITLE, 1, TEAL);
#ifndef KK_DEVICE_FM1
    int level = battery_level();                       /* 0.80: battery gauge left of USB / BLE */
    if (level >= 0) {
        uint16_t c = level > 100 ? CYAN : level > 40 ? GREEN : level > 15 ? AMBER : C565(230, 60, 60);
        fill(155, 5, 20, 10, DIM); fill(156, 6, 18, 8, BG); fill(175, 8, 2, 4, DIM);
        int w = level > 100 ? 16 : (level * 16 + 50) / 100;
        if (w < 1) w = 1;
        fill(157, 7, w, 6, c);
        if (level <= 100) { char b[6], *q = decimal(b, level / 10 * 10); append(q, "%"); text_right(152, 6, b, 1, c); }
        else { fill(163, 6, 3, 4, BG); fill(162, 9, 6, 2, BG); fill(164, 10, 3, 4, BG); }   /* USB power: bolt */
    }
#endif
    unsigned ready = fm1_midi_ready_ports();
    pill(180, 4, 25, 12, ready & (1U << FM1_MIDI_USB) ? C565(0, 70, 50) : PANEL);
    text(184, 6, "USB", 1, ready & (1U << FM1_MIDI_USB) ? GREEN : DIM);
    pill(209, 4, 25, 12, ready & (1U << FM1_MIDI_BLE) ? C565(0, 50, 80) : PANEL);
    text(213, 6, "BLE", 1, ready & (1U << FM1_MIDI_BLE) ? CYAN : DIM);
}
static uint16_t mode_colour(void)
{
    static const uint16_t colours[4] = {TEAL, CYAN, GREEN, ORANGE};
    return colours[kk.mode & 3];
}
static void draw_info(void)
{
    const struct widget *w = &widgets[W_INFO];
    fill(0, w->y, 240, w->h, BG);
    const char *name = kk.mode == KK_MODE_PAD_SCALE && kk.keys_scale ? "PAD+KEY SCALE" : kk_mode_name(kk.mode);   /* 1.01 */
    int width = text_width(name, 1) + 12;
    pill(6, w->y + 5, width, 17, blend565(BG, mode_colour(), 70));
    text(12, w->y + 10, name, 1, mode_colour());
    char buf[12], *p = append(buf, "OCT ");
    int octave = kk_active_octave();
    if (octave > 0) *p++ = '+';
    decimal(p, octave);
    int after = text(width + 16, w->y + 10, buf, 1, octave ? AMBER : DIM);
    if (kk_midi_host_protocol()) { pill(after + 4, w->y + 7, 30, 13, C565(0, 60, 30)); text(after + 8, w->y + 10, "LIVE", 1, GREEN); }
    decimal(buf, kk_tempo_bpm());                      /* Live's tempo has priority */
    text_right(206, w->y + 6, buf, 2, kk_midi_host_tempo_x10() ? GREEN : TEXT);
    text(210, w->y + 13, "BPM", 1, DIM);
}
/* 0.65: the script's clipboard, e.g. "COPIED T3 S2", "PASTE: PRESS A PAD (BAR 2)". */
static void copy_line(int y)
{
    unsigned a, b, kind = kk_midi_copy(&a, &b), what = kind & 31U;
    char buf[40], *p = buf;
    if (kind & 64U) p = append(p, "PASTE: PRESS A TARGET  ");
    else if (kind & 32U) { text_center(120, y, "COPY: PRESS WHAT TO COPY", 1, AMBER); return; }
    else if (!what) return;
    else p = append(p, "COPIED ");
    switch (what) {
    case KK_COPY_CLIP: p = append(p, "T"); p = decimal(p, (int)a); p = append(p, " S"); p = decimal(p, (int)b); break;
    case KK_COPY_STEP: p = append(p, "STEP "); p = decimal(p, (int)a); p = append(p, " P"); p = decimal(p, (int)b); break;
    case KK_COPY_SOUND: kk_note_label(p, (int)a); while (*p) ++p; p = append(p, " P"); p = decimal(p, (int)b); break;
    case KK_COPY_BAR: p = append(p, "BAR "); p = decimal(p, (int)a); break;
    default: p = append(p, "-"); break;
    }
    text_center(120, y, buf, 1, kind & 64U ? GREEN : CYAN);
}
static void draw_big(void)
{
    const struct widget *w = &widgets[W_BIG];
    fill(0, w->y, 240, w->h, BG);
    char buf[64];
    if (kk.mode == KK_MODE_STEP) {
        /* Step Mode: page, resolution, follow, and what the script reports. */
        static const char *const res[5] = {"1/16", "1/8", "1/32", "1/16T", "1/8T"};
        unsigned status = kk_midi_step_info(KK_STEP_STATUS_CC), drum = kk_midi_step_info(KK_STEP_DRUMVIEW_CC);
        /* 0.62: the title shows the bar the clip is playing ("BAR 2/4"), or
         * its length when stopped ("4 BARS"). */
        unsigned bar = kk_midi_step_info(KK_STEP_BAR_CC), bars = kk_midi_step_info(KK_STEP_BARS_CC);
        char tbuf[16], *t = tbuf; tbuf[0] = 0;
        if (bars && bar) { t = append(t, "BAR "); t = decimal(t, (int)bar); t = append(t, "/"); t = decimal(t, (int)bars); }
        else if (bars) { t = decimal(t, (int)bars); t = append(t, bars == 1 ? " BAR" : " BARS"); }
        const char *title = !kk_midi_host_protocol() ? "STEP" : drum ? "DRUM PADS" : status == 2 ? "NO MIDI TRACK"
                          : status == 0 && tbuf[0] ? tbuf : "STEP";
        text_center(120, w->y + 14, title, text_width(title, 3) <= 228 ? 3 : 2, drum ? TEAL : status == 2 ? RED : ORANGE);
        char *p = buf;
        if (!kk_midi_host_protocol()) p = append(p, "LOAD THE KAMOTEKEYS REMOTE SCRIPT");
        else if (status == 1) p = append(p, "NO DRUM RACK - NOTE C1");
        else if (status == 2) p = append(p, "SELECT A MIDI TRACK");
        else if (status == 3) p = append(p, "PRESS A STEP TO START A CLIP");
        else {
            p = append(p, "PAGE "); p = decimal(p, (int)kk_midi_step_info(KK_STEP_PAGE_CC) + 1); p = append(p, "/");
            p = decimal(p, (int)kk_midi_step_info(KK_STEP_PAGES_CC)); p = append(p, "  ");
            p = append(p, res[kk_midi_step_info(KK_STEP_RES_CC) % 5]);
            if (kk_midi_step_info(KK_STEP_FOLLOW_CC)) p = append(p, "  FOLLOW");
            p = append(p, "  "); kk_note_label(p, (int)kk_midi_step_info(KK_STEP_ACTIVE_CC)); while (*p) ++p;
            if (kk_midi_step_info(KK_STEP_KEYS_CC)) p = append(p, " SCALE");
            if (kk.chord_mods) p = append(p, kk.step_single ? " SINGLE" : " CHORD");
        }
        text_center(120, w->y + 42, buf, 1, DIM);
        copy_line(w->y + 55);
        return;
    }
    if (kk.mode == KK_MODE_CLIP && kk.clip_action) {
        /* 0.50: OVERDUB (first black key) / DELETE (second) held. */
        text_center(120, w->y + 14, kk.clip_action == 2 ? "DELETE" : kk.clip_action == 3 ? "SELECT" : "OVERDUB", 3,
                    kk.clip_action == 2 ? RED : kk.clip_action == 3 ? CYAN : AMBER);
        text_center(120, w->y + 50, "PRESS A CLIP", 1, TEXT);
        return;
    }
    if (kk.mode == KK_MODE_CLIP && kk_midi_arrange()) {
        /* 0.66 Scene Arrange: pads = which tracks play in these two scenes. */
        text_center(120, w->y + 14, "ARRANGE", 3, GREEN);
        char *p = append(buf, "SCENES "); p = decimal(p, (int)kk_midi_host_scene() + 1); p = append(p, " / ");
        p = decimal(p, (int)kk_midi_host_scene() + 2); p = append(p, "  TRACKS "); p = decimal(p, (int)kk_midi_host_tracks() + 1);
        p = append(p, "-"); decimal(p, (int)kk_midi_host_tracks() + 8);
        text_center(120, w->y + 42, buf, 1, DIM);
        text_center(120, w->y + 55, "TAP: TRACK ON / OFF   TOP F#: LAUNCH", 1, TEXT);
        return;
    }
    if (kk.mode == KK_MODE_CLIP && kk.clip_pads == KK_CLIP_PADS_SCENES && kk_midi_host_protocol()) {
        /* 0.99 Scene Mode: pads 1-8 = the 8 scenes shown; the last one pressed, big. */
        unsigned first = kk_midi_host_scene() + 1, pad = kk.clip_pad % 8;
        text_center(120, w->y + 3, "SCENE MODE", 2, AMBER);
        char *p = append(buf, "SCENE "); p = decimal(p, (int)(first + pad));
        if (kk_midi_track_name(pad)[0]) { p = append(p, " "); append(p, kk_midi_track_name(pad)); }
        unsigned size = text_width(buf, 3) <= 228 ? 3 : text_width(buf, 2) <= 228 ? 2 : 1;
        text_center(120, w->y + 21 + (3 - (int)size) * 4, buf, size, TEXT);
        p = append(buf, "PADS 1-8 = SCENES "); p = decimal(p, (int)first); p = append(p, "-"); decimal(p, (int)first + 7);
        text_center(120, w->y + 47, buf, 1, TEXT);
        copy_line(w->y + 57);
        return;
    }
    if (kk.mode == KK_MODE_CLIP) {
        /* 0.81: clip state small, Live's selected track (number + name) big. */
        static const char *const states[] = {"EMPTY", "STOPPED", "PLAYING", "QUEUED", "RECORDING", "QUEUED REC", "EMPTY (ARMED)"};
        unsigned st = kk_midi_clip_state(kk.clip_pad);
        const char *name = !kk_midi_host_protocol() ? "CLIPS" : st < 7 ? states[st] : "--";
        static const uint16_t colours[7] = {DIM, C565(60, 120, 255), GREEN, AMBER, RED, RED, DIM};
        text_center(120, w->y + 3, name, 2, kk_midi_host_protocol() && st < 7 ? colours[st] : TEXT);
        if (!kk_midi_host_protocol()) { text_center(120, w->y + 30, "LOAD THE KAMOTEKEYS REMOTE SCRIPT", 1, DIM); return; }
        unsigned track = kk_midi_selected_track();
        if (!track) track = kk_midi_host_tracks() + kk.clip_pad % 8 + 1;
        char *p = decimal(buf, (int)track);
        if (kk_midi_track_name(8)[0]) { p = append(p, " "); append(p, kk_midi_track_name(8)); }
        unsigned size = text_width(buf, 3) <= 228 ? 3 : text_width(buf, 2) <= 228 ? 2 : 1;
        text_center(120, w->y + 21 + (3 - (int)size) * 4, buf, size, TEXT);
        p = append(buf, "SCENE "); p = decimal(p, (int)(kk_midi_host_scene() + kk.clip_pad / 8 + 1));
        p = append(p, "  TRACKS "); p = decimal(p, (int)kk_midi_host_tracks() + 1); p = append(p, "-"); p = decimal(p, (int)kk_midi_host_tracks() + 8);
#ifdef KK_CLIP_PRESS_SELECT
        { static const char *const modes[KK_CLIP_PADS_SCENES + 1] = {"  NORMAL", "  PLAY", "  STOP", "  MUTE", "  SCENES"};
          p = append(p, modes[kk.clip_pads <= KK_CLIP_PADS_SCENES ? kk.clip_pads : 0]); }   /* 0.93: what a pad press does */
#endif
        text_center(120, w->y + 47, buf, 1, TEXT);
        copy_line(w->y + 57);
        return;
    }
    const char *name = big_name[0] ? big_name : "--";
    unsigned scale = 3;
    while (scale > 2 && text_width(name, scale) > 228) --scale;
    uint16_t colour = big_kind == 2 ? CYAN : big_kind == 4 ? ORANGE : GREEN;
    /* 0.80: the last name stays well readable after release (was DIM grey). */
    if (!sounding_n && big_kind != 3 && big_kind != 4) colour = big_name[0] ? blend565(TEXT, colour, 110) : DIM;
    text_center(120, w->y + 14 + (3 - (int)scale) * 4, name, scale, colour);
    const char *caption = big_kind == 2 ? "CHORD" : big_kind == 3 ? "PAD NOTE" : big_kind == 4 ? "DRUM"
        : big_kind == 1 ? "NOTE" : "PLAY A KEY";
    if (big_kind == 3 || big_kind == 4) {
        char *p = append(buf, caption); p = append(p, "  PAD "); decimal(p, kk.last_pad + 1);
        caption = buf;
    }
    text_center(120, w->y + 50, caption, 1, DIM);
}
static void draw_scale(void)
{
    const struct widget *w = &widgets[W_SCALE];
    fill(0, w->y, 240, w->h, BG);
    if (w->h < 20) {   /* 0.81 Clip Mode: slim bar */
        fill(6, w->y + 1, 228, 12, PANEL);
        int k = text(12, w->y + 3, kk_note_name(kk.scale.root), 1, CYAN);
        text(k + 6, w->y + 3, kk_scale_name(kk.scale.scale), 1, TEXT);
        return;
    }
    fill(6, w->y + 1, 228, 22, PANEL);
    int x = text(12, w->y + 5, kk_note_name(kk.scale.root), 2, CYAN);
    const char *name = kk_scale_name(kk.scale.scale);
    unsigned scale = text_width(name, 2) <= 222 - (x + 8) ? 2 : 1;
    text(x + 8, w->y + (scale == 2 ? 5 : 9), name, scale, TEXT);
}
static void draw_status(void)
{
    const struct widget *w = &widgets[W_STATUS];
    fill(0, w->y, 240, w->h, BG);
    fill(0, w->y, 240, 1, PANEL);
    char buf[48], *p;   /* "LOCK " + every chord type fits */
    if (kk.arp_on) {
        pill(6, w->y + 5, 26, 12, C565(0, 70, 80)); text(10, w->y + 8, "ARP", 1, CYAN);
        if (kk.arp.mode == KK_ARP_NORMAL) {
            p = append(buf, kk_division_name(kk.arp.division)); p = append(p, " ");
            p = append(p, kk_direction_name(kk.arp.direction)); p = append(p, " "); p = decimal(p, kk.arp.gate); append(p, "%");
        } else if (kk.arp.mode == KK_ARP_CHORD_REPEAT) { p = append(buf, "CHORD REPEAT "); append(p, kk_division_name(kk.arp.division)); }
        else { p = append(buf, kk_arp_type_name(kk.arp.mode)); p = append(p, " "); p = decimal(p, (int)kk_strum_ms()); append(p, "MS"); }
        text(38, w->y + 8, buf, 1, TEXT);
    } else text(10, w->y + 8, "ARP OFF", 1, FAINT);
    if (kk.sustain_on) text_right(234, w->y + 8, "SUSTAIN", 1, GREEN);
    if (kk.anim_active) {
        p = append(buf, "LIGHT SHOW "); p = decimal(p, kk.anim_pattern + 1); p = append(p, "/8  SPEED ");
        p = decimal(p, kk.anim_speed / 10);
        if (kk.show_latched) {   /* 0.94 */
            p = append(p, kk.show_cycle_s ? "  EVERY " : "  LOCKED");
            if (kk.show_cycle_s) { p = decimal(p, kk.show_cycle_s); append(p, "S"); }
        }
        text(10, w->y + 22, buf, 1, CYAN);
        return;
    }
    if (popup_until && (int32_t)(now_ms - popup_until) < 0) {
        text(10, w->y + 22, popup, 1, AMBER);
        return;
    }
    unsigned v = kk_velocity_override();
    p = append(buf, "VEL ");
    if (v) decimal(p, (int)v); else append(p, "NAT");
#ifdef KK_FIXED_VELOCITY
    text(10, w->y + 22, buf, 1, DIM);         /* fixed velocity is the normal case */
#else
    text(10, w->y + 22, buf, 1, v ? AMBER : DIM);
#endif
    if ((kk.chord_mods || kk.chord_lock) && kk.mode <= KK_MODE_KEY_SCALE) {
        static const char *const mods[9] = {"MAJ", "MIN", "DIM", "SUS4", "7", "MAJ7", "6", "9", "SCALE"};
        p = buf; *p = 0;
        if (kk.chord_lock) p = append(p, kk.chord_mods ? "LOCK " : "LOCK");
        for (unsigned i = 0, first = 1; i < 9; ++i)
            if (kk.chord_mods & (1U << i)) { if (!first) p = append(p, "+"); p = append(p, mods[i]); first = 0; }
        text_right(234, w->y + 22, buf, 1, ORANGE);
    } else if (kk_rec_bars()) {   /* 0.91: fixed record length */
        p = append(buf, "REC "); p = decimal(p, (int)kk_rec_bars()); append(p, kk_rec_bars() > 1 ? " BARS" : " BAR");
        text_right(234, w->y + 22, buf, 1, RED);
    } else if (!kk_midi_local()) text_right(234, w->y + 22, "SYNTH OFF", 1, DIM);
}

#ifndef KK_DEVICE_FM1
/* ------------------------------- 1.05 Move-style parameter, full screen */
static void draw_param_full(void)
{
    fill(0, 0, 240, 240, BG);
    char buf[40], *p;
    unsigned count, bank = kk_midi_bank(&count), index, value = kk_midi_macro(&index);
    const char *device = kk_midi_track_name(KK_SLOT_DEVICE);
    if (!device[0]) device = "NO DEVICE";
    /* top: device (cyan) and bank n/m */
    text(8, 8, device, text_width(device, 2) <= 150 ? 2 : 1, CYAN);
    p = append(buf, kk_midi_track_name(KK_SLOT_BANK));
    if (count > 1) { p = append(p, " "); p = decimal(p, (int)bank + 1); p = append(p, "/"); decimal(p, (int)count); }
    text_right(232, 12, buf, 1, DIM);
    fill(8, 30, 224, 1, PANEL2);
    if (param_knob > 7) {                              /* a new device or bank: its 8 knobs */
        unsigned size = text_width(device, 3) <= 228 ? 3 : 2;
        text_center(120, 48, device, size, TEXT);
        text_center(120, 80, kk_midi_track_name(KK_SLOT_BANK), 2, DIM);
        for (unsigned k = 0; k < 8; ++k) {
            int cx = 2 + (int)(k % 4) * 59, cy = 110 + (int)(k / 4) * 62;
            pill(cx, cy, 57, 58, PANEL);
            char label[3] = {'E', (char)('1' + k), 0};
            text(cx + 5, cy + 6, label, 1, CYAN);
            const char *full = kk_midi_track_name(KK_SLOT_KNOBS + k);
            char line[10]; unsigned n = 0;
            for (unsigned row = 0; row < 2; ++row) {            /* two lines of 9 */
                unsigned m = 0; while (m < 9 && full[n]) line[m++] = full[n++];
                line[m] = 0; if (m) text(cx + 4, cy + 22 + (int)row * 12, line, 1, TEXT);
            }
            if (!full[0]) text(cx + 4, cy + 22, "-", 1, FAINT);
        }
        return;
    }
    /* the knob turned: its name and Live's value, big (1.09: from the
     * per-knob cache, so a knob switch shows its value at once) */
    p = append(buf, "E"); decimal(p, (int)param_knob + 1);
    text_center(120, 40, buf, 2, DIM);
    const char *name = kk_midi_track_name(KK_SLOT_KNOBS + param_knob);
    if (!name[0]) name = kk_midi_track_name(KK_SLOT_PARAM);
    unsigned size = 3; while (size > 1 && text_width(name, size) > 228) --size;
    text_center(120, 66, name[0] ? name : "-", size, TEXT);
    const char *val; unsigned kv = kk_midi_knob(param_knob, &val);
    if (kv == KK_FX_NONE) val = "NO DEVICE";
    else if (!val[0]) val = "...";
    size = 6; while (size > 2 && text_width(val, size) > 228) --size;
    text_center(120, 104 + (6 - (int)size) * 4, val, size, kv == KK_FX_NONE ? AMBER : GREEN);
    (void)value; (void)index;
    /* position bar (glides; see param_glide) */
    pill(10, 168, 220, 14, PANEL);
    if (bar_x16 >= 0) { int wbar = 216 * bar_x16 / (126 * 16); if (wbar > 0) pill(12, 170, wbar, 10, CYAN); }
    /* the 8 knobs, small; the one turned in cyan */
    for (unsigned k = 0; k < 8; ++k) {
        int cx = 2 + (int)(k % 4) * 59, cy = 192 + (int)(k / 4) * 24;
        unsigned on = k == param_knob;
        pill(cx, cy, 57, 22, on ? blend565(PANEL, CYAN, 110) : PANEL);
        char nm[10]; const char *full = kk_midi_track_name(KK_SLOT_KNOBS + k);
        unsigned n = 0; while (n < 9 && full[n]) { nm[n] = full[n]; ++n; } nm[n] = 0;
        text(cx + 3, cy + 7, nm[0] ? nm : "-", 1, on ? TEXT : (nm[0] ? DIM : FAINT));
    }
}
#endif
