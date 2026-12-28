"""Project buses on full, cached, revised, shortened and isolated playback."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

import numpy as np
import soundfile as sf

from blocks import BlockRenderer
from evaluate import ROOT
from graph import transfer
from mixgraph import MixGraph
from pluck import compare
from production import INPUT_GAIN, Mixdown, project_pair
from project import Project, binding
from stems import StemCache
from test_project import command
from test_stems import song
from workbench import write_mix


def patch():
    # Delayed path only. A checkpoint between the input and output change
    # would contain stale feedback even though the earlier output still agrees.
    nodes = dict(tap=dict(op="delay",input="@x",frames=10001,feedback=.7,tail=30003),
                 main=dict(op="sum",inputs=["tap","@y"]))
    return MixGraph(dict(nodes=nodes,output="main"),["x","y"])


class ProductionTests(unittest.TestCase):
    def test_insert_function_and_mixed_export(self):
        project = Project(ROOT/"examples/porcelain.nix")
        first = project.original["events"][0]
        table = first["effective"]["params"]["curve"]
        self.assertEqual(project.mix.nodes["wet.shape"]["curve"],table)
        np.testing.assert_array_equal(transfer(np.array([-2,-1,0,1,2]),table),[-1,-1,0,1,1])
        study = project.resolve([binding(first,{"set":{"velocity":.32}})])
        pair = project_pair(study,project.mix)
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            stats = compare(study,directory,pair=pair)
            self.assertEqual(stats["gain"],1)
            path = directory/"direct.wav"
            render = write_mix(study,path,project.mix)
            self.assertEqual(render["sha256"],stats["B"]["sha256"])
            self.assertEqual(sf.info(path).subtype,"PCM_24")
            with self.assertRaises(FileExistsError):
                write_mix(study,path,project.mix)

    def test_monitor_recomputes_the_tail_and_does_not_change_master(self):
        graph = patch()
        direct = graph.monitor("@x")
        self.assertEqual((direct.tail, direct.output), (0, "@x"))
        wet = graph.monitor("tap")
        self.assertEqual((wet.tail, wet.tracks), (30003, {"x"}))
        self.assertEqual(graph.output,"main")
        with self.assertRaisesRegex(ValueError,"Unknown"):
            graph.monitor("typo")

    def test_cli_export_sum_and_rejection(self):
        project = ROOT/"examples/porcelain.nix"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = [root/f"{name}.wav" for name in ("master","bells","return")]
            for key,path in zip(("master","@bells","return"),paths,strict=True):
                report = command(project,"render",path,"--bus",key)
                self.assertEqual(report["bus"],key)
            master,dry,wet = (sf.read(path,always_2d=True)[0] for path in paths)
            self.assertGreater(len(master),len(dry))
            self.assertTrue(wet[len(dry):].any())
            wet[:len(dry)] += dry
            np.testing.assert_allclose(master,wet,atol=2**-22,rtol=0)
            invalid = root/"invalid.wav"
            self.assertIn("Unknown active",command(project,"render",invalid,"--bus","u",status=2))
            self.assertFalse(invalid.exists())

    def test_incremental_history_is_valid_only_before_changed_input(self):
        data = song()
        data["length"]["num"] = 6
        names = ["x"]*4+["y"]
        cache = StemCache()
        state = Mixdown(patch(),997)

        def update(active=None):
            stems = cache.prepare(data,120,names)
            actual = state.update(data,120,names,stems,active)
            stream = BlockRenderer(data,120,names,gain=INPUT_GAIN,mix=patch(),active=active)
            expected = np.concatenate(list(stream.blocks(4096)))
            np.testing.assert_array_equal(actual,expected)
            return actual

        original = update()
        self.assertIs(update(),original)
        data["events"][3]["effective"]["velocity"] = .28
        update()
        self.assertLessEqual(state.report["resumeFrames"][0],state.stream.groups["x"][3].start)
        self.assertGreater(state.report["resumeFrames"][0],0)
        data["events"][3]["effective"]["at"]["num"] = 8
        update()
        self.assertEqual(state.report["resumeFrames"],[0])
        update({"x"})
        update({"y"})
        self.assertFalse(update(set()).any())
        update()
        data["length"]["num"] = 3
        update()
        data["length"]["num"] = 6
        update()

    def test_invalid_cache_curve_and_clip_do_not_replace_previous_output(self):
        data = song()
        names = ["x"]*4+["y"]
        stems = StemCache().prepare(data,120,names)
        state = Mixdown(patch())
        good = state.update(data,120,names,stems)
        revised = deepcopy(data)
        revised["events"][0]["effective"]["velocity"] = .22
        with self.assertRaisesRegex(ValueError,"Stale"):
            state.update(revised,120,names,stems)
        with self.assertRaisesRegex(ValueError,"transfer"):
            MixGraph(dict(nodes=dict(main=dict(op="curve",input="@x",curve=[-1,.1,1])),
                          output="main"),["x"])
        state.graph = MixGraph(dict(nodes=dict(main=dict(op="sum",inputs=["@x"]*64)),
                                    output="main"),["x"])
        with self.assertRaisesRegex(ValueError,"clipping"):
            state.update(data,120,names,stems)
        self.assertIs(state.audio,good)

    def test_same_chain_can_have_independent_instances(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)/"song.nix"
            source.write_text('''{lib}: let
              song = import %s { inherit lib; };
              colour = import %s { inherit lib; shape = x: x; };
            in song // {
              mix = {tracks, gain, sum, ...}: let
                a = colour.insert gain "first" tracks.bells;
                b = colour.insert gain "second" a.output;
              in { nodes = a.nodes // b.nodes; output = b.output; };
            }''' % (ROOT/"examples/sketch.nix",ROOT/"dsp/enamel.nix"))
            project = Project(source)
        self.assertEqual(list(project.mix.nodes),["first.shape","first.trim","second.shape","second.trim"])
        x = np.array([[-.3,.7],[0.,1.]],np.float32)
        np.testing.assert_array_equal(project.mix.process({"bells":x},2),x*.8*.8)
