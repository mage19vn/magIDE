"""Sprite animation and tiny hand-drawn effects; no browser, engine or network."""
import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

from .model import ASSETS, SKINS, THEMES
from .motion import pose_for

_ATLAS_CACHE = {}


def heart_path(x, y, size):
    path = QPainterPath(QPointF(x, y + size * .22))
    path.cubicTo(x - size * .7, y - size * .3, x - size * .6, y - size * .9, x, y - size * .48)
    path.cubicTo(x + size * .6, y - size * .9, x + size * .7, y - size * .3, x, y + size * .22)
    return path


def star_polygon(x, y, radius, points=5):
    values = []
    for i in range(points * 2):
        angle = -math.pi / 2 + i * math.pi / points
        r = radius if i % 2 == 0 else radius * .44
        values.append(QPointF(x + math.cos(angle) * r, y + math.sin(angle) * r))
    return QPolygonF(values)


def draw_cloud(painter, x, y, scale=1.0, *, pixel=False, color="#b8e3e5"):
    painter.save(); painter.translate(x, y); painter.scale(scale, scale)
    painter.setPen(QPen(QColor("#7896a2"), 1.4)); painter.setBrush(QColor(color))
    path = QPainterPath()
    if pixel:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        path.moveTo(0, 12)
        for a, b in [(8,12),(8,4),(17,4),(17,0),(29,0),(29,6),(38,6),(38,12),(44,12),(44,24),(37,24),(37,28),(8,28),(8,24),(0,24)]: path.lineTo(a,b)
    else:
        path.moveTo(10,28); path.cubicTo(-4,28,-3,10,10,11); path.cubicTo(10,-2,29,-3,33,10); path.cubicTo(48,8,49,28,34,28)
    path.closeSubpath(); painter.drawPath(path); painter.restore()


