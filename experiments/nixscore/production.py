"""Optional project buses. The editor, WAV export and A/B share this renderer."""
import numpy as np

from tempo_map import clock_for
from blocks import BlockRenderer
from stems import StemCache, project_tracks

INPUT_GAIN = .25


class Mixdown:
    """One previous output, with immutable checkpoints and unscaled stem inputs."""
    def __init__(self, graph, size=4096):
        self.graph, self.size = graph, size
        self.stream = self.audio = self.report = None

    def update(self, result, bpm, names, stems, active=None):
        stream = BlockRenderer(result, bpm, names, gain=INPUT_GAIN, active=active,
                               mix=self.graph, cached=stems, checkpoints=True)
        if self.stream is None:
            intervals = [(0, stream.frames)]
        else:
            intervals = stream.inherit_prefix(self.stream)
        reused = not intervals and self.audio is not None and len(self.audio) == stream.frames
        if reused:
            audio = self.audio
        else:
            audio = np.zeros((stream.frames, 2), np.float32)
            if self.audio is not None:
                keep = min(len(audio), len(self.audio))
                audio[:keep] = self.audio[:keep]
        resumes = []
        try:
            for left, right in intervals:
                cursor = left
                for block in stream.blocks(self.size, left, right):
                    audio[cursor:cursor+len(block)] = block
                    cursor += len(block)
                resumes.append(stream.resume_frame)
        except FloatingPointError as exc:
            raise ValueError("Non-finite project mix") from exc
        peak = float(np.max(abs(audio), initial=0))
        if not np.isfinite(peak) or peak >= 1:
            raise ValueError("Invalid or clipping project mix. Reduce mix levels.")
        audio.flags.writeable = False
        self.report = dict(intervals=intervals, resumeFrames=resumes, peak=peak, reused=reused,
                           gain=INPUT_GAIN, tailFrames=stream.tail, frames=stream.frames,
                           checkpointBytes=stream.snapshot_bytes)
        self.stream, self.audio = stream, audio
        return audio


def render_project(result, bpm, graph):
    ordered, names = project_tracks(result)
    stems = StemCache().prepare(ordered, bpm, names)
    return Mixdown(graph).update(ordered, bpm, names, stems)


def project_pair(study, graph, *, before_mix=None):
    cache = StemCache()
    mixdown = Mixdown(graph)
    output = []
    for side in ("before", "after"):
        result = study[side]
        bpm = clock_for(study, before=side == "before")
        mixdown.graph = before_mix if side == "before" and before_mix else graph
        ordered, names = project_tracks(result)
        stems = cache.prepare(ordered, bpm, names)
        output.append(mixdown.update(ordered, bpm, names, stems))
    length = max(map(len, output))
    rows = cache.report["current"]["tracks"]
    reused = sum(row["voices"] - row["synthesized"] for row in rows.values())
    a,b = (np.pad(x, ((0,length-len(x)),(0,0))) for x in output)
    return a,b,reused
