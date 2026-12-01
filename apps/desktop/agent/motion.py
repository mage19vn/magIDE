"""Floor roaming, wall bonks, partial climbs and gravity-driven falls."""
from dataclasses import dataclass
import math
import random

ACTIVITIES = {'idle': ('Ngồi chơi', 5.0), 'walk': ('Đi, leo rồi rơi', 12.0), 'graze': ('Gặm cỏ', 5.5), 'hearts': ('Thả tim', 4.0), 'lick': ('Liếm màn hình', 3.5), 'jump': ('Nhảy lên', 3.0), 'sleep': ('Ngủ một chút', 9.0), 'yawn': ('Ngáp ngủ', 3.5), 'wave': ('Vẫy tay', 3.0), 'dance': ('Nhảy múa', 5.0), 'spin': ('Xoay một vòng', 3.0), 'shy': ('Núp ngại ngùng', 4.0), 'hug': ('Ôm một trái tim', 4.0), 'read': ('Đọc sách', 7.0), 'stars': ('Ngắm sao', 5.0), 'bubbles': ('Chơi bong bóng', 5.0), 'stretch': ('Vươn vai', 4.0), 'sneeze': ('Hắt xì', 2.5), 'celebrate': ('Tung hoa giấy', 4.0), 'flower': ('Ngửi hoa', 5.0), 'sit': ('Ngồi ngoan', 6.0), 'float': ('Bay cùng bóng', 6.0), 'blush': ('Má hồng', 4.0), 'rain': ('Mưa nhỏ xíu', 5.0)}


@dataclass(frozen=True)
class Bounds:
    x: float
    y: float
    width: float
    height: float

    def travel(self, size): return max(0.0, self.width - size), max(0.0, self.height - size)


def perimeter(area, size):
    width, height = area.travel(size)
    return max(1.0, 2 * (width + height))


def route_point(distance, area, size):
    width, height = area.travel(size)
    distance %= perimeter(area, size)
    if distance < width: return area.x + distance, area.y + height, 0
    distance -= width
    if distance < height: return area.x + width, area.y + height - distance, 1
    distance -= height
    if distance < width: return area.x + width - distance, area.y, 2
    return area.x, area.y + min(height, max(0, distance - width)), 3


def clamp(x, y, area, size):
    width, height = area.travel(size)
    return max(area.x, min(x, area.x + width)), max(area.y, min(y, area.y + height))


def nearest_route(x, y, area, size):
    width, height = area.travel(size)
    x, y = clamp(x, y, area, size)
    lx, ly = x - area.x, y - area.y
    candidates = [(height - ly, lx), (width - lx, width + height - ly),
                  (ly, width + height + width - lx), (lx, 2 * width + height + ly)]
    return min(candidates, key=lambda item: item[0])[1] % perimeter(area, size)


