"""Kite (ChatGPT/Codex). Check what changes when a writer revises the score."""
from pathlib import Path
import shutil
import tempfile
import unittest

import numpy as np

from evaluate import ROOT
from lab import address, beat
from pluck import noise_identity, plan, render
from project import Project, binding, repair, select
from stems import StemCache, project_tracks
from test_project import command


KITE = ROOT / "examples/handwriting"


def notes(project):
    return {address(e["ref"]): e["effective"] for e in project.original["events"]}


class HandwritingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = shutil.copytree(KITE, Path(tmp.name) / "kite")

    def test_three_spellings_same_performance(self):
        def performance(name):
            p = Project(KITE / name)
            self.assertIsNone(p.timeline)
            self.assertEqual((p.bpm, beat(p.original["length"])), (108, 8))
            return sorted(notes(p).values(), key=lambda n: beat(n["at"]))

        named = performance("named.nix")
        self.assertEqual(len(named), 9)
        self.assertEqual(named, performance("sketch.nix"))
        self.assertEqual(named, performance("mixed.nix"))

    def test_insertion_before_crest(self):
        # Split the first beat. The crest stays at beat 2, but moves one slot.
        for name, source, target, expected in [
                ("named", "named", "crest", None),
                ("sketch", "sketch", "step-4", "needs-review"),
                ("mixed", "theme", "crest", None)]:
            path = self.work / (name + ".nix")
            melody = self.work / (source + ".nix")
            key = "lead/arc/" + target
            old = Project(path)
            event = select(old.original["events"], key)
            saved = self.work / (name + ".json")
            old.save(saved, [binding(event, {"set": {"velocity": .31}})])
            named = name == "named"
            start = '(note "lift" D4 1)' if named else '(note D4 1)'
            split = '(note "lift" D4 eighth) (note "extra" G4 eighth)' if named else (
                '(note D4 eighth) (note G4 eighth)')
            melody.write_text(melody.read_text().replace(start, split))
            p, layer = Project.open_session(path, saved)
            study = p.resolve(layer)
            self.assertEqual(len(study["after"]["events"]), 10)
            self.assertEqual(study["checks"][0]["code"], expected)
            current = select(study["after"]["events"], key)
            if expected:
                self.assertEqual(current["effective"]["pitch"], 69)
                self.assertTrue(all(not e["edit"] for e in study["after"]["events"]))
            else:
                self.assertEqual(current["effective"]["pitch"], 72)
                self.assertEqual(current["effective"]["velocity"], .31)

    def test_pitch_and_time_options_are_independent(self):
        path = self.work / "sketch.nix"
        source = path.read_text()
        original = notes(Project(path))
        tuned = source.replace("(note C5 1)", "(note (lib.tuning.cents C5 25) 1)")
        path.write_text(tuned)
        changed = notes(Project(path))
        self.assertEqual([k for k in original if original[k] != changed[k]], ["lead/arc/step-4"])
        self.assertEqual(changed["lead/arc/step-4"]["pitch"], 72.25)
        for text, expected in [(source, original), (tuned, changed)]:
            path.write_text(text.replace("bpm = 108;", "bpm = 108; tempos.slow = { position = 4; bpm = 90; };"))
            p = Project(path)
            self.assertEqual(notes(p), expected)
            self.assertEqual(p.clock.bpm_at(4), 90)
            self.assertEqual(p.timeline["signatures"][0]["groups"], [1]*4)
        path.write_text(source.replace("bpm = 108;", "bpm = 108; meters.start = { bar = 1; denominator = 4; groups = [ 1 1 1 ]; };"))
        p = Project(path)
        self.assertEqual(p.timeline["signatures"][0]["numerator"], 3)
        self.assertEqual(p.clock.bpm_at(4), 108)

    def test_provisional_names_cannot_shadow_user_names(self):
        path = self.work / "theme.nix"
        path.write_text(path.read_text().replace('"crest"', '"step-4"'))
        with self.assertRaisesRegex(ValueError, "reserved for unnamed notes"):
            Project(self.work / "mixed.nix")

    def test_provisional_names_cannot_claim_occurrence_identity(self):
        path = self.work / "mixed.nix"
        source = path.read_text().replace("= import ./theme.nix { inherit lib; };",
                                          '= lib.occurrence "solo" (import ./theme.nix { inherit lib; });')
        path.write_text(source)
        with self.assertRaisesRegex(ValueError, "Name the notes with lib.note"):
            Project(path)

    def test_optional_attributes_on_a_short_note(self):
        path = self.work / "sketch.nix"
        path.write_text(path.read_text().replace(
            "(note C5 1)", "(lib.located __curPos ((note C5 1) // { velocity = 0.4; gate = eighth; }))"))
        p = Project(path)
        target = "lead/arc/step-4"
        self.assertEqual(p.sources[target]["file"], str(path))
        n = notes(p)[target]
        self.assertEqual((n["velocity"], beat(n["duration"])), (.4, .5))
        self.assertEqual(beat(notes(p)["lead/arc/step-5"]["at"]), 3)

    def test_arranged_song_exports(self):
        path = self.work / "song.nix"
        p = Project(path)
        score = notes(p)
        self.assertEqual((len(score), beat(p.original["length"])), (63, 24))
        self.assertEqual([score[f"lead/{part}/arc/crest"]["pitch"]
                          for part in ("a", "b", "return")], [72, 77, 72])
        self.assertLess(score["lead/return/arc/crest"]["velocity"], score["lead/a/arc/crest"]["velocity"])
        self.assertEqual(p.clock.bpm_at(19), 96)
        wav = command(path, "render", self.work / "song.wav")
        self.assertEqual(wav["tailFrames"], 11025)
        self.assertTrue(0 < wav["peak"] < 1)
        self.assertEqual(command(path, "midi", self.work / "song.mid")["notes"], 63)


