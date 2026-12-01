"""Generate original, gentle mechanical/plucked effects; no downloaded audio."""
import math
from pathlib import Path
import random
import struct
import wave

ROOT = Path(__file__).resolve().parents[2]
RATE = 44100


def write(name, duration, notes, noise=0):
    rng = random.Random(27)
    data = bytearray()
    for i in range(round(duration * RATE)):
        t = i / RATE
        sample = 0.0
        for onset, frequency, length, amplitude in notes:
            age = t - onset
            if 0 <= age < length:
                envelope = min(1, age / .003) * math.exp(-6 * age / length)
                sample += amplitude * envelope * (math.sin(math.tau * frequency * age)
                            + .22 * math.sin(math.tau * frequency * 2 * age))
        sample += noise * rng.uniform(-1, 1) * math.exp(-t * 180) * min(1, t / .001)
        data.extend(struct.pack("<h", round(max(-.95, min(.95, sample)) * 32767)))
    target = ROOT / "apps/bay_mo/assets/sounds" / f"wheel-{name}.wav"
    target.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(target), "wb") as output:
        output.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        output.writeframes(data)


if __name__ == "__main__":
    write("tick", .065, [(0, 1320, .055, .30), (0, 740, .035, .16)], noise=.15)
    write("start", .38, [(0, 523.25, .20, .32), (.08, 659.25, .22, .28), (.16, 783.99, .22, .26)])
    write("win", 1.45, [(0, 523.25, .55, .24), (.11, 659.25, .55, .22),
                       (.22, 783.99, .65, .22), (.36, 1046.5, 1.05, .28),
                       (.36, 659.25, .9, .12), (.36, 783.99, .9, .12)])
