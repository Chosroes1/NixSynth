"""Self-contained fixtures. Playback tests always use mpv's null audio device."""
from fractions import Fraction
from pathlib import Path
import shutil
import tempfile
import time
import unittest

import numpy as np
import soundfile as sf

from studio import Study, beat, draw, width
from terminal_io import commands, mouse_event
from pluck import RATE, render
from transport import render_tracks
from model import track


class StudioTests(unittest.TestCase):
    def setUp(self):
        self.study = Study(silent=True)
        self.addCleanup(self.study.player.close)

    def keys(self, *keys):
        for key in keys:
            self.study.action(key)

    def test_view_switch_and_family(self):
        s = self.study
        ref = s.current["ref"]
        for key in ("2", "3", "4", "1"):
            s.action(key)
            self.assertEqual(s.current["ref"],ref)
        for path in ("d","a","b","c"):
            s.action("]")
            self.assertEqual(s.current["ref"]["path"][0],path)
            self.assertEqual(s.current["ref"]["event"],"hit")

    def test_guarded_edits(self):
        s = self.study
        original = s.edits()
        self.keys("q","up","down","\x7f",("pick",.8),"\x03")
        self.assertEqual(s.edits(),original)
        self.assertFalse(s.quit)
        self.keys("i","up","\t","down","\t","up")
        self.assertEqual(s.current["edit"]["set"], {"params":{"pick":.405},"velocity":.94})
        self.assertEqual(s.current["edit"]["transpose"],1)
        self.keys("\x7f")
        self.assertNotIn("transpose",s.current["edit"])
        self.assertEqual(s.note["velocity"],.94)
        self.keys("esc")
        self.assertEqual(s.edits(),original)
        self.assertFalse(s.undo)
        self.keys("i","up","up","\r","u")
        self.assertEqual(s.edits(),original)
        self.keys("r",":","q","\r","\x11")
        self.assertFalse(s.quit)
        self.assertIn("Unsaved",s.message)
        self.keys(*":q!\r")
        self.assertTrue(s.quit)

    def test_save_reload(self):
        s = self.study
        self.keys("i","right","up","\r")
        with tempfile.TemporaryDirectory() as tmp:
            path = s.save(Path(tmp))
            self.assertEqual(Study(session=path).edits(),s.edits())
            self.assertNotEqual(path,s.save(Path(tmp)))
            self.keys(*":q\r")
            self.assertTrue(s.quit)

    def test_mouse_and_scope(self):
        s = self.study
        c = draw(s,112,30)
        x,y = next(pos for pos,hit in c.hits.items() if hit == ("event",9))
        seq = f"\x1b[<0;{x+1};{y+1}M".encode()
        self.assertEqual(list(commands(seq[:-1])),[])
        keys = [key for key,_ in commands(seq+b"\x1b[A\x1b[C")]
        self.assertEqual(keys,[("down",x,y),"up","right"])
        mouse_event(s,c,keys[0])
        self.assertEqual(s.index,9)
        before = draw(s,112,30)
        self.keys("i", next(hit for hit in before.hits.values() if hit[0]=="pick" and .69<hit[1]<.71))
        self.assertEqual(s.note["params"]["pick"],.7)
        after = draw(s,112,30)
        self.assertNotEqual([row[77:] for row in before.rows[16:27]], [row[77:] for row in after.rows[16:27]])

    def test_zoom_pan_split_and_note_drag(self):
        s = self.study
        c = draw(s,112,30)
        left,top,cols,bottom = c.grid
        mouse_event(s,c,("in",left+cols//2,top))
        self.assertEqual(s.span,8)
        self.assertAlmostEqual(s.start+8*(cols//2)/cols,16*(cols//2)/cols)
        c = draw(s,112,30)
        x,y = next((x,y) for x in range(10,30) for y in range(top,bottom) if (x,y) not in c.hits)
        mouse_event(s,c,("down",x,y))
        start = s.start
        mouse_event(s,c,("drag",x-5,y+2))
        mouse_event(s,c,("up",x-5,y+2))
        self.assertGreater(s.start,start)
        mouse_event(s,c,("down",c.divider,10))
        mouse_event(s,c,("up",c.divider-7,10))
        split = draw(s,112,30)
        self.assertEqual(split.divider,c.divider-7)
        i = s.index
        x,y = next(pos for pos,hit in split.hits.items() if hit==("event",i))
        ref = s.current["ref"]
        self.keys("i")
        mouse_event(s,split,("down",x,y))
        mouse_event(s,split,("up",x+8,y-1))
        self.assertEqual(s.current["ref"],ref)
        self.assertNotEqual(s.index,i)
        self.assertEqual(s.note["pitch"],70)
        self.assertGreater(beat(s.note["at"]),8)
        self.assertEqual((beat(s.note["at"])*12).denominator,1)
        self.keys("esc")
        self.assertEqual(s.index,i)
        self.assertEqual(beat(s.note["at"]),8)

    def test_layout(self):
        for s in (self.study,Study(wide=True)):
            for w,h in ((48,16),(64,32),(112,18),(80,24),(112,30),(156,50)):
                for tab in range(4):
                    s.tab=tab
                    screen=draw(s,w,h)
                    lines=list(screen.lines(False))
                    self.assertEqual(len(lines),h)
                    self.assertTrue(all(width(row)==w for row in lines))
                    if tab < 3:
                        self.assertIn(("event",s.index),screen.hits.values())
                    self.assertEqual(screen.divider is not None,w>=80 and h>=24)
                    self.assertIn("NORMAL",lines[-2])
        self.assertIn("48 × 16",next(draw(self.study,42,14).lines(False)))

    def test_wide_tracks(self):
        s = Study(wide=True,silent=True)
        self.addCleanup(s.player.close)
        self.assertEqual((len(s.events),s.length),(288,64))
        self.assertEqual(set(s.tracks),{"air","sub","high","low"})
        s.execute("solo air")
        self.assertEqual(s.audible(),{"air"})
        s.execute("mute air")
        self.assertFalse(s.audible())
        s.execute("solo high")
        self.assertEqual(s.audible(),{"high"})
        s.action("down")
        self.assertEqual(s.name,"air")
        s.execute("seek 91/2")
        self.assertEqual(s.player.at,Fraction(91,2))
        self.assertLessEqual(s.start,s.player.at)
        self.assertEqual(s.edits(),[])
        for name,e in zip(s.names,s.result["events"],strict=True):
            self.assertEqual(name,track(e))

    def test_audio_isolation(self):
        s = self.study
        tracks = render_tracks(s.result,s.bpm,s.names)
        full = sum(tracks.values())
        self.assertLessEqual(abs(full).max(),.65001)
        for name,data in tracks.items():
            events = [e for e in s.events if track(e)==name]
            expected = render({**s.result,"events":events},s.bpm)
            self.assertGreater(np.max(abs(data)),.01)
            expected *= abs(data).max()/abs(expected).max()
            np.testing.assert_allclose(data[:len(expected)],expected,atol=1e-6)
            self.assertFalse(data[len(expected):].any())

    @unittest.skipUnless(shutil.which("mpv"),"mpv unavailable")
    def test_transport_null(self):
        s = self.study
        p = s.player
        def wait_until(check):
            deadline = time.monotonic()+10
            while not check() and time.monotonic()<deadline:
                s.tick()
                self.assertFalse(s.message,s.message)
                time.sleep(.04)
            self.assertTrue(check(),(p.state,p.at))
        s.execute("solo low")
        self.keys(" ")
        wait_until(lambda:p.at>.2)
        buf,rate=sf.read(Path(p.temp.name)/"preview.wav")
        self.assertEqual(rate,RATE)
        np.testing.assert_allclose(buf,p.cache[1]["low"],atol=2**-22)
        self.keys(" ")
        paused = p.at
        self.assertEqual(p.state,"PAUSE")
        self.keys(" ")
        wait_until(lambda:p.at>paused+.1)
        s.execute("seek 14")
        wait_until(lambda:p.at>14.1)
        self.keys("L")
        wait_until(lambda:p.active and .1<p.at<2)
        self.keys("0")
        self.assertEqual((p.state,p.at),("STOP",0))
