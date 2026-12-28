"""Exercise mixed project playback through the terminal, without a real device."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

import numpy as np
import soundfile as sf

from studio import Study, address, draw
from pluck import frame
from blocks import BlockRenderer
from production import INPUT_GAIN
from panel import cache_lines

PROJECT = Path(__file__).resolve().parents[1]/"nixscore/examples/porcelain.nix"


def full(study):
    render = BlockRenderer(study.result,study.bpm,study.names,gain=INPUT_GAIN,
                           mix=study.project.mix,active=study.audible())
    return np.concatenate(list(render.blocks(997)))


class ProjectMixTests(unittest.TestCase):
    def test_editor_preview_matches_original_and_revised_full_mix(self):
        s = Study(project=PROJECT,backend="sdl",silent=True)
        self.addCleanup(s.player.close)
        s.index = next(i for i,e in enumerate(s.events) if address(e["ref"])=="bells/b/water/glint")
        s.action("i")
        s.action("up")
        clips = []
        for key,current in (("a",s.edit_base),("b",s),("a",s.edit_base)):
            s.action(key)
            clip,report = s.player.job.result(timeout=8)
            left,right = report["window"]
            self.assertEqual(right,s.panel.window[1]+s.project.mix.tail)
            self.assertEqual(report["gain"],INPUT_GAIN)
            expected = full(current)
            np.testing.assert_array_equal(clip,expected[left:right])
            self.assertTrue(any("Bus" in row for row in cache_lines(report)))
            clips.append(clip)
        self.assertTrue(np.any(clips[0]!=clips[1]))
        np.testing.assert_array_equal(clips[0],clips[2])
        s.action("esc")
        self.assertFalse(s.player.active)
        self.assertIsNone(s.player.output)

    def test_pause_in_tail_resumes_at_the_same_frame(self):
        s = Study(project=PROJECT,backend="sdl",silent=True)
        self.addCleanup(s.player.close)
        output = Mock(driver="test")
        s.player.output = output
        s.action(" ")
        audio,_ = s.player.job.result(timeout=8)
        s.tick()
        offset = frame(s.length,s.bpm)+5000
        output.remaining.return_value = len(audio)-offset
        s.tick()
        self.assertIn("Tail +","".join(draw(s,112,30).lines(False)))
        s.action(" ")
        s.action(" ")
        s.player.job.result(timeout=8)
        s.tick()
        self.assertEqual(s.player.report["startFrame"],offset)
        np.testing.assert_array_equal(output.start.call_args.args[0],audio[offset:])

    def test_mpv_cache_reload_and_invalid_route(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)/"p.nix"
            base = "{ lib }: (import %s { inherit lib; })" % PROJECT
            source.write_text(base)
            s = Study(project=source,silent=True)
            self.addCleanup(lambda:s.player.close())
            s.action(" ")
            path,report = s.player.job.result(timeout=8)
            pcm,_ = sf.read(path,always_2d=True)
            np.testing.assert_allclose(pcm,full(s),rtol=0,atol=2**-23)
            previous = s.player
            source.write_text(base+' // { mix = _: { nodes = {}; output = "bad"; }; }')
            with self.assertRaisesRegex(ValueError,"Unknown mix"):
                s.reload()
            self.assertIs(s.player,previous)
            source.write_text(base+' // { mix = args: { nodes = {}; output = args.tracks.bells; }; }')
            s.reload()
            self.assertIsNot(s.player,previous)
            self.assertEqual(s.project.mix.tail,0)
            s.action(" ")
            path,report = s.player.job.result(timeout=8)
            self.assertEqual(report["current"]["tracks"]["bells"]["action"],"reused")
            pcm,_ = sf.read(path,always_2d=True)
            np.testing.assert_allclose(pcm,full(s),rtol=0,atol=2**-23)