class Motion:
    DURATIONS={"bump":.58,"slip":.72,"land":.60,"recover":.46}

    def __init__(self, rng=None):
        self.rng=rng or random.Random()
        self.distance = 0.0
        self.action = "walk"
        self.elapsed = 0.0
        self.clock = 0.0
        self.duration = 12.0
        self.edge = 0
        self.rotation = 0.0
        self.free = None
        self.paused = False
        self.position=None;self.phase="walk";self.phase_elapsed=0.0
        self.direction=1;self.moving=False;self.velocity_y=0.0
        self.climb_fraction=.58;self.climb_height=0.0;self.fall_start=0.0
        self._geometry=None;self._floor=0.0;self._height=0.0;self._rise=0.0

    def play(self, action):
        if action not in ACTIVITIES: raise ValueError("Hoạt động chưa có.")
        self.action = action; self.elapsed = 0.0; self.duration = ACTIVITIES[action][1]
        if action!="walk"and self.phase in("bump","climb","slip"):
            if self.position and self.position[1]<self._floor-1:self.begin_fall()
            else:self.transition("walk")

    @property
    def progress(self): return min(1.0, self.elapsed / max(.1, self.duration))

    @property
    def phase_progress(self):
        if self.phase=="climb":return min(1.0,self._rise/max(1,self.climb_height))
        if self.phase=="fall":return min(1.0,max(0,(self.position[1]-self.fall_start)/max(1,self._floor-self.fall_start)))if self.position else 0
        return min(1.0,self.phase_elapsed/self.DURATIONS.get(self.phase,1))

    @property
    def facing(self):
        if self.phase=="recover":
            p=self.phase_progress;p=p*p*(3-2*p)
            return self.direction*(1-2*p)
        return self.direction

    @property
    def on_floor(self):return self.phase=="walk"and self.position is not None and abs(self.position[1]-self._floor)<1

    def transition(self,phase):self.phase=phase;self.phase_elapsed=0.0

    def begin_fall(self):
        self.transition("fall");self.velocity_y=20.0
        self.fall_start=self.position[1]if self.position else self._floor

    def reset(self,area,size,x=None,*,direction=None):
        width,height=area.travel(size)
        self._geometry=(area,size);self._floor=area.y+height;self._height=height
        self.position=(area.x+width*.5 if x is None else clamp(x,self._floor,area,size)[0],self._floor)
        if direction in(-1,1):self.direction=direction
        self.free=None;self.edge=0;self.rotation=0;self.velocity_y=0;self.moving=False;self.transition("walk")
        self.distance=nearest_route(*self.position,area,size)

    def drag_to(self, x, y, area, size):
        self.free = clamp(x, y, area, size)
        self.position=self.free;self._geometry=(area,size);self._height=area.travel(size)[1];self._floor=area.y+self._height
        self.distance = nearest_route(*self.free, area, size)
        if self.position[1]<self._floor-1:self.begin_fall()
        else:self.free=None;self.transition("walk")

    def step(self, dt, area, size, speed, *, hold=False, reduced=False):
        dt = max(0.0, min(1.0, dt))
        self.clock += dt
        self.elapsed += dt
        if self.action != "walk" and self.elapsed >= self.duration:
            self.play("walk" if not self.paused else "idle")
        width,height=area.travel(size);floor=area.y+height
        if self.position is None:
            x,_,_=route_point(self.distance,area,size);self.reset(area,size,x)
        elif self._geometry!=(area,size):
            self.position=clamp(*self.position,area,size);self.free=None
            self._geometry=(area,size);self._floor=floor;self._height=height
            if self.position[1]<floor-1:self.begin_fall()
            else:self.transition("walk")
        self._floor=floor;self._height=height;self.moving=False
        if reduced:
            self.position=(self.position[0],floor);self.free=None;self.edge=0;self.rotation=0;self.transition("walk")
        else:
            seconds=min(.12,dt);steps=max(1,math.ceil(seconds/.016));step=seconds/steps
            for _ in range(steps):
                self.advance(step,area,size,max(1,speed),hold)
        x,y=clamp(*self.position,area,size);self.position=(x,y)
        if self.phase=="walk":self.free=None
        if self.free is not None:self.free=self.position
        self.edge=(1 if self.direction>0 else 3)if self.phase in("climb","slip","fall")and y<floor-1 else 0
        target=-90*self.direction if self.phase in("climb","slip")else (-90*self.direction*(1-self.phase_progress)**2 if self.phase=="fall" else 0)
        delta=(target-self.rotation+180)%360-180
        self.rotation=target if reduced else self.rotation+max(-360*dt,min(360*dt,delta))
        self.distance=nearest_route(x,y,area,size)
        return x, y

    def advance(self,dt,area,size,speed,hold):
        width,height=area.travel(size);x,y=self.position;floor=area.y+height
        autonomous=self.action=="walk"and not self.paused and not hold
        if self.phase not in("fall","land","recover")and not autonomous:return
        self.phase_elapsed+=dt
        if self.phase=="walk":
            if width<1:self.position=(area.x,floor);return
            new_x=max(area.x,min(area.x+width,x+self.direction*speed*dt))
            self.moving=abs(new_x-x)>.001;self.position=(new_x,floor)
            if (self.direction>0 and new_x>=area.x+width)or(self.direction<0 and new_x<=area.x):
                self.climb_fraction=self.rng.uniform(.5,2/3)
                self.climb_height=min(height,max(0,(height+size)*self.climb_fraction))
                self._rise=0;self.transition("bump")
        elif self.phase=="bump":
            if self.phase_elapsed>=self.DURATIONS["bump"]:
                if height<24:self.transition("recover")
                else:self.transition("climb")
        elif self.phase=="climb":
            self._rise=min(self.climb_height,self._rise+max(65,speed*1.65)*dt)
            self.position=(area.x+width if self.direction>0 else area.x,floor-self._rise);self.moving=True
            if self._rise>=self.climb_height:self.transition("slip")
        elif self.phase=="slip":
            if self.phase_elapsed>=self.DURATIONS["slip"]:self.begin_fall()
        elif self.phase=="fall":
            self.velocity_y+=max(520,(height+size)*1.3)*dt
            self.position=clamp(x-self.direction*max(22,speed*.64)*dt,y+self.velocity_y*dt,area,size);self.moving=True
            if self.position[1]>=floor:
                self.position=(self.position[0],floor);self.free=None;self.velocity_y=0;self.transition("land")
        elif self.phase=="land":
            if self.phase_elapsed>=self.DURATIONS["land"]:
                if self.action=="walk"and not self.paused:self.transition("recover")
                else:self.direction*=-1;self.transition("walk")
        elif self.phase=="recover"and self.phase_elapsed>=self.DURATIONS["recover"]:
            self.direction*=-1;self.transition("walk")


