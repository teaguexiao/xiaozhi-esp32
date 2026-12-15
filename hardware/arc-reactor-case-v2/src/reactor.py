"""Arc B, mm. Check: cad model dfm "$ID" --process printing --technology fdm --material pla"""

import math
import build123d as b
from cad import model

# Coordinates relative to the PCB centre, viewed through the grille.
MX = model.param("mic_x", -3.0, unit="mm")
MY = model.param("mic_y", -5.0, unit="mm")
DROP = model.param("usb_drop", 5.0, min=4, max=6, unit="mm")
X = 4.5
U = 23.2 - DROP
R, INNER = 20.7, 18.8
TOP = 33.6
WHITE, RED, GOLD, ICE = "#eef1f6", "#b31c30", "#f7ae32", "#62dafa"


def box(x, y, z, w, d, h):
    return b.Pos(x, y, z + h / 2) * b.Box(w, d, h)


def disk(r, lo, hi, x=0, y=0):
    return b.Pos(x, y, (lo + hi) / 2) * b.Cylinder(r, hi - lo)


def ring(a, r, lo, hi):
    return disk(r, lo, hi) - disk(a, lo - 1, hi + 1)


def tag(s, name, color=WHITE):
    s.label, s.color = name, color
    return s


def shell():
    s = disk(R, 0, 22) + disk(19.65, 22, 23.8) - disk(INNER, 1.2, 25)
    # Cell locators and low end stops. The PCB guides travel with the tray.
    for sign in (-1, 1):
        s += box(sign * 17.25, 0, 1, 3.9, 5, 4)
        for x in (-4, 10):
            end = 19 if x < 0 else 16.5
            s += box(x, sign * (end + 10.35) / 2, 1, 1.6, end - 10.35, 6.2)
    for sign in (-1, 1):
        s += box(16.6, sign * 8, 7.4, 2.6, 1.8, 5)
    # Slide switch: open towards PCB, rails constrain both ends and faces.
    for sign in (-1, 1):
        s += box(sign * 5.15, -16.4, 8, 1.3, 5, 6.4)
    for z in (8, 13.4):
        s += box(0, -16.4, z, 10, 5, 1)
    s -= box(0, -16, 9, 9, 4.4, 4.4)
    s -= box(0, -20, 10, 6, 5, 2.4)
    s -= box(19, 0, U - 3.8, 9, 13.2, 7.6)
    return tag(s & disk(R, -1, 25), "Base")


def tray():
    # Rigid insulating pad, with guides above so the cell can drop in first.
    s = box(0, 0, 6.2, 30, 20.4, 1)
    for sign in (-1, 1):
        for x in (-4, 10):
            s += box(x, sign * 9.7, 7.2, 3, 1, 3)
    s += box(-6.8, 0, 7.2, 1, 8, 3)
    return tag(s, "Tray")


def divider():
    # Groove faces Sense. Close with thin adhesive film before fitting foam.
    s = disk(18.6, 23.8, 26.6)
    x, y = X + MX, MY
    assert math.hypot(x, y) < 16
    length = math.hypot(x, y + 16.7)
    slot = (
        b.Pos(0, -16.7, 0)
        * b.Rot(Z=math.degrees(math.atan2(y + 16.7, x)))
        * box(length / 2, 0, 23, length, 2, 2.8)
    )
    s -= slot + disk(1, 23, 25.8, x, y) + disk(1, 23, 27, 0, -16.7)
    s -= disk(1.25, 23, 27, 0, 12) + box(0, 16, 23, 1.8, 8, 4)
    return tag(s, "Baffle")


def face():
    s = ring(18.8, R, 23.8, TOP) + ring(19.85, R, 22, 23.8)
    s -= box(19, 0, U - 3.8, 9, 13.2, 7.6)
    s += ring(10.5, R, 31.8, TOP)
    s += ring(14.2, 15.0, 26.6, 31.8)
    s += box(0, -16.9, 26.6, 4, 4.6, 5.2)
    s -= disk(1, 26, 34, 0, -16.7)
    # Coplanar inlays share the first four 0.2 mm print layers.
    rim = ring(18.6, 19.8, 32.8, TOP)
    s -= rim
    tiles = []
    for i in range(10):
        arc = b.Cylinder(14.8, 0.8, arc_size=26, align=None)
        tile = b.Pos(Z=32.8) * b.Rot(Z=36 * i + 5) * (arc - disk(11.6, -1, 2))
        tiles.append(tile)
    s = s.cut(*tiles)
    grille = disk(10.5, 32.2, TOP)
    holes = [disk(0.95, 32, 34)]
    for radius, count in ((2.9, 6), (5.8, 12), (8.65, 18)):
        for i in range(count):
            a = 2 * math.pi * i / count
            holes.append(disk(0.9, 32, 34, radius * math.cos(a), radius * math.sin(a)))
    return [
        tag(s, "Cover"),
        tag(rim, "Halo", RED),
        tag(b.Compound(children=tiles), "Coils", GOLD),
        tag(grille.cut(*holes), "Core", ICE),
    ]


def antenna():
    # 37.5 mm arc at mean radius 18.6. Thickness includes adhesive.
    angle = math.degrees(37.5 / 18.6)
    arc = b.Cylinder(18.7, 17.5, arc_size=angle, align=None) - disk(18.5, -1, 19)
    return tag(b.Pos(Z=5.2) * b.Rot(Z=180 - angle / 2) * arc, "FPC", "#333949")


def fit_parts():
    return [
        tag(box(0, 0, 1.2, 30, 20, 5), "Cell", "#7791ab"),
        tray(),
        tag(box(X, 0, 7.2, 21, 17.8, 16), "Sense_stack", "#198569"),
        tag(box(16, 0, U - 1.6, 2, 9, 3.2), "USB", "#959595"),
        tag(box(21, 0, U - 3.6, 8, 12.6, 7.2), "Plug", "#444444"),
        tag(
            box(0, -16.1, 9.2, 8.5, 4, 4) + box(0, -20.1, 10.4, 2, 4, 1.6),
            "Switch",
            "#404556",
        ),
        antenna(),
        tag(disk(14, 30.1, 31.8) + disk(8, 26.8, 30.1), "Driver", "#484953"),
    ]


def flip(part, z):
    return b.Pos(Z=z) * b.Rot(X=180) * part


@model
def assembled_b():
    return b.Compound(children=[shell(), divider(), *face(), *fit_parts()])


@model
def print_b():
    return b.Compound(
        children=[
            shell(),
            b.Pos(X=46, Y=46, Z=-6.2) * tray(),
            b.Pos(X=46) * flip(divider(), 26.6),
            *[b.Pos(Y=46) * flip(p, TOP) for p in face()],
        ]
    )


@model
def beauty_b():
    return b.Compound(
        children=[
            shell(),
            divider(),
            *face(),
            *[p for p in fit_parts() if p.label != "Plug"],
        ]
    )


@model
def exploded_b():
    cell, pad, board, usb, _, switch, fpc, speaker = fit_parts()
    return b.Compound(
        children=[
            shell(),
            cell,
            switch,
            fpc,
            b.Pos(Z=21) * pad,
            b.Pos(Z=27) * board,
            b.Pos(Z=27) * usb,
            b.Pos(Z=33) * divider(),
            b.Pos(Z=40) * speaker,
            *[b.Pos(Z=55) * p for p in face()],
        ]
    )


if __name__ == "__main__":
    assembled_b()
    beauty_b()
    exploded_b()
    print_b()
