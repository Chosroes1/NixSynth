"""Ordinary projects, marker overlays, and the independent stage 9 reference."""
from fractions import Fraction
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import mido
import numpy as np
import soundfile as sf

from bench_timeline import check_audio, query
from evaluate import ROOT
from lab import beat
from pluck import RATE, bounds, render
from production import Mixdown, render_project
from project import Project, TimelineError, binding, select
from stems import StemCache
from test_project import command
from timeline import parse_patch, preview

SONG = ROOT/"examples/timeline/project.nix"
GROUPS = SONG.with_name("groups.nix")
TURN = dict(meters=dict(turn=dict(bar=2, denominator=4, groups=[1, 1, 1])))


class ProjectTimeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.patch = self.tmp/"draft.json"
        self.patch.write_text(json.dumps(TURN))
        self.session = self.tmp/"session.json"

    def test_fixed_and_follow_match_reference(self):
        song = Project(SONG)
        ref = query()
        following = song.revise(TURN)
        fixed = following.revise(parse_patch(following, "tempo", "60 at q 8 as slow"))
        for label, project, off in [("original", song, 220500), ("follow", following, 242550),
                                    ("fixed", fixed, 220500)]:
            take = query(session=ref[label])
            expected, _ = check_audio(take, StemCache(), Mixdown(None))
            self.assertEqual(project.timeline, take["timeline"])
            event = select(project.original["events"], "bells/b/water/glint")
            self.assertEqual(bounds(event["effective"], project.clock)[:2], (132300, off))
            np.testing.assert_array_equal(render_project(project.original, project.clock, project.mix), expected)

    def test_cli_reopen_wav_midi_cache_and_comparison(self):
        report = command(SONG, "timeline", "--draft", self.patch, "--cursor", "8", "--save", self.session)
        self.assertEqual(report["after"]["cursorSeconds"], {"num": 9, "den": 2})
        self.assertEqual(len(report["affected"]), 5)
        args = SONG, "--session", self.session
        self.assertEqual(command(*args, "check")["markerChanges"], 1)
        self.assertEqual(command(*args, "inspect")["timeline"]["speeds"][1]["at"]["num"], 7)
        cache = command(*args, "cache")
        self.assertEqual(cache["cold"]["mix"]["frames"], 8*RATE)
        self.assertEqual(cache["comparison"]["mix"]["frames"], 17*RATE//2)
        wav, midi = self.tmp/"take.wav", self.tmp/"take.mid"
        command(*args, "render", wav)
        self.assertEqual(sf.info(wav).frames, 17*RATE//2)
        command(*args, "midi", midi)
        tick = 0
        found = []
        for msg in mido.MidiFile(midi).tracks[0]:
            tick += msg.time
            if tick and msg.type != "end_of_track":
                found.append((tick, msg.type))
        self.assertEqual(found, [(1920, "time_signature"), (3360, "set_tempo")])
        page = self.tmp/"page"
        command(*args, "listen", page)
        np.testing.assert_array_equal(sf.read(page/"B.wav")[0], sf.read(wav)[0])
        self.assertEqual(np.count_nonzero(sf.read(page/"A.wav")[0][8*RATE:]), 0)
        if shutil.which("node"):
            subprocess.run(["node", ROOT/"tests/listen.cjs", page, "时间轴", "timeline"], check=True)

    def test_regenerate_and_recheck_selection(self):
        p = Project(GROUPS)
        event = select(p.original["events"], "keys/bar-2/pulses/hit-2")
        patch = parse_patch(p, "meter", "7/8 3+2+2 at bar 2")
        for mode in ("follow", "exact"):
            layer = [binding(event, {"transpose": 1}, mode)]
            report, _, revised = preview(p, p.resolve(layer)["after"], layer, patch, Fraction(0))
            changed = select(revised["after"]["events"], "keys/bar-2/pulses/hit-2")
            self.assertEqual(beat(event["effective"]["at"]), Fraction(9, 2))
            self.assertEqual(beat(changed["effective"]["at"]), 5)
            if mode == "exact":
                self.assertEqual(report["issues"][0]["code"], "changed-snapshot")
            else:
                self.assertEqual(report["issues"], [])
                self.assertEqual(changed["effective"]["pitch"], 68)
        shorter = p.revise(parse_patch(p, "meter", "3/4 at bar 2"))
        self.assertEqual(beat(shorter.original["length"]), Fraction(25, 2))

    def test_conflicts_are_atomic(self):
        p = Project(SONG)
        bad = dict(TURN, tempos=dict(slow=dict(position=dict(bar=2, beat=4), bpm=60)))
        self.patch.write_text(json.dumps(bad))
        report = command(SONG, "timeline", "--draft", self.patch, "--save", self.session, status=1)
        self.assertEqual(report["issues"][0]["code"], "missing-beat")
        self.assertFalse(self.session.exists())
        with self.assertRaisesRegex(TimelineError, "missing-first-tempo"):
            p.revise({"tempos": {"start": None}})
        with self.assertRaisesRegex(TimelineError, "duplicate-tempo"):
            p.revise({"tempos": {"extra": dict(position=8, bpm=65)}})
        with self.assertRaisesRegex(ValueError, "60 s"):
            p.revise({"tempos": {"start": dict(position=0, bpm=5)}})
        p.revise(parse_patch(p, "tempo", "90 at bar 3")).save(self.session, [])
        source = self.tmp/"song.nix"
        source.write_text(f'args: let p = import {SONG} args; in p // {{ timeline = p.timeline // {{ '
                          'tempos = p.timeline.tempos // { slow = { position = 8; bpm = 80; }; }; }; }')
        with self.assertRaisesRegex(TimelineError, "changed-marker"):
            Project.open_session(source, self.session)

    def test_legacy_and_combined_session(self):
        song = ROOT/"examples/sketch.nix"
        p = Project(song)
        three = p.revise(TURN)
        np.testing.assert_array_equal(render(p.original, p.clock), render(three.original, three.clock))
        restored = three.revise(parse_patch(three, "meter", "drop turn"))
        self.assertIsNone(restored.timing)
        self.assertEqual(restored.snapshot, p.snapshot)
        three.save(self.session, [])
        args = song, "--session", self.session
        target = "bells/a/water/rise"
        command(*args, "rule", "soften", "--target", target, "--save", self.tmp/"rule.json")
        command(song, "--session", self.tmp/"rule.json", "edit", target, "--transpose", "1",
                "--save", self.tmp/"all.json")
        opened, layer = Project.open_session(song, self.tmp/"all.json")
        n = select(opened.resolve(layer)["after"]["events"], target)["effective"]
        self.assertAlmostEqual(n["velocity"], .56)
        self.assertEqual(n["pitch"], 63)
        self.assertEqual(opened.timing, three.timing)
        opened.save(self.tmp/"again.json", layer)
        self.assertEqual((self.tmp/"all.json").read_bytes(), (self.tmp/"again.json").read_bytes())


class HandwrittenTimeTests(unittest.TestCase):
    """Footpath variations use identical notes across all clock changes."""
    bridge = "lead/walk/bridge"
    span = 'ramps.ease = { from = 4; to = 8; bpm = 84; };'
    points = ('tempos.ease-start = { position = 4; bpm = 120; ramp = "q"; }; '
              'tempos.ease = { position = 8; bpm = 84; };')

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.src = ROOT / "examples/handwriting"

    def variant(self, changes):
        p = self.dir / "variation.nix"
        p.write_text("{ lib }: import " + str(self.src / "pace.nix") +
                     " { inherit lib; changes = { " + changes + " }; }")
        return Project(p)

    def test_same_clock_score_wav_and_midi(self):
        a, b = (self.src / name for name in ("points.nix", "interval.nix"))
        self.assertEqual(Project(a).snapshot, Project(b).snapshot)
        self.assertEqual(command(a, "timings"), command(b, "timings", "--stream"))
        for source in (a, b):
            command(source, "render", self.dir / (source.stem + ".wav"))
            report = command(source, "midi", self.dir / (source.stem + ".mid"))
            self.assertLessEqual(report["approximation"]["readbackMaxEventErrorUs"], 100)
        for suffix in (".wav", ".mid"):
            self.assertEqual((self.dir / ("points" + suffix)).read_bytes(),
                             (self.dir / ("interval" + suffix)).read_bytes())
        native = Project(self.src / "pace.nix")
        self.assertIsNone(native.timeline)
        self.assertEqual(native.original["events"], Project(a).original["events"])

    def test_start_speed_and_interior_marker(self):
        for settings, start in ((self.span, 108), (self.points, 120)):
            project = self.variant("bpm = 108; " + settings)
            self.assertEqual(project.clock.bpm_at(4), start)
            self.assertEqual(project.clock.bpm_at(6), (start + 84) / 2)
            self.assertEqual(project.clock.bpm_at(8), 84)
        shared = self.variant("bpm = 108; " + self.points.replace("120", "108"))
        self.assertEqual(shared.snapshot, self.variant("bpm = 108; " + self.span).snapshot)
        point = 'tempos.middle = { position = 6; bpm = 96; };'
        explicit = self.variant(self.points + point)
        self.assertEqual(explicit.clock.bpm_at(5), 108)
        self.assertEqual(explicit.clock.bpm_at(7), 96)
        with self.assertRaisesRegex(ValueError, "contains marker 'middle'"):
            self.variant(self.span + point)
        # After source evaluation, a saved session edits ordinary markers.
        edited = Project(self.src / "interval.nix").revise(
            {"tempos": {"middle": {"position": 6, "bpm": 96}}})
        self.assertEqual(edited.clock, explicit.clock)
        session = self.dir / "markers.json"
        edited.save(session, [])
        self.assertEqual(command(self.src / "interval.nix", "--session", session, "timings"),
                         command(self.src / "points.nix", "--session", session, "timings"))

    def test_meter_binding_is_independent_of_ramp_axis(self):
        meter = 'meters.turn = { bar = 2; denominator = 4; groups = [ 1 1 1 ]; };'
        fixed = self.variant(meter + self.span)
        following = self.variant(meter + self.span.replace("to = 8", "to.bar = 3"))
        self.assertEqual(fixed.clock.positions, (0, 4, 8))
        self.assertEqual(following.clock.positions, (0, 4, 7))
        self.assertEqual(following.original["events"], fixed.original["events"])
        by_time = self.variant(self.span.replace("to = 8;", 'to = 8; axis = "seconds";'))
        point_time = self.variant(self.points.replace('"q"', '"seconds"'))
        self.assertEqual(by_time.clock, point_time.clock)
        self.assertEqual(by_time.clock.seconds(8), 2 + Fraction(120 * 4, 120 + 84))
        self.assertNotEqual(by_time.clock.seconds(8), fixed.clock.seconds(8))

    def test_opening_and_adjacent_intervals(self):
        project = self.variant('ramps.z = { from = { num = 0; den = 3; }; to = 4; bpm = 90; }; '
                               'ramps.a = { from = 4; to = 8; bpm = 130; };')
        self.assertEqual(project.clock.positions, (0, 4, 8))
        self.assertEqual(project.clock.bpm_at(6), 110)
        manual = self.variant('tempos.start.ramp = "q"; '
                              'tempos.z = { position = 4; bpm = 90; ramp = "q"; }; '
                              'tempos.a = { position = 8; bpm = 130; };')
        self.assertEqual(manual.snapshot, project.snapshot)
        from_step = self.variant('tempos.early = { position = 2; bpm = 132; };' + self.span)
        self.assertEqual(from_step.clock.bpm_at(4), 132)

    def test_final_ramp_may_finish_at_the_score_end(self):
        for axis in ("q", "seconds"):
            for end in (10, 12):
                a = self.variant(self.span.replace("to = 8;", f'to = {end}; axis = "{axis}";'))
                b = self.variant(self.points.replace("position = 8", f"position = {end}")
                                 .replace('"q"', f'"{axis}"'))
                self.assertEqual(a.snapshot, b.snapshot)
            source = self.dir / "variation.nix"
            midi = self.dir / f"{axis}.mid"
            report = command(source, "midi", midi)
            self.assertLessEqual(report["approximation"]["readbackMaxEventErrorUs"], 100)
            track = mido.MidiFile(midi).tracks[0]
            self.assertEqual(sum(msg.time for msg in track), 12 * 480)
            self.assertEqual((track[-2].type, track[-2].tempo, track[-1].time),
                             ("set_tempo", round(60000000 / 84), 0))
            view = command(source, "timings", "--stream")
            self.assertEqual(view["scoreEnd"], view["events"][-1]["keyOff"])
            wav = self.dir / f"{axis}.wav"
            command(source, "render", wav)
            self.assertEqual(sf.info(wav).frames, view["events"][-1]["voiceEndFrame"])

    def test_final_tempo_carries_over_into_a_held_note(self):
        source = self.dir / "held.nix"
        source.write_text((self.src / "pace.nix").read_text()
                          .replace("./identity.nix", str(self.src / "identity.nix"))
                          .replace("duration = 6", "duration = 10")
                          .replace("bpm = 120;", "bpm = 120; " + self.span.replace("to = 8", "to = 12")))
        view = command(source, "timings", self.bridge)
        off = view["events"][0]["keyOff"]
        self.assertEqual(off["q"], 13)
        self.assertAlmostEqual(off["seconds"] - view["scoreEnd"]["seconds"], 60/84)
        report = command(source, "midi", self.dir / "held.mid")
        self.assertLessEqual(report["approximation"]["readbackMaxEventErrorUs"], 100)

    def test_end_exception_is_only_for_the_last_ramp_destination(self):
        for change in ("tempos.end = { position = 12; bpm = 80; };",
                       "meters.end = { bar = 4; denominator = 4; groups = [ 1 1 1 ]; };",
                       self.span.replace("to = 8", "to = 13"),
                       self.span.replace("to = 8", "to = 12") +
                       "meters.end = { bar = 4; denominator = 4; groups = [ 1 1 1 ]; };"):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "outside-score"):
                self.variant(change)

    def test_invalid_ranges_never_replace_points(self):
        for change, reason in [
                ('ramps.x = { from = 6; to = 5; bpm = 90; };', "finish after"),
                ('ramps.x = { from = 5; to = 6; bpm = 90; };', "overlaps ramp"),
                ('ramps.x = { from = 7; to = 9; bpm = 90; };', "contains marker"),
                ('tempos.ease-start = { position = 1; bpm = 90; };', "Conflicting marker name"),
                ('tempos.ease = { position = 9; bpm = 90; };', "Conflicting marker name"),
                ('tempos.x = { position = 8; bpm = 90; };', "contains marker"),
                ('tempos.start.bpm = 90;', "Use bpm"),
                ('ramps.x = { from = 9; to = 10; axis = "beats"; bpm = 90; };', "Invalid tempo interval")]:
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, reason):
                self.variant(self.span + change)

    def test_timings_crossing_ramp_triplets_and_pedal(self):
        score = command(self.src / "interval.nix", "timings")
        self.assertEqual(score["rate"], RATE)
        rows = {e["target"]: e for e in score["events"]}
        bridge = rows[self.bridge]
        self.assertEqual(bridge["start"], dict(q=3, seconds=1.5, frame=66150))
        self.assertEqual(bridge["scoreOff"], bridge["keyOff"])
        self.assertEqual(bridge["releaseAt"]["q"], 9)
        self.assertEqual(bridge["releaseAt"]["frame"], 224562)
        self.assertEqual(bridge["voiceEndFrame"], 224562 + 13230)
        self.assertEqual(rows["lead/walk/step-8"]["start"]["q"], dict(num=19, den=3))
        self.assertEqual(rows["lead/walk/step-8"]["location"],
                         dict(bar=2, beat=3, offset=dict(num=1, den=3)))
        pedal, = command(ROOT / "examples/touch/project.nix", "timings", "keys/drops/left")["events"]
        self.assertEqual([pedal[k]["frame"] for k in ("scoreOff", "keyOff", "releaseAt")],
                         [286650, 264600, 396900])
        self.assertEqual(pedal["voiceEndFrame"], 411012)


