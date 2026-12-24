"""FX04 single deterministic cross-light, cross-receiver sequence. CPU only.
All coordinates are metres. Local +x points to the dusk sun's horizontal
projection. Vertical y and lateral z are independent. No device APIs.
"""
from pathlib import Path
from hashlib import sha256
from typing import NamedTuple
from math import sqrt, hypot
from itertools import product
import re

STOCK = Path(__file__).resolve().parents[2] / 'stock'
SOURCE = STOCK / 'frozen' / 'graphics'
period = (SOURCE / 'src/world/lighting/period.rs').read_text()
dirs = {name: tuple(map(float, values.split(',')))
        for name, values in re.findall(r'const (\w+_SUN): .*?= \[(.*?)\];', period)}
looks = {name: (dirs[direction], float(energy))
         for name, direction, energy in re.findall(
             r'TimeOfDay::(\w+) => Look \{\s+sun: (\w+),\s+intensity: ([\d.]+),', period)}
assert [looks[k][1] for k in ('Day','Dusk','Sunset','Night')] == [1,.24,0,0]
assert 'version = "0.10.30"' in (SOURCE/'Cargo.toml').read_text()
assert 'CFBundleVersion="217"' in (SOURCE.parent/'platform/Apple/build-native.sh').read_text()

def provenance():
    files = ['Cargo.toml','native_shaders.rs','src/world/lighting/period.rs',
             'src/apple/scene.rs','src/apple/lighting.wgsl','shaders/sun.wgsl',
             'shaders/radiance.wgsl','shaders/scene.wgsl','shaders/city_rays.wgsl',
             'shaders/traffic.wgsl','shaders/spray.wgsl','shaders/grove.wgsl']
    hashes = {f: sha256((SOURCE/f).read_bytes()).hexdigest() for f in files}
    expected = dict(line.split()[::-1] for line in (STOCK/'A1.sha256').read_text().splitlines())
    for name in ['hardware','daylight','clear_dusk','nocturnal','night']:
        f = name+'.metal'
        data = (STOCK/'baseline'/f).read_bytes()
        assert sha256(data).hexdigest() == expected[f]
        assert all(t in data for t in [b'town_sun(', b'lamp_irradiance(', b'building_eclipse(',
                                        b'headlights_fs(', b'plume_fs(', b'nativeAny(', b'nativeHit('])
        hashes[f] = expected[f]
    return dict(root=str(SOURCE), version='0.10.30 / 217, Arc07 task', looks=looks, hashes=hashes)

class Receiver(NamedTuple):
    name: str
    x: float
    y: float
    z: float
    kind: str = 'solid'
    eye: float = 140
    rev: int = 1

class Light(NamedTuple):
    name: str
    x: float     # solar direction or finite centre
    y: float
    z: float
    radius: float
    reach: float
    power: float
    cone: int = 0
    gen: int = 1

class Panel(NamedTuple):
    name: str
    x: float
    y0: float
    y1: float
    z0: float
    z1: float
    tau: float = 0
    rev: int = 1

class State(NamedTuple):
    event: str
    period: str = 'Dusk'
    tower: float = 0           # lateral centre or None for demolition
    rev: int = 1
    planned: float = None      # endpoint of a continuous horizontal translation
    tint: float = .72
    car: float = -8
    heading: int = -1
    plume: float = 1.5
    register: bool = False
    blast: float = 0
    radius: float = .25
    life: int = 1
    flash: float = 0
    sky_flash: float = 0
    weather: float = 1
    wave: float = 0
    hill: float = 157
    door: bool = False

