"""Differential test: our implementation vs original bytecode modules.

Usage: python difftest.py <impl-dir> <module> <probe-name>
"""
import sys, json, random, re

impl, module, probe = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, impl)
m = __import__(module)


def norm(v):
    """Bỏ tiền tố đường dẫn cài đặt để so sánh được giữa hai bản."""
    s = json.dumps(v, ensure_ascii=False, default=repr)
    s = re.sub(r'"[^"]*?/(?:assets|mm_pyc)/(?:assets/)?', '"ASSETS/', s)
    return json.loads(s)


def blocks():
    out = {}
    out['margins'] = [m.cta_margins(h, cam) for h in (720, 1080, 1440, 2160) for cam in (False, True)]
    out['positions'] = [m.cta_position(c, m.cta_margins(1080, False)) for c in m.CTA_CORNERS]
    out['scale'] = [m.cta_scale_filter(i, h) for i in range(4) for h in (720, 1080, 1440, 2160)]
    out['slot'] = [m.cta_slot(i) for i in range(4)]
    out['corner'] = [m.cta_corner_for(i, 'Trái trên') for i in range(4)]
    sched = m.cta_schedule([0, 1, 2, 3], 400, 5, 10, random.Random(11))
    out['sched'] = sched
    out['enable'] = m.cta_enable([s for s, _ in sched], m.cta_slot(0))
    out['sched_sub'] = m.cta_schedule([1, 3], 200, 4, 9, random.Random(7))
    out['sched_empty'] = m.cta_schedule([], 200, 4, 9, random.Random(7))
    return out


def sfx():
    out = {'consts': [list(m.BANK_NAMES), m.DEFAULT_GAIN_DB, m.MIN_GAIN_DB, m.MAX_GAIN_DB]}
    out['names'] = [m.sound_name(0, i) for i in range(5)]
    out['files'] = [str(m.sound_file(0, i)) for i in range(5)]
    r = random.Random(5)
    out['picks'] = [m.pick([True], r) for _ in range(6)]
    out['pick_none'] = m.pick([False], r)
    out['graph_none'] = m.audio_graph(None, -12, 100, 2.0)
    out['graph'] = m.audio_graph((0, 1), -12.5, 100, 2.0)
    out['graph_nofade'] = m.audio_graph((0, 1), 0, 100, 0)
    return out


def transitions():
    out = {'consts': [m.DEFAULT_SECONDS, m.MIN_SECONDS, m.MAX_SECONDS, m.FPS, m.MIX_LABEL, list(m.MIX_POOL), list(m.NAMES)]}
    out['frames'] = [m.frames_for(x) for x in (0, 0.1, 0.3, 0.6, 0.8, 1.0, 1.5, 3, '0.7')]
    out['min'] = [m.min_clip_frames(x) for x in (0, 6, 18, 30)]
    out['pick_fixed'] = [m.pick(n, random.Random(2), None) for n in m.NAMES]
    r = random.Random(2)
    out['pick_mix'] = [m.pick(m.MIX_LABEL, r, None) for _ in range(6)]
    out['pick_mix_prev'] = m.pick(m.MIX_LABEL, r, 'fade')
    durations = {'a': 40, 'b': 150, 'c': 31, 'd': 90}
    seq = iter(['a', 'b', 'c', 'd'] * 20)
    def choose():
        return next(seq)
    r2 = random.Random(3)
    out['plan'] = m.plan_clips(choose, durations.__getitem__, 600, 18, m.MIX_LABEL, r2)
    seq = iter(['a', 'b', 'c', 'd'] * 20)
    out['plan_off'] = m.plan_clips(choose, durations.__getitem__, 300, 0, m.MIX_LABEL, random.Random(4))
    return out


def effects():
    out = {'consts': [list(m.EFFECT_NAMES), list(m.DEFAULT_OFF), m.OPACITY_SCALE, m.MAX_SEGMENTS, m.FADE]}
    out['asset'] = [str(m.asset_file(i)) for i in (0, 5, 17)]
    songs = [(0, 30), (30, 60), (60, 90), (90, 120)]
    out['plan1'] = m.plan_effects([0, 3, 15], songs, 120, True, random.Random(9))
    out['plan_off'] = m.plan_effects([0, 3], songs, 120, False, random.Random(9))
    out['plan_single'] = m.plan_effects([7], songs, 120, True, random.Random(9))
    out['plan_empty'] = m.plan_effects([], songs, 120, True, random.Random(9))
    long_songs = [(i * 3, i * 3 + 3) for i in range(60)]
    out['plan_many'] = m.plan_effects([0, 1, 2, 15], long_songs, 180, True, random.Random(10))
    for name, plan in (('one', out['plan1'][:1]), ('multi', out['plan1']), ('leak', [(0.0, 40.0, 15)])):
        out['filter_' + name] = m.effect_filters(2, 'cur', plan, 1920, 1080, 1.0)
    out['filter_half'] = m.effect_filters(1, 'cur', [(0.0, 12.5, 15), (12.5, 30.0, 0)], 1280, 720, 0.5)
    return out