class Art:
    def __init__(self):
        self.skin = ""
        self.frames = []
        self.scaled = {}

    def load(self, skin):
        if self.skin == skin and self.frames: return
        if skin not in SKINS: skin = "strawberry"
        self.skin = skin; self.frames = []; self.scaled.clear()
        if skin in _ATLAS_CACHE:
            self.frames=_ATLAS_CACHE[skin]
            return
        _, columns, rows = SKINS[skin]
        image = QPixmap(str(ASSETS / "pets" / (skin + ".png")))
        if image.isNull(): raise ValueError("Không mở được bộ tạo hình Bầy Mo: " + skin)
        # Generated atlases have slightly uneven transparent gutters. Locate those gutters,
        # rather than letting hooves from the previous row appear above the next pose.
        rgba=image.toImage().convertToFormat(QImage.Format.Format_RGBA8888)
        width,height=rgba.width(),rgba.height();alpha=bytes(rgba.constBits())[3::4]
        rows_mass=[sum(a>128 for a in alpha[y*width:(y+1)*width])for y in range(height)]
        columns_mass=[sum(alpha[y*width+x]>128 for y in range(height))for x in range(width)]
        def divisions(length,count,mass):
            points=[0]
            for i in range(1,count):
                ideal=round(i*length/count);radius=max(8,round(length/count*.19))
                candidates=range(max(points[-1]+1,ideal-radius),min(length-1,ideal+radius)+1)
                points.append(min(candidates,key=lambda pos:(sum(mass[max(0,pos-4):pos+5]),abs(pos-ideal))))
            return points+[length]
        xs=divisions(width,columns,columns_mass);ys=divisions(height,rows,rows_mass)
        for row in range(rows):
            for column in range(columns):
                left, top = xs[column],ys[row]
                right, bottom = xs[column+1],ys[row+1]
                self.frames.append(image.copy(left, top, right-left, bottom-top))
        _ATLAS_CACHE[skin]=self.frames

    def sprite(self, index, side, dpr=1.0):
        key = (index, round(side), round(dpr, 2))
        if key not in self.scaled:
            mode = Qt.TransformationMode.FastTransformation if self.skin == "pixel" else Qt.TransformationMode.SmoothTransformation
            image = self.frames[index % len(self.frames)].scaled(QSize(round(side*dpr), round(side*dpr)), Qt.AspectRatioMode.KeepAspectRatio, mode)
            image.setDevicePixelRatio(dpr); self.scaled[key] = image
        return self.scaled[key]

    def thumbnail(self, skin, side=90):
        self.load(skin)
        image = QPixmap(side, side); image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image); sprite = self.sprite(0, side)
        painter.drawPixmap(round((side-sprite.deviceIndependentSize().width())/2), round((side-sprite.deviceIndependentSize().height())/2), sprite)
        painter.end(); return image

    def render(self, size, motion, preferences, *, dragging=False, badge=False, dpr=1.0):
        self.load(preferences["skin"])
        reduced = preferences["reduced_motion"]
        clock = 0.0 if reduced else motion.clock
        action = motion.action
        plan = pose_for(self.skin, action, clock, motion.progress)
        phase=motion.phase
        progress=motion.phase_progress
        offset_x=0.0
        if not reduced and not dragging:
            newer=self.skin in("strawberry","moon")
            if phase=="walk"and action=="walk"and motion.position is not None and not motion.moving:
                plan=pose_for(self.skin,"idle",clock,0)
            elif phase=="bump":
                pulse=math.sin(progress*math.pi)
                plan.update(frame=1 if newer else 2,sx=1-.20*pulse,sy=1+.10*pulse,angle=math.sin(progress*math.pi*5)*4*(1-progress),lift=-3*pulse)
                offset_x=motion.direction*18*pulse
            elif phase=="climb":
                plan.update(frame=(2+int(clock*7)%2)if newer else 4+int(clock*7)%4,sx=.98,sy=1.03,lift=math.sin(clock*9)*2,angle=math.sin(clock*7)*2)
                offset_x=motion.direction*15
            elif phase=="slip":
                plan.update(frame=6 if newer else 11,sx=1.04,sy=.96,lift=math.sin(progress*math.pi*5)*2,angle=math.sin(progress*math.pi*6)*8)
                offset_x=motion.direction*(15-4*progress)
            elif phase=="fall":
                plan.update(frame=6 if newer else 11,sx=.91,sy=1.09,lift=0,angle=motion.direction*math.sin(progress*math.pi)*12)
                offset_x=motion.direction*11*(1-progress)**2
            elif phase=="land":
                squash=math.sin(min(1,progress/.28)*math.pi)if progress<.28 else 0
                bounce=math.sin((progress-.28)/.72*math.pi)*9 if progress>=.28 else 0
                plan.update(frame=15 if newer else 11,sx=1+.22*squash,sy=1-.23*squash,lift=bounce-5*squash,angle=0)
            elif phase=="recover":
                plan.update(frame=1 if newer and progress<.4 else 0,lift=0,sx=1,sy=1,angle=math.sin(progress*math.pi*4)*3*(1-progress))
            elif action=="walk"and motion.moving:plan["lift"]+=abs(math.sin(clock*8))*.9
        if reduced: plan.update(angle=0, lift=0, sx=1, sy=1)
        if dragging: plan.update(frame=6 if self.skin in ("strawberry", "moon") else 11, lift=4, angle=math.sin(clock * 8) * 4 if not reduced else 0)
        image = QImage(round(size*dpr), round(size*dpr), QImage.Format.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(dpr); image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image); painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(size/180, size/180)
        cloud_angle = -.9 if reduced else clock * .85
        cloud_x, cloud_y = 90 + 57*math.cos(cloud_angle)-17, 79+38*math.sin(cloud_angle)-11
        if preferences["cloud"] and math.sin(cloud_angle) < 0:
            draw_cloud(painter, cloud_x, cloud_y, .74, pixel=self.skin == "pixel", color="#e1d9ee" if self.skin == "moon" else "#b8e3e5")
        painter.save(); painter.translate(90+offset_x, 94)
        painter.rotate(0 if reduced else motion.rotation)
        painter.translate(0, -plan["lift"])
        painter.rotate(plan["angle"]); painter.scale(plan["sx"]*((motion.direction if reduced else motion.facing)if not dragging else 1), plan["sy"])
        sprite = self.sprite(plan["frame"], 143, dpr)
        logical = sprite.deviceIndependentSize()
        painter.drawPixmap(round(-logical.width()/2), round(-logical.height()/2), sprite)
        self.props(painter, action, clock, motion.progress, self.skin)
        painter.restore()
        if not dragging and not reduced:self.travel_effects(painter,motion)
        self.particles(painter, action, clock, motion.progress, reduced)
        if preferences["cloud"] and math.sin(cloud_angle) >= 0:
            draw_cloud(painter, cloud_x, cloud_y, .74, pixel=self.skin == "pixel", color="#e1d9ee" if self.skin == "moon" else "#b8e3e5")
        if badge:
            painter.setPen(QPen(QColor("#fff8f6"),2)); painter.setBrush(QColor(THEMES[preferences["theme"]]["accent"]))
            painter.drawEllipse(QRectF(137,23,14,14))
        painter.end()
        return image

    @staticmethod
    def travel_effects(p,motion):
        phase=motion.phase;progress=motion.phase_progress
        p.setPen(Qt.PenStyle.NoPen)
        if phase=="bump":
            for i in range(3):
                x=(167-i*8)if motion.direction>0 else(13+i*8)
                p.setBrush(QColor("#e9bf76"if i%2==0 else"#d99ab0"))
                p.drawPolygon(star_polygon(x,62+i*18,3+math.sin(progress*math.pi)*3))
        elif phase in("climb","slip"):
            x=173 if motion.direction>0 else 7
            p.setPen(QPen(QColor("#b6a2a7"),1.8,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
            for i in range(3):
                y=74+i*21+math.sin(motion.clock*8+i)*3
                p.drawLine(QPointF(x,y),QPointF(x-motion.direction*4,y+5))
            if phase=="slip":
                p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor("#a8cedb"))
                path=QPainterPath(QPointF(120,36+progress*16));path.cubicTo(111,51+progress*16,132,52+progress*16,120,36+progress*16)
                p.drawPath(path)
        elif phase=="fall":
            p.setPen(QPen(QColor(170,181,199,140),2,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
            for i in range(3):
                x=52+i*35;p.drawLine(QPointF(x,25),QPointF(x,38+progress*22))
        elif phase=="land":
            p.setBrush(QColor(192,174,161,round(120*(1-progress))))
            for i in range(6):
                x=42+i*17+(i-2.5)*progress*10
                p.drawEllipse(QRectF(x,156-progress*(9+i%2*5),12+progress*9,5+progress*4))
        elif phase=="recover":
            p.setBrush(QColor(222,174,184,round(180*(1-progress))))
            p.drawPolygon(star_polygon(42,52,4));p.drawPolygon(star_polygon(126,43,3))

    @staticmethod
    def props(p, action, clock, progress, skin):
        p.setPen(Qt.PenStyle.NoPen)
        if action == "graze":
            p.setPen(QPen(QColor("#7fa67a"), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for i in range(9):
                x = -22 + i*8; lean = math.sin(clock*2+i)*3
                p.drawLine(QPointF(x,52),QPointF(x-5+lean,40-i%3*3)); p.drawLine(QPointF(x,52),QPointF(x+4+lean,38+i%2*4))
        elif action == "lick":
            extension = 8 + abs(math.sin(clock*7))*19
            p.setPen(QPen(QColor("#df95aa"), 2)); p.setBrush(QColor("#f5b4c5"))
            p.drawRoundedRect(QRectF(25,14,12,extension),6,6)
            p.setPen(QPen(QColor("#d889a1"),1)); p.drawLine(QPointF(31,18),QPointF(31,14+extension-4))
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(237,170,194,42))
            p.drawEllipse(QRectF(12,31,37,24))
        elif action in ("sleep", "yawn"):
            p.setPen(QColor("#9d8aad")); p.setFont(QFont("Segoe Print", 9))
            for i in range(3): p.drawText(QPointF(18+i*12,-26-i*13-(clock*8+i*4)%12), "z" if i<2 else "Z")
            if action == "yawn":
                p.setPen(QPen(QColor("#c48d9a"),1)); p.setBrush(QColor("#e5adbd")); p.drawEllipse(QRectF(22,8,10,10+math.sin(progress*math.pi)*10))
        elif action == "hug":
            p.setBrush(QColor("#e7a2b8")); p.setPen(QPen(QColor("#bf7892"),1.2)); p.drawPath(heart_path(0,36,43))
        elif action == "read" and skin not in ("strawberry", "moon"):
            p.setBrush(QColor("#f4e5ce")); p.setPen(QPen(QColor("#af8b84"),1.4)); p.drawRoundedRect(QRectF(-26,16,55,34),4,4); p.drawLine(QPointF(1,18),QPointF(1,47))
        elif action == "shy":
            p.setBrush(QColor("#e8c1ce")); p.drawRoundedRect(QRectF(-58,36,116,24),8,8)
            p.setPen(QPen(QColor("#d1a5b5"),1)); p.drawLine(QPointF(-51,42),QPointF(51,42))
        elif action == "float":
            p.setPen(QPen(QColor("#c7a7bc"),1.2)); p.drawLine(QPointF(0,-20),QPointF(10,-68))
            p.setBrush(QColor("#e9c5dc")); p.drawEllipse(QRectF(-3,-91,28,33))
        elif action == "flower" and skin not in ("strawberry", "moon"):
            p.setPen(QPen(QColor("#91a281"),2)); p.drawLine(QPointF(25,38),QPointF(28,14))
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor("#e8b7cd"))
            for i in range(5):
                a=i*math.tau/5; p.drawEllipse(QRectF(23+math.cos(a)*6,9+math.sin(a)*6,9,9))
            p.setBrush(QColor("#edce8d")); p.drawEllipse(QRectF(25,11,6,6))
        elif action == "blush":
            p.setBrush(QColor(230,145,165,85)); p.drawEllipse(QRectF(9,-1,14,7)); p.drawEllipse(QRectF(38,-6,12,7))

    @staticmethod
    def particles(p, action, clock, progress, reduced):
        count = 1 if reduced else 7
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(count):
            phase = (clock*.35+i*.137) % 1
            x = 35 + ((i*31) % 112) + math.sin(clock*2+i)*4
            y = 145-phase*115
            alpha = round(185*math.sin(phase*math.pi))
            if action in ("hearts", "hug", "blush"):
                p.setBrush(QColor(217,129,160,max(30,alpha))); p.drawPath(heart_path(x,y,8+i%3*3))
            elif action in ("stars", "celebrate", "jump"):
                color = ["#e4c58b","#c4b1df","#dfa5bb","#b3caaa"][i%4]
                p.setBrush(QColor(color)); p.drawPolygon(star_polygon(x,y,4+i%3*2))
            elif action == "bubbles":
                p.setBrush(QColor(190,219,229,24)); p.setPen(QPen(QColor(151,190,208,max(60,alpha)),1.4))
                p.drawEllipse(QRectF(x,y,9+i%3*6,9+i%3*6)); p.setPen(Qt.PenStyle.NoPen)
            elif action == "rain":
                p.setBrush(QColor(158,187,211,150)); y = 25 + phase*112
                p.drawRoundedRect(QRectF(x,y,3,8),1.5,1.5)
            elif action == "sneeze":
                p.setBrush(QColor(174,202,202,150)); p.drawEllipse(QRectF(116+i*4,70+i%3*7,3,3))
        if action == "rain": draw_cloud(p,59,14,1.05,color="#d0d7e8")


def app_icon():
    art = Art(); return QIcon(art.thumbnail("strawberry", 128))


def glyph(kind, color="#8a6575", side=20):
    image=QPixmap(side,side);image.fill(Qt.GlobalColor.transparent)
    p=QPainter(image);p.setRenderHint(QPainter.RenderHint.Antialiasing);p.scale(side/20,side/20)
    p.setPen(QPen(QColor(color),1.6,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap));p.setBrush(Qt.BrushStyle.NoBrush)
    if kind=="close":p.drawLine(6,6,14,14);p.drawLine(6,14,14,6)
    elif kind=="minus":p.drawLine(5,10,15,10)
    elif kind=="heart":p.setBrush(QColor(color));p.setPen(Qt.PenStyle.NoPen);p.drawPath(heart_path(10,13,11))
    elif kind=="settings":
        p.drawEllipse(QRectF(6,6,8,8))
        for angle in range(0,360,45):
            a=math.radians(angle);p.drawLine(QPointF(10+math.cos(a)*6,10+math.sin(a)*6),QPointF(10+math.cos(a)*8,10+math.sin(a)*8))
    elif kind=="send":p.drawLine(4,4,16,10);p.drawLine(16,10,4,16);p.drawLine(4,16,7,10);p.drawLine(7,10,4,4);p.drawLine(7,10,16,10)
    elif kind=="reset":p.drawArc(QRectF(4,4,12,12),45*16,280*16);p.drawLine(4,4,4,9);p.drawLine(4,4,9,4)
    p.end();return QIcon(image)