def make_states():
    s = State('day',period='Day')
    yield s
    for event, delta in [
        ('mountain',dict(period='Dusk')),
        ('car_cross',dict(car=0)),
        ('ignite',dict(register=True)),
        ('burst',dict(blast=18)),
        ('expand',dict(radius=4,blast=4,car=8)),
        ('remove',dict(tower=None,rev=2,blast=.04)),
        ('afterglow',dict(blast=.001,plume=.5)),
        ('undo',dict(tower=0,rev=3,blast=0)),
        ('reuse_slot',dict(blast=4,life=2,radius=.25)),
        ('repaint',dict(tint=.19)),
        ('sweep_mid',dict(tower=64,planned=128,rev=4)),
        ('sweep_end',dict(tower=128,planned=None,rev=5)),
        ('restore',dict(tower=0,rev=6)),
        ('door_shut',dict(door=True)),
        ('open_and_cut',dict(door=False,hill=124)),
        ('pan_and_rain',dict(wave=.37,weather=.63,heading=1)),
        ('twilight',dict(period='Sunset',register=False,blast=0)),
        ('night',dict(period='Night',car=0,heading=-1)),
        ('one_flash',dict(flash=60,sky_flash=7)),
        ('flash_off',dict(flash=0,sky_flash=0)),
        ('sky_only',dict(sky_flash=3)),
        ('bolt_only',dict(sky_flash=0,flash=33)),
        ('idle',dict(flash=0)),
        ('unchanged',dict())]:
        s = s._replace(event=event, **delta)
        yield s

STATES = tuple(make_states())
# ±0.20 m receiver plus ±0.05 m reconstruction filter. 4 corners and centre.
H = .25
ORIGINS = ((0,0),*product((-H,H),repeat=2))
TAPS = tuple((y,z,d) for y,z in ORIGINS for d in (0,-1,1))
N = len(TAPS)
LIGHTS = ('sun','car','lamp','fire','blast','bolt')
SOURCES = LIGHTS+('sky','emission')
PHASES = ('dynamic','switch','stable')
# The wall, opening, bridge, foliage and hill are separate physical panels.
# Tower and background have individual surface probes, even outside the main view.
def scene(s):
    (vx,vy,vz),power = looks[s.period]
    a,_,b = dirs['LOW_SUN']
    norm = hypot(a,b)
    lights = (
        Light('sun',(vx*a+vz*b)/norm,vy,(vz*a-vx*b)/norm,.004,1150,power),
        Light('car',4,2,s.car,.6,16,12,s.heading),
        Light('lamp',14,5,13,.4,34,3),
        Light('fire',10,2,0,.5,18,s.plume if s.register else 0),
        Light('blast',9,3,0 if s.life==1 else 9,s.radius,27,s.blast,gen=s.life),
        Light('bolt',25,28,4,1,90,s.flash))
    recs = [
        Receiver('street',0,.6,0),Receiver('roof',0,30,0),
        Receiver('edge',0,.6,1.29),Receiver('door',0,.6,9),
        Receiver('bridge',0,.6,15),Receiver('pane',0,.6,22),
        Receiver('leaf',0,.6,26,'thin'),Receiver('gap',0,.6,30),
        Receiver('two_sided',0,2,0,'double'),Receiver('backwall',0,1,0,'back'),
        Receiver('glass',0,1.3,0,'glass'),Receiver('water',0,.5,0,'water'),
        Receiver('wet',0,.4,0,'wet'),Receiver('far',0,1,42,'solid',2750),
        Receiver('cross_block',0,.6,64),Receiver('unknown',0,1.4,9,'unknown'),
        Receiver('background',18,3,0)]
    panels = [
        Panel('ridge',1000,-10,s.hill,-7,7,0,1 if s.hill==157 else 2),
        Panel('beyond',1080,-10,175,34,50),Panel('distant',1050,-10,170,34,50),
        Panel('jamb1',4,-1,8,6,8.5),Panel('jamb2',4,-1,8,9.5,12),
        Panel('lintel',4,3,8,8.5,9.5),Panel('deck',4,3,4,13,17),
        Panel('tinted',5,-1,5,21,23,.75),Panel('crown',5,-1,4,25,27,.47),
        Panel('treesA',5,-1,4,28,29.5,.18),Panel('treesB',5,-1,4,30.5,32,.18)]
    if s.door:
        panels.append(Panel('shutter',4,-1,3,8.5,9.5))
    if s.tower is not None:
        panels.append(Panel('tower',6,-1,8,s.tower-1.3,s.tower+1.3,0,s.rev))
        recs.append(Receiver('tower',6,3,s.tower,'solid',140,s.rev))
    return tuple(recs),lights,tuple(panels)

SCENES = tuple(scene(s) for s in STATES)