def clipwave():
    out = {'consts': [list(m.NAMES), m.DEFAULT_CIRCLE_SIZE, m.DEFAULT_LINE_SIZE, m.DEFAULT_OPACITY,
                      list(m.CENTER_LINES), m.CENTER_MARGIN, m.BOTTOM_MARGIN, m.MAX_SPAN]}
    out['asset'] = [str(m.asset_file(i)) for i in (0, 4, 5)]
    out['place'] = [m.placement(i, w, h, cs, ls)
                    for i in range(6) for w, h in ((1920, 1080), (1280, 720), (3840, 2160))
                    for cs, ls in ((70, 60), (100, 100))]
    out['even'] = [m._even(x) for x in (0, 1, 3, 100, 101.9)] + [m._even(x, 2) for x in (0, 1, 3.9)]
    songs = [(0, 30), (30, 61), (61, 250)]
    out['plan'] = m.plan_waves([0, 4, 5], songs, 250, random.Random(13))
    out['plan_one'] = m.plan_waves([2], [(0, 60)], 60, random.Random(13))
    out['plan_empty'] = m.plan_waves([], songs, 250, random.Random(13))
    out['used'] = m.used_clips(out['plan'])
    out['filters'] = m.wave_filters(3, 'cur', out['plan'], 1920, 1080, 70, 60, 100)
    out['filters_alpha'] = m.wave_filters(1, 'cur', [(0.0, 20.0, 4), (20.0, 55.5, 0)], 1280, 720, 45, 80, 55)
    return out


def camera():
    out = {'consts': [list(m.CAM_PARTS), m.CAM_DEFAULTS, list(m.CAM_CLIPS), list(m.CAM_STYLES), m.SCALE]}
    out['label'] = [m.cam_default_label(h) for h in (720, 1080, 1081, 1440, 1441, 2160)]
    out['style'] = [str(m.style_file(i)) for i in range(1, 9)]
    out['escape'] = [m._escape_font(r'C:\Windows\Fonts\consolab.ttf'), m._escape_font('C:/x/y.ttf')]
    cam = dict(m.CAM_DEFAULTS, dot_xy=(120, 130), clock=(300, 130, 38))
    out['filters_full'] = m.camera_filters(2, 'cur', cam, 's.png', 'd.png')
    out['filters_clock_only'] = m.camera_filters(1, 'cur', dict(cam, dot_xy=None), None, None)
    out['filters_static_only'] = m.camera_filters(1, 'cur', dict(cam, clock=None, dot_xy=None), 's.png', None)
    res = m.build_camera(list(m.CAM_PARTS), dict(m.CAM_DEFAULTS), 1920, 1080)
    out['build'] = {
        'keys': sorted(res),
        'static': getattr(res['static'], 'size', None),
        'dot': getattr(res['dot'], 'size', None),
        'dot_xy': res['dot_xy'],
        'clock': res['clock'],
    }
    res2 = m.build_camera(['Khung bo góc', 'Chấm REC'], dict(m.CAM_DEFAULTS, label='4K TEST'), 3840, 2160)
    out['build2'] = {
        'static': getattr(res2['static'], 'size', None),
        'dot': getattr(res2['dot'], 'size', None),
        'dot_xy': res2['dot_xy'],
        'clock': res2['clock'],
    }
    res3 = m.build_camera([], dict(m.CAM_DEFAULTS), 1280, 720)
    out['build3'] = {'static': res3['static'], 'dot': res3['dot'], 'dot_xy': res3['dot_xy'], 'clock': res3['clock']}
    return out


