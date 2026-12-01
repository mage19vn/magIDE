"""Small, local WAV effects. Audio failure never prevents a draw."""
from PySide6.QtCore import QObject, QUrl, Signal
from .model import ASSETS


class WheelSound(QObject):
    unavailable = Signal()

    def __init__(self, parent=None, *, silent=False):
        super().__init__(parent)
        self.enabled = True
        self.effects = {}
        self.tick_index = 0
        self.failed = False
        if silent:
            return
        try:
            from PySide6.QtMultimedia import QSoundEffect
            for name, count, volume in (("tick", 3, .22), ("start", 1, .24), ("win", 1, .30)):
                self.effects[name] = []
                for _ in range(count):
                    effect = QSoundEffect(self)
                    effect.setVolume(volume)
                    effect.statusChanged.connect(lambda e=effect: self.check(e))
                    effect.setSource(QUrl.fromLocalFile(str(ASSETS / "sounds" / f"wheel-{name}.wav")))
                    self.effects[name].append(effect)
        except (ImportError, RuntimeError):
            self.failed = True

    def check(self, effect):
        if effect.status() == effect.Status.Error and not self.failed:
            self.failed = True
            self.unavailable.emit()

    def play(self, name):
        if not self.enabled or self.failed or name not in self.effects:
            return
        effects = self.effects[name]
        index = self.tick_index % len(effects) if name == "tick" else 0
        effect = effects[index]
        if name == "tick":
            self.tick_index += 1
        if effect.isLoaded():
            effect.stop()
            effect.play()

    def stop(self):
        for effects in self.effects.values():
            for effect in effects:
                effect.stop()

    def set_enabled(self, enabled):
        self.enabled = enabled
        if not enabled:
            self.stop()