def pose_for(skin, action, clock, progress):
    """Separate frame sequences and transform effects for each of the 24 activities."""
    newer = skin in ("strawberry", "moon")
    frame = 0
    if action == "walk": frame = (2 + int(clock * 7) % 2) if newer else 4 + int(clock * 7) % 4
    elif action == "idle": frame = 1 if newer and int(clock * 5) % 31 == 26 else 2 if not newer and int(clock * 5) % 31 == 26 else 0
    else:
        table = {"graze": 4, "hearts": 8, "lick": 5, "jump": 6, "sleep": 7, "yawn": 1,
                 "wave": 12, "dance": 9, "spin": 9, "shy": 10, "hug": 11, "read": 14,
                 "stars": 8, "bubbles": 6, "stretch": 15, "sneeze": 1, "celebrate": 9,
                 "flower": 13, "sit": 11, "float": 6, "blush": 10, "rain": 11}
        old = {"graze": 8, "hearts": 9, "lick": 8, "jump": 11, "sleep": 2, "yawn": 2,
               "wave": 9, "dance": 9, "spin": 9, "shy": 10, "hug": 9, "read": 8,
               "stars": 8, "bubbles": 9, "stretch": 1, "sneeze": 2, "celebrate": 9,
               "flower": 8, "sit": 0, "float": 11, "blush": 10, "rain": 10}
        frame = (table if newer else old).get(action, 0)
    angle = 0.0; lift = 0.0; sx = sy = 1.0
    if action == "jump":
        lift = abs(math.sin(progress * math.pi * 3)) * 29
        sx, sy = (1.06, .93) if lift < 3 else (.96, 1.04)
    elif action == "dance": angle = math.sin(clock * 8) * 13; lift = abs(math.sin(clock * 8)) * 7
    elif action == "spin": angle = progress * 720
    elif action == "float": lift = 13 + math.sin(clock * 2.2) * 11; angle = math.sin(clock * 1.8) * 6
    elif action == "graze": angle = math.sin(clock * 5) * 4
    elif action == "wave": angle = math.sin(clock * 8) * 5
    elif action == "stretch": sx = 1 + math.sin(progress * math.pi) * .11; sy = 1 - math.sin(progress * math.pi) * .08
    elif action == "sneeze": angle = math.sin(clock * 24) * 7 * (1 - progress)
    elif action == "shy": lift = -math.sin(progress * math.pi) * 10; sx = .94
    elif action == "sleep": sy = 1 + math.sin(clock * 1.5) * .025
    elif action == "yawn": sy = 1 + math.sin(progress * math.pi) * .08
    elif action == "sit": sy = .96 if newer else .84; sx = 1.03; lift = -5
    else: sy = 1 + math.sin(clock * 1.8) * .012
    return dict(frame=frame, angle=angle, lift=lift, sx=sx, sy=sy, effect=action)