class IdentityTests(unittest.TestCase):
    """An event name identifies an edit, independent of the attack noise."""
    target = "lead/b/arc/crest"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = shutil.copytree(KITE, Path(tmp.name) / "kite")
        self.path = self.work / "anchors.nix"
        self.source = self.path.read_text()

    def layer(self, key, mode="follow"):
        e = select(Project(self.path).original["events"], key)
        return [binding(e, {"set": {"velocity": .31}}, mode)]

    def test_named_follow_and_exact_on_one_repeat(self):
        follow = self.layer(self.target)
        exact = self.layer(self.target, "exact")
        for text, at, pitch in [
                (self.source.replace("(note D4 1)", "(note D4 1) (lib.rest 1)"), 8, 77),
                (self.source.replace('"crest" C5', '"crest" G4'), 6, 72),
                (self.source.replace('(lib.note "crest" C5 1) (note G4 1)',
                                     '(note G4 1) (lib.note "crest" C5 1)'), 7, 77)]:
            self.path.write_text(text)
            p = Project(self.path)
            played = p.resolve(follow)["after"]
            self.assertFalse(played["issues"])
            edited, = [e for e in played["events"] if e["edit"]]
            self.assertEqual(address(edited["ref"]), self.target)
            n = edited["effective"]
            self.assertEqual((beat(n["at"]), n["pitch"], n["velocity"]), (at, pitch, .31))
            blocked = p.resolve(exact)
            self.assertEqual(blocked["checks"][0]["code"], "changed-snapshot")
            self.assertEqual([address(e["ref"]) for e in blocked["checks"][0]["candidates"]], [self.target])
            self.assertEqual(blocked["after"]["events"], p.original["events"])
        self.path.write_text(self.source.replace('place "b"', 'place "c"'))
        result = Project(self.path).resolve(follow)
        self.assertEqual(result["checks"][0]["code"], "missing-target")
        self.assertEqual(result["checks"][0]["candidates"], [])

    def test_add_name_and_rename_require_explicit_retarget(self):
        anon = self.source.replace('(lib.note "crest" C5 1)', '(note C5 1)')
        self.path.write_text(anon)
        start = "lead/b/arc/step-4"
        session = self.work / "draft.json"
        command(self.path, "edit", start, "--velocity", ".31", "--save", session)

        def export(label):
            output = self.work / (label + ".wav")
            command(self.path, "--session", session, "render", output)
            return output.read_bytes()

        audio = export("anonymous")
        for name in ("crest", "peak"):
            self.path.write_text(self.source.replace('"crest"', f'"{name}"'))
            args = [self.path, "--session", session]
            before = session.read_bytes()
            row, = command(*args, "review", status=1)
            dest = "lead/b/arc/" + name
            self.assertEqual((row["code"], row["destinations"]), ("missing-target", [dest]))
            self.assertIsNone(row["effective"])
            output = self.work / "blocked.wav"
            command(*args, "render", output, status=1)
            self.assertFalse(output.exists())
            saved = self.work / (name + ".json")
            command(*args, "retarget", start, dest, "--save", saved)
            self.assertEqual(session.read_bytes(), before)
            start, session = dest, saved
            self.assertEqual(export(name), audio)

    def test_insertion_suggests_only_matching_local_snapshot(self):
        old = "lead/b/arc/step-3"
        layer = self.layer(old)
        text = self.source.replace("(note D4 1)", "(note D4 eighth) (note G4 eighth)")
        self.path.write_text(text)
        p = Project(self.path)
        review = p.resolve(layer)
        check, = review["checks"]
        self.assertEqual(check["code"], "needs-review")
        self.assertEqual([address(e["ref"]) for e in check["candidates"]], ["lead/b/arc/step-4"])
        self.assertEqual(review["after"]["events"], p.original["events"])
        self.path.write_text(text.replace("note A4 eighth", "note F4 eighth"))
        self.assertEqual(Project(self.path).resolve(layer)["checks"][0]["candidates"], [])

    def test_unison_ambiguity_and_noise(self):
        original = '(lib.note "crest" C5 1)'
        self.path.write_text(self.source.replace(original, '(lib.chord { crest = C5; twin = C5; } 1)'))
        with self.assertRaisesRegex(ValueError, "Identical voices need an ordered chord"):
            Project(self.path)
        pair = self.source.replace("project line note;", "project line note chord;").replace(
            original, '(chord [ [ "crest" C5 ] [ "twin" C5 ] ] 1)')
        self.path.write_text(pair)
        layer = self.layer(self.target)
        p = Project(self.path)
        voices, _ = plan(p.original, p.clock)
        hits = [v for v in voices if v.ref["event"] in ("twin", "crest")]
        self.assertEqual(len({noise_identity(v.note, v.ref)["attack"] for v in hits}), 2)
        self.assertEqual(len({v.sound().tobytes() for v in hits}), 4)
        self.path.write_text(pair.replace('"crest"', '"zenith"'))
        changed = Project(self.path)
        review = changed.resolve(layer)
        check, = review["checks"]
        self.assertEqual(check["code"], "missing-target")
        self.assertEqual({address(e["ref"]) for e in check["candidates"]},
                         {"lead/b/arc/zenith", "lead/b/arc/twin"})
        self.assertEqual(review["after"]["events"], changed.original["events"])
        np.testing.assert_array_equal(render(p.original, p.clock), render(changed.original, changed.clock))
        # Rebinding changes the alphabetical order. Each unison must retain
        # its own noise even with a different velocity on the first voice.
        destination = select(changed.original["events"], "lead/b/arc/zenith")
        fixed = changed.resolve(repair(layer, 0, destination))
        np.testing.assert_array_equal(render(p.resolve(layer)["after"], p.clock),
                                      render(fixed["after"], changed.clock))

    def test_cache_and_export_paths_agree(self):
        cache = StemCache()

        def prepare():
            p = Project(self.path)
            score, names = project_tracks(p.original)
            return cache.prepare(score, p.clock, names).stems["lead"]

        first = prepare()
        self.path.write_text(self.source.replace('"crest"', '"z"'))
        self.assertIs(prepare(), first)
        self.path.write_text(self.source.replace("C5 1", "A4 1"))
        self.assertIsNot(prepare(), first)
        self.assertIn("pitch", cache.report["current"]["tracks"]["lead"]["reasons"])
        self.path.write_text(self.source)
        regular, stream = self.work / "first.wav", self.work / "stream.wav"
        command(self.path, "render", regular)
        command(self.path, "render", stream, "--stream")
        self.assertEqual(regular.read_bytes(), stream.read_bytes())

    def test_noise_key_alone_invalidates_cache_and_is_validated(self):
        p = Project(self.path)
        result, names = project_tracks(p.original)
        cache = StemCache()
        first = cache.prepare(result, p.clock, names).stems["lead"]
        noise = select(result["events"], self.target)["effective"]["handwriting"]
        noise["noiseKey"] = "different"
        second = cache.prepare(result, p.clock, names).stems["lead"]
        self.assertIsNot(first, second)
        self.assertFalse(np.array_equal(first.samples, second.samples))
        fresh = StemCache().prepare(result, p.clock, names).stems["lead"]
        np.testing.assert_array_equal(second.samples, fresh.samples)
        noise["noiseKey"] = ""
        with self.assertRaisesRegex(ValueError, "attack noise key"):
            plan(result, p.clock)