def lyrics():
    out = {}
    out['consts'] = [list(m.SIZE_NAMES), m.DEFAULT_SIZE, m.MIN_PCT, m.MAX_PCT, list(m.POSITIONS),
                     m.CUSTOM, m.DEFAULT_X, m.DEFAULT_Y, list(m.COLORS), m.DEFAULT_COLOR,
                     list(m.STYLE_NAMES), m.DEFAULT_STYLE, m.SAMPLE_TEXT, m.MAX_LINE_SECONDS,
                     m.MIN_LINE_SECONDS, m.FADE_MS, m.PREVIEW_TEXT]
    out['parse_xy'] = [m.parse_xy('50', '90'), m.parse_xy('12,5', '0'), m.parse_xy('100', '100')]
    errs = []
    for a, b in (('abc', '1'), ('101', '1'), ('-1', '5')):
        try:
            m.parse_xy(a, b)
        except ValueError as e:
            errs.append(str(e))
    out['parse_xy_err'] = errs
    out['preset'] = [m.preset_xy(p, s) for p in m.POSITIONS for s in (4.0, 5.5, 9.0, 15.0)]
    out['halfw'] = [m.text_half_width(w, x) for w in (1920, 1280) for x in (0, 100, 960, 1920)]
    out['sizepct'] = [m.size_percent(n, '') for n in ('Nhỏ', 'Vừa', 'Lớn', 'Rất lớn')]
    out['sizepct_custom'] = [m.size_percent('Tự nhập', c) for c in ('3', '4,5', '15')]
    serr = []
    for c in ('', 'abc', '1', '16'):
        try:
            m.size_percent('Tự nhập', c)
        except ValueError as e:
            serr.append(str(e))
    out['sizepct_err'] = serr
    out['color'] = [m.valid_color(c) for c in ('#ff00aa', 'FFFFFF', 'abc', '', '#12345G')]
    out['style'] = [m.style_spec(n) for n in m.STYLE_NAMES] + [m.style_spec('khác')]
    out['clean'] = [m._clean(t) for t in (
        '<00:01.50>Xin chào <00:02.00>em', '<i>nghiêng</i> và <b>đậm</b>',
        'có {\\an8}ngoặc', '  nhiều   khoảng   trắng  ', '<font color="red">chữ</font>')]
    lrc = ("[ar:Ca sĩ]\n[ti:Bài hát]\n[offset:500]\n"
           "[00:01.50]Dòng một\n[00:04.00][00:20.25]Dòng hai\n[00:10.00]\n[01:02,5]Dòng ba\n")
    out['lrc'] = m.parse_lrc(lrc)
    srt = ("1\n00:00:01,500 --> 00:00:04,000\nDòng một\ncó hai dòng\n\n"
           "2\n00:00:04,500 --> 00:00:07,000\n<i>Dòng hai</i>\n\n"
           "3\n00:00:08,000 --> 00:00:10,500\n\n")
    out['srt'] = m.parse_srt(srt)
    out['srt_time'] = [m._srt_time(x) for x in ('00:00:01,500', '01:02:03.250', '10:00:00,000')]
    rows = [(0.0, None, 'Một'), (3.0, None, ''), (4.0, 9.0, 'Hai'), (9.5, None, 'Ba'), (11.0, 25.0, 'Bốn')]
    out['fit'] = m.fit_lines(rows, 20.0)
    out['fit_short'] = m.fit_lines([(0.0, None, 'A'), (0.5, None, 'B'), (19.5, None, 'C')], 20.0)
    out['ass_time'] = [m._ass_time(x) for x in (0, 1.5, 61.234, 3661.999, 36000)]
    ev = [(0.0, 2.5, 'Dòng một'), (3.0, 6.25, 'Dòng {hai} \\ ba')]
    out['ass_def'] = m.build_ass(ev, 1920, 1080, 'Segoe UI', 5.5, 'Dưới', 'FFFFFF', 'Viền đen', 50.0, 90.0)
    out['ass_box'] = m.build_ass(ev, 1280, 720, 'Arial, Bold', 7.0, 'Giữa', '#FFE14D', 'Nền hộp mờ', 50.0, 50.0)
    out['ass_custom'] = m.build_ass(ev, 3840, 2160, 'Segoe UI', 9.0, 'Tự chọn', 'zzz', 'Bóng đổ', 33.3, 77.7)
    out['ass_align2'] = m.build_ass([(0.0, 1.0, 'X')], 1920, 1080, 'Segoe UI', 4.0, 'Dưới', 'FFFFFF', 'Viền đen', 50.0, 90.0)
    out['ass_align5'] = m.build_ass([(0.0, 1.0, 'X')], 1920, 1080, 'Segoe UI', 4.0, 'Giữa', 'FFFFFF', 'Viền đen', 50.0, 50.0)
    out['filter_path'] = [m.filter_path(r'C:\Users\A B\file.ttf'), m.filter_path("C:/it's/x.ass")]
    out['ass_filter'] = m.ass_filter(r'C:\temp\x.ass', r'C:\temp\fonts')
    return out


PROBES = {'blocks': blocks, 'sfx': sfx, 'transitions': transitions, 'effects': effects, 'clipwave': clipwave, 'camera': camera, 'lyrics': lyrics}
print(json.dumps(norm(PROBES[probe]()), ensure_ascii=False, indent=1))
