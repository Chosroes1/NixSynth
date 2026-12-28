"""Optional SDL3 float32 output. Only the UI thread opens and controls the stream."""
import ctypes as c
import sys

import numpy as np

from pluck import RATE


AUDIO = 0x10
DEFAULT_PLAYBACK = 0xFFFFFFFF
FLOAT32 = 0x8120 if sys.byteorder == "little" else 0x9120
FRAME_BYTES = 2 * np.dtype(np.float32).itemsize


class AudioSpec(c.Structure):
    _fields_ = [("format", c.c_int), ("channels", c.c_int), ("freq", c.c_int)]


def library():
    """Only the SDL 3.2 audio queue API is needed. No Python audio callbacks."""
    try:
        lib = c.CDLL("libSDL3.so.0")
    except OSError as exc:
        raise ValueError("SDL3 unavailable. Use --backend mpv or provide libSDL3.so.0") from exc

    def bind(name, result, *args):
        try:
            fn = getattr(lib, "SDL_" + name)
        except AttributeError as exc:
            raise ValueError(f"SDL3 audio API missing SDL_{name}") from exc
        fn.argtypes, fn.restype = args, result

    ptr = c.c_void_p
    bind("GetError", c.c_char_p)
    bind("SetHintWithPriority", c.c_bool, c.c_char_p, c.c_char_p, c.c_int)
    bind("ResetHint", c.c_bool, c.c_char_p)
    bind("InitSubSystem", c.c_bool, c.c_uint32)
    bind("QuitSubSystem", None, c.c_uint32)
    bind("GetCurrentAudioDriver", c.c_char_p)
    bind("OpenAudioDeviceStream", ptr, c.c_uint32, c.POINTER(AudioSpec), ptr, ptr)
    for name in ("PauseAudioStreamDevice", "ClearAudioStream", "FlushAudioStream",
                 "ResumeAudioStreamDevice"):
        bind(name, c.c_bool, ptr)
    bind("PutAudioStreamData", c.c_bool, ptr, ptr, c.c_int)
    bind("GetAudioStreamQueued", c.c_int, ptr)
    bind("DestroyAudioStream", None, ptr)
    return lib


class ResidentOutput:
    def __init__(self, silent):
        lib = self.lib = library()
        self.stream = None
        # A null-output run must never fall back to a physical device, even if
        # an environment setting or an already-running driver takes priority.
        if silent:
            self.check(lib.SDL_SetHintWithPriority(b"SDL_AUDIO_DRIVER", b"dummy", 2))
        try:
            self.check(lib.SDL_InitSubSystem(AUDIO))
        finally:
            if silent:
                lib.SDL_ResetHint(b"SDL_AUDIO_DRIVER")
        try:
            self.driver = (lib.SDL_GetCurrentAudioDriver() or b"").decode(errors="replace")
            if silent and self.driver != "dummy":
                raise ValueError("Silent playback requires SDL's dummy driver")
            spec = AudioSpec(FLOAT32, 2, RATE)
            self.stream = lib.SDL_OpenAudioDeviceStream(DEFAULT_PLAYBACK, c.byref(spec), None, None)
            self.check(self.stream)
        except Exception:
            lib.SDL_QuitSubSystem(AUDIO)
            raise

    def check(self, ok):
        if not ok:
            reason = (self.lib.SDL_GetError() or b"audio error").decode(errors="replace")
            raise ValueError("SDL3: " + reason)

    def start(self, samples):
        self.clear()
        self.append(samples)
        self.flush()
        self.resume()

    def append(self, samples):
        if not self.stream:
            raise ValueError("SDL3 stream is closed")
        if (samples.dtype != np.float32 or samples.ndim != 2 or samples.shape[1] != 2
                or not samples.flags.c_contiguous or not 0 < len(samples) <= RATE * 64):
            raise ValueError("Expected contiguous stereo float32 PCM, up to 64 s including effect tails")
        # SDL copies the data before returning. A later render can replace the mix.
        self.check(self.lib.SDL_PutAudioStreamData(self.stream, samples.ctypes.data, samples.nbytes))

    def flush(self):
        self.check(self.lib.SDL_FlushAudioStream(self.stream))

    def resume(self):
        self.check(self.lib.SDL_ResumeAudioStreamDevice(self.stream))

    def remaining(self):
        size = self.lib.SDL_GetAudioStreamQueued(self.stream)
        self.check(size >= 0)
        if size % FRAME_BYTES:
            raise ValueError("SDL3 returned a partial input frame")
        return size // FRAME_BYTES

    def clear(self):
        if not self.stream:
            raise ValueError("SDL3 stream is closed")
        self.check(self.lib.SDL_PauseAudioStreamDevice(self.stream))
        self.check(self.lib.SDL_ClearAudioStream(self.stream))

    def close(self):
        if self.stream:
            self.lib.SDL_DestroyAudioStream(self.stream)
            self.stream = None
            self.lib.SDL_QuitSubSystem(AUDIO)