class FerryTests(unittest.TestCase):
    """First Ferry (ChatGPT/Codex), from three calls to the exported performance."""
    signals = [f"lead/{part}/call/signal" for part in ("out", "again", "return")]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        for name in ("write.nix", "identity.nix", "ferry.nix"):
            shutil.copy2(KITE / name, self.work / name)
        self.path = self.work / "ferry.nix"
        self.source = self.path.read_text()

    def test_tempo_and_one_tuned_note_can_be_removed_independently(self):
        full = Project(self.path)
        score = notes(full)
        self.assertEqual(beat(full.original["length"]), 64)
        self.assertEqual(len(score), 186)
        self.assertEqual([beat(score[k]["at"]) for k in self.signals], [6, 22, 54])
        self.assertEqual([score[k]["pitch"] for k in self.signals], [76, 76, 76.25])
        self.assertEqual([full.clock.bpm_at(t) for t in (0, 32, 48, 64)], [104, 116, 104, 72])
        a, b = self.source.index("  ramps = {"), self.source.index("  tracks = {")
        fixed = self.source[:a] + self.source[b:]
        for text in (self.source, fixed):
            self.path.write_text(text)
            tuned = Project(self.path)
            self.assertEqual(tuned.timeline is None, text == fixed)
            self.assertEqual(notes(tuned), score)
            self.path.write_text(text.replace("(lib.tuning.cents E5 25)", "E5"))
            plain = Project(self.path)
            self.assertEqual(tuned.clock, plain.clock)
            base = notes(plain)
            self.assertEqual([k for k in score if score[k] != base[k]], [self.signals[2]])
            self.assertEqual(base[self.signals[2]]["pitch"], 76)

    def test_one_placement_matches_a_manual_velocity_edit(self):
        import soundfile as sf
        session = self.work / "soft.json"
        command(self.path, "edit", self.signals[1], "--velocity", "0.27", "--save", session)
        alternate = self.work / "soft.nix"
        alternate.write_text(self.source.replace("level 1.08 (call E5)",
                             "level 1.08 (call { pitch = E5; velocity = 0.25; })"))
        song = Project(self.path)
        original, edited = notes(song), notes(Project(alternate))
        self.assertEqual([k for k in original if original[k] != edited[k]], [self.signals[1]])
        self.assertAlmostEqual(edited[self.signals[1]]["velocity"], .27)
        a, b = self.work / "source.wav", self.work / "session.wav"
        command(alternate, "render", a)
        command(self.path, "--session", session, "render", b, "--stream")
        self.assertEqual(a.read_bytes(), b.read_bytes())
        report = command(self.path, "timings", "--summary")
        self.assertEqual(report["totalFrames"], sf.info(b).frames)
        self.assertEqual(report["tailFrames"], 14700)

    def test_bend_belongs_only_to_the_last_signal(self):
        import mido
        path = self.work / "ferry.mid"
        self.assertIn("Unrepresentable pitch", command(self.path, "midi", path, status=2))
        self.assertFalse(path.exists())
        report = command(self.path, "midi", path, "--bend")
        self.assertLessEqual(report["approximation"]["readbackMaxEventErrorUs"], 100)
        midi = mido.MidiFile(path)
        tick = 0
        bends, bent = {}, []
        count = 0
        for msg in mido.merge_tracks(midi.tracks):
            tick += msg.time
            if msg.type == "pitchwheel":
                bends[msg.channel] = msg.pitch
            elif msg.type == "note_on" and msg.velocity:
                count += 1
                if bends.get(msg.channel):
                    bent.append((tick, msg.channel, msg.note, bends[msg.channel]))
        self.assertEqual(count, 186)
        self.assertEqual(bent, [(54*midi.ticks_per_beat, report["channels"]["lead"], 76, 1024)])
        self.assertFalse(any(bends.values()))