class OutputTimingTests(unittest.TestCase):
    score = ROOT / "examples/handwriting/sound.nix"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def test_timbre_release_and_echo_leave_the_performance_intact(self):
        # Compare the same notes using one fixed input gain for all voices.
        original = self.score.read_text().replace("./pace.nix", str(self.score.with_name("pace.nix")))
        timings = command(self.score.with_name("interval.nix"), "timings")
        files = {}
        for name, engine, release in [("reed", "reed", "0.3"), ("pluck", "pluck", "0.3"),
                                      ("long", "pluck", "0.8")]:
            p = self.dir / (name + ".nix")
            p.write_text(original.replace('"pluck"', f'"{engine}"').replace("0.8", release))
            view = command(p, "timings")
            self.assertEqual(view["scoreEnd"], timings["scoreEnd"])
            for old, new in zip(timings["events"], view["events"], strict=True):
                delta = round((float(release) - .3) * RATE)
                self.assertEqual(dict(old, voiceEndFrame=old["voiceEndFrame"] + delta), new)
            command(p, "midi", self.dir / (name + ".mid"))
            files[name] = (self.dir / (name + ".mid")).read_bytes()
        self.assertEqual(len(set(files.values())), 1)

    def test_track_and_bus_match_actual_render_and_stream(self):
        views = {}
        for key, bus, tail in [("dry", ["--bus", "@lead"], 0), ("mix", [], RATE//2)]:
            info = command(self.score, "timings", "--summary", *bus)
            self.assertEqual(info["scoreEnd"]["frame"], 319062)
            self.assertEqual(info["tracks"]["lead"], dict(routed=True, voices=13,
                             lastKeyOffFrame=319062, lastReleaseFrame=319062,
                             voiceEndFrame=354342, endingNotes=["lead/walk/step-13"]))
            self.assertEqual((info["dryFrames"], info["tailFrames"]), (354342, tail))
            self.assertEqual(info["totalFrames"], 354342 + tail)
            self.assertEqual(info["seconds"], info["totalFrames"]/RATE)
            path = self.dir / (key + ".wav")
            stats = command(self.score, "render", path, *bus)
            self.assertEqual(stats["bus"], info["bus"])
            self.assertEqual(sf.info(path).frames, info["totalFrames"])
            views[key], _ = sf.read(path)
        dry, mix = views["dry"], views["mix"]
        lag = RATE//2
        expected = np.pad(dry, ((0, lag), (0, 0)))
        expected[lag:] += .35*dry
        np.testing.assert_allclose(mix, expected, rtol=0, atol=4/2**23)
        tail = self.dir / "tail.wav"
        command(self.score, "render", tail, "--stream", "--frames", str(len(dry)), "end")
        data, _ = sf.read(tail)
        np.testing.assert_array_equal(data, mix[len(dry):])
        self.assertTrue(data.any())

    def test_mute_retains_score_length_but_drops_release(self):
        session = self.dir / "mute.json"
        command(self.score, "edit", "lead/walk/step-13", "--mute", "--save", session)
        args = self.score, "--session", session
        report = command(*args, "timings", "--summary")
        lead = report["tracks"]["lead"]
        self.assertEqual(lead["voices"], 12)
        self.assertEqual(lead["endingNotes"], ["lead/walk/step-12"])
        self.assertLess(lead["voiceEndFrame"], report["scoreEnd"]["frame"])
        self.assertEqual(report["dryFrames"], report["scoreEnd"]["frame"])
        actual = command(*args, "render", self.dir / "muted.wav")
        self.assertEqual(actual["frames"], report["totalFrames"])
        self.assertEqual(command(self.score.with_name("interval.nix"), "--session", session,
                                 "timings", "--summary", status=1)["issues"][0]["code"], "needs-review")

    def test_no_bus_and_invalid_selection(self):
        plain = self.score.with_name("names.nix")
        report = command(plain, "timings", "--summary")
        self.assertIsNone(report["bus"])
        self.assertEqual(report["totalFrames"], 209230)
        self.assertEqual(report["tailFrames"], 0)
        self.assertIn("embedded mix", command(plain, "timings", "--summary", "--bus", "@lead", status=2))
        self.assertIn("Unknown active", command(self.score, "timings", "--summary", "--bus", "x", status=2))
        self.assertIn("without an event", command(self.score, "timings", "lead/walk/bridge",
                                                 "--summary", status=2))

    def test_streaming_solo_keeps_other_tracks_time_span(self):
        song = ROOT / "examples/crossing.nix"
        master = command(song, "timings", "--summary", "--stream")
        self.assertEqual((master["totalFrames"], master["tailFrames"]), (76*RATE, 66150))
        solo = command(song, "timings", "--summary", "--stream", "--bus", "@bass")
        keys = solo["tracks"]["keys"]
        self.assertFalse(keys["routed"])
        self.assertEqual((keys["lastKeyOffFrame"], keys["lastReleaseFrame"]), (3245760, 3267810))
        self.assertGreater(keys["voiceEndFrame"], solo["tracks"]["bass"]["voiceEndFrame"])
        self.assertEqual(solo["totalFrames"], keys["voiceEndFrame"])
        self.assertEqual(solo["tailFrames"], 0)

    def test_saved_named_edit_survives_reorchestration(self):
        session = self.dir / "named.json"
        target = "lead/walk/bridge"
        command(self.score, "edit", target, "--velocity", ".4", "--save", session)
        for source in (self.score, self.score.with_name("interval.nix")):
            args = source, "--session", session
            self.assertEqual(command(*args, "timings", "--summary"), command(source, "timings", "--summary"))
            self.assertEqual(command(*args, "trace", target)["effective"]["velocity"], .4)

    def test_tied_endings_and_an_entirely_muted_track(self):
        source = self.dir / "pair.nix"
        source.write_text("""{ lib }: lib.project {
          id = "together"; title = "Together"; bpm = 120;
          tracks.lead.score = lib.line "pair" [ (lib.chord { b = 64; a = 60; } 1) ];
        }""")
        names = ["lead/pair/a", "lead/pair/b"]
        self.assertEqual(command(source, "timings", "--summary")["tracks"]["lead"]["endingNotes"], names)
        args = [source]
        for i, target in enumerate(names):
            session = self.dir / f"{i}.json"
            command(*args, "edit", target, "--mute", "--save", session)
            args = [source, "--session", session]
        muted = command(*args, "timings", "--summary")
        self.assertEqual(muted["tracks"]["lead"], dict(routed=True, voices=0, lastKeyOffFrame=None,
                         lastReleaseFrame=None, voiceEndFrame=None, endingNotes=[]))
        self.assertEqual(muted["totalFrames"], RATE//2)
        self.assertIn("Silent result", command(*args, "render", self.dir / "silent.wav", status=2))
