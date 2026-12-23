#!/usr/bin/env python3
"""Caught Red-Pawed: a guilty Christmas dog blaming the cat.
Pure-stdlib flat vector-style rasterizer. Deterministic, offline.
Writes /output/entry.png if /output exists, else ./entry.png.
"""
import math, os, struct, zlib

W = H = 1024
SS = 2                      # supersample factor for antialiasing
SW, SH = W * SS, H * SS
buf = bytearray(SW * SH * 3)

def C(hexs):
    return (int(hexs[1:3], 16), int(hexs[3:5], 16), int(hexs[5:7], 16))

# palette
WALL   = C("#17453d"); WALL2 = C("#1f5a4d"); GLOW = C("#2a6b57")
CREAM  = C("#f7ead2"); CLOTH = C("#fdf6e9"); CLOTH_SH = C("#e8d9bd")
RED    = C("#c1272d"); RED_D = C("#8f1d22"); SAUCE = C("#d7263d")
GOLD   = C("#e9b44c"); DOG   = C("#d99a4e"); DOG_L = C("#f0c078")
DOG_D  = C("#8a5a2b"); EAR   = C("#6e4520"); MUZZ  = C("#f6e3c0")
INK    = C("#2b1d12"); WHITE = C("#ffffff"); PINK  = C("#e88ca0")
CAT    = C("#9aa3ad"); CAT_D = C("#6d7681"); CAT_L = C("#c9cfd6")
GREEN  = C("#1e6b3a"); GREEN_L = C("#2e8b4f"); GREEN_D = C("#144d29")
MEAT   = C("#b06a35"); MEAT_D = C("#7e451f"); BONE  = C("#fff3da")
WOOD   = C("#7a4a26")

def _span(y, x0, x1, col):
    if y < 0 or y >= SH: return
    x0 = max(0, x0); x1 = min(SW - 1, x1)
    if x1 < x0: return
    i = (y * SW + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)

def rect(x, y, w, h, col):
    for yy in range(int(y*SS), int((y+h)*SS)):
        _span(yy, int(x*SS), int((x+w)*SS)-1, col)

def ellipse(cx, cy, rx, ry, col):
    cx, cy, rx, ry = cx*SS, cy*SS, rx*SS, ry*SS
    for yy in range(int(cy-ry), int(cy+ry)+1):
        t = (yy - cy) / ry
        if abs(t) > 1: continue
        dx = rx * math.sqrt(1 - t*t)
        _span(yy, int(cx-dx), int(cx+dx), col)

def rellipse(cx, cy, rx, ry, ang, col):
    """rotated ellipse, ang in degrees"""
    a = math.radians(ang); ca, sa = math.cos(a), math.sin(a)
    R = max(rx, ry)
    for yy in range(int((cy-R)*SS), int((cy+R)*SS)+1):
        for xx in range(int((cx-R)*SS), int((cx+R)*SS)+1):
            dx = (xx/SS - cx); dy = (yy/SS - cy)
            u = dx*ca + dy*sa; v = -dx*sa + dy*ca
            if (u/rx)**2 + (v/ry)**2 <= 1 and 0 <= xx < SW and 0 <= yy < SH:
                i = (yy*SW+xx)*3; buf[i:i+3] = bytes(col)

def poly(pts, col):
    P = [(x*SS, y*SS) for x, y in pts]
    ys = [p[1] for p in P]
    for yy in range(int(min(ys)), int(max(ys))+1):
        nodes = []
        for i in range(len(P)):
            x1, y1 = P[i]; x2, y2 = P[(i+1) % len(P)]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                nodes.append(x1 + (yy-y1) * (x2-x1) / (y2-y1))
        nodes.sort()
        for i in range(0, len(nodes)-1, 2):
            _span(yy, int(nodes[i]), int(nodes[i+1]), col)

def line(x1, y1, x2, y2, w, col):
    """thick round-capped line"""
    dx, dy = x2-x1, y2-y1
    L = math.hypot(dx, dy) or 1
    nx, ny = -dy/L*w/2, dx/L*w/2
    poly([(x1+nx, y1+ny), (x2+nx, y2+ny), (x2-nx, y2-ny), (x1-nx, y1-ny)], col)
    ellipse(x1, y1, w/2, w/2, col); ellipse(x2, y2, w/2, w/2, col)

def path(pts, w, col):
    for i in range(len(pts)-1):
        line(pts[i][0], pts[i][1], pts[i+1][0], pts[i+1][1], w, col)

def arc(cx, cy, rx, ry, a0, a1, w, col):
    pts = []
    steps = 40
    for i in range(steps+1):
        a = math.radians(a0 + (a1-a0)*i/steps)
        pts.append((cx + rx*math.cos(a), cy + ry*math.sin(a)))
    path(pts, w, col)

def star(cx, cy, r, col):
    pts = []
    for i in range(10):
        a = -math.pi/2 + i*math.pi/5
        rr = r if i % 2 == 0 else r*0.45
        pts.append((cx + rr*math.cos(a), cy + rr*math.sin(a)))
    poly(pts, col)

# ---------- tiny 5x7 bitmap font ----------
FONT = {
 'T': ["11111","00100","00100","00100","00100","00100","00100"],
 'H': ["10001","10001","10001","11111","10001","10001","10001"],
 'E': ["11111","10000","10000","11110","10000","10000","11111"],
 'C': ["01110","10001","10000","10000","10000","10001","01110"],
 'A': ["01110","10001","10001","11111","10001","10001","10001"],
 'D': ["11100","10010","10001","10001","10001","10010","11100"],
 'I': ["11111","00100","00100","00100","00100","00100","11111"],
 '.': ["00000","00000","00000","00000","00000","01100","01100"],
 ' ': ["00000"]*7,
}
def text(s, cx, y, scale, col):
    wch = 6*scale
    x = cx - len(s)*wch/2
    for ch in s:
        g = FONT[ch]
        for r, row in enumerate(g):
            for c, bit in enumerate(row):
                if bit == '1':
                    rect(x + c*scale, y + r*scale, scale, scale, col)
        x += wch

# ================= scene =================
def draw():
    # wall + warm glow behind dog
    rect(0, 0, W, H, WALL)
    ellipse(512, 430, 470, 400, WALL2)
    ellipse(512, 400, 350, 310, GLOW)

    # garland with lights across the top
    pts = [(x, 58 + 34*math.sin(x/1024*math.pi*3)) for x in range(0, 1025, 32)]
    path(pts, 10, GREEN_D)
    bulb_cols = [RED, GOLD, C("#7fd4c1"), PINK]
    for i, x in enumerate(range(40, 1024, 72)):
        y = 58 + 34*math.sin(x/1024*math.pi*3)
        ellipse(x, y+16, 13, 17, bulb_cols[i % 4])
        ellipse(x-4, y+10, 4, 6, WHITE)

    # ---- Christmas tree, left background ----
    tx = 128
    rect(tx-14, 600, 28, 60, WOOD)
    for i, (ty, tw) in enumerate([(470, 190), (370, 155), (275, 118)]):
        poly([(tx-tw/2, ty+150), (tx+tw/2, ty+150), (tx, ty)], [GREEN_D, GREEN, GREEN_L][i])
    star(tx, 258, 30, GOLD)
    for (ox, oy, col) in [(-55,430,RED),(40,455,GOLD),(-25,520,GOLD),(60,545,RED),
                          (-70,575,PINK),(15,600,RED),(0,375,RED),(-38,340,GOLD),(42,350,PINK)]:
        ellipse(tx+ox, oy, 13, 13, col)
        ellipse(tx+ox-4, oy-4, 4, 4, WHITE)
    # presents under tree
    rect(38, 648, 74, 56, RED);  rect(68, 648, 14, 56, GOLD); rect(38, 670, 74, 12, GOLD)
    rect(122, 668, 60, 42, C("#2a7f8f")); rect(146, 668, 12, 42, CREAM)

    # ---- window / picture right background: wreath ----
    ellipse(905, 215, 78, 78, GREEN)
    ellipse(905, 215, 46, 46, WALL)
    for i in range(10):
        a = i/10*2*math.pi
        ellipse(905+62*math.cos(a), 215+62*math.sin(a), 10, 10, RED if i % 2 else GOLD)
    poly([(905,300),(872,268),(905,282)], RED); poly([(905,300),(938,268),(905,282)], RED)
    ellipse(905, 290, 12, 12, RED_D)

    # ================= DOG (big, centre) =================
    # body behind table
    ellipse(450, 640, 235, 190, DOG)
    ellipse(450, 680, 150, 130, DOG_L)
    # Santa hat flopped on head (drawn after ears later partially) - ears first
    rellipse(238, 385, 62, 150, 18, EAR)     # left ear
    rellipse(662, 385, 62, 150, -18, EAR)    # right ear
    rellipse(248, 400, 34, 105, 18, DOG_D)
    rellipse(652, 400, 34, 105, -18, DOG_D)
    # head
    ellipse(450, 390, 222, 205, DOG)
    ellipse(450, 330, 190, 150, DOG_L)       # forehead light (soft top)
    ellipse(450, 390, 222, 205, DOG)         # repaint base, keep simple flat
    # forehead patch
    ellipse(450, 300, 120, 78, DOG_L)
    # cheeks
    ellipse(318, 480, 62, 52, DOG_L)
    ellipse(582, 480, 62, 52, DOG_L)

    # raised guilty eyebrows
    arc(362, 300, 52, 30, 200, 335, 13, EAR)
    arc(538, 300, 52, 30, 205, 340, 13, EAR)

    # HUGE wide fake-innocent eyes staring at camera
    for ex in (362, 538):
        ellipse(ex, 368, 62, 70, WHITE)
        ellipse(ex, 368, 62, 70, WHITE)
        ellipse(ex, 372, 27, 32, INK)        # pupil, dead-centre on viewer
        ellipse(ex-10, 356, 10, 12, WHITE)   # sparkle
        ellipse(ex+12, 386, 5, 6, WHITE)
        arc(ex, 368, 62, 70, 180, 360, 7, DOG_D)   # upper lid line

    # muzzle
    ellipse(450, 508, 128, 92, MUZZ)
    # nose
    ellipse(450, 468, 52, 36, INK)
    ellipse(432, 455, 16, 10, C("#5a4632"))
    # mouth: small guilty wobble
    path([(450,500),(450,522)], 7, INK)
    arc(422, 520, 30, 18, 15, 150, 7, INK)
    arc(478, 520, 30, 18, 30, 165, 7, INK)

    # cranberry sauce: broken, asymmetric smears (gaps keep the muzzle
    # and guilty wobbly mouth readable; no neat red "smile" band)
    rellipse(372, 522, 52, 22, 32, SAUCE)       # dragged across left jaw
    rellipse(330, 482, 36, 15, -34, SAUCE)      # up the left cheek
    ellipse(405, 556, 30, 20, SAUCE)            # chin-left blob
    rellipse(528, 548, 44, 20, -18, SAUCE)      # right jaw, lower than left
    ellipse(565, 500, 18, 13, SAUCE)
    ellipse(478, 578, 26, 16, SAUCE)            # under-chin smear
    for (sx, sy, sr) in [(352,548,9),(588,532,8),(432,512,8),(512,516,7),(388,578,8)]:
        ellipse(sx, sy, sr, sr*0.8, SAUCE)      # splatter dots
    rellipse(378, 516, 22, 8, 32, C("#ff7d8f"))  # wet highlights
    rellipse(522, 542, 18, 7, -18, C("#ff7d8f"))
    # redraw the guilty mouth over the sauce gap
    path([(450,500),(450,520)], 7, INK)
    arc(424, 518, 28, 16, 15, 150, 7, INK)
    arc(476, 518, 28, 16, 30, 165, 7, INK)
    # one drip falling from chin toward the table
    path([(468,586),(468,612)], 14, SAUCE)
    ellipse(468, 626, 11, 15, SAUCE)

    # Santa hat, tilted, pompom flopping right
    poly([(300,238),(585,205),(520,105),(385,120)], RED)
    rellipse(452, 222, 158, 34, -6, WHITE)
    path([(520,105),(612,150),(640,215)], 44, RED)
    ellipse(645, 232, 34, 34, WHITE)

    # ---- left arm raised, paw clutching a drumstick ----
    line(268, 620, 168, 500, 74, DOG)
    # drumstick meat
    rellipse(128, 415, 58, 82, -28, MEAT)
    rellipse(112, 392, 30, 48, -28, C("#c9834a"))
    ellipse(100, 368, 14, 20, C("#e0a05e"))
    # bite marks + sauce on the drumstick meat
    arc(158, 385, 26, 34, 300, 95, 7, MEAT_D)
    rellipse(128, 448, 34, 16, -28, SAUCE)
    # bone down into paw
    line(160, 478, 182, 532, 26, BONE)
    ellipse(168, 540, 17, 17, BONE); ellipse(196, 540, 17, 17, BONE)
    # paw gripping bone, sauce on paw
    ellipse(178, 512, 46, 40, DOG_L)
    for fx in (-26, 0, 26):
        arc(178+fx, 500, 15, 20, 300, 130, 6, DOG_D)
    ellipse(160, 528, 20, 14, SAUCE); ellipse(198, 492, 14, 11, SAUCE)

    # ---- right arm extended toward the cat (paw itself redrawn
    #      in front of the cat below, so the accusing toe stays visible) ----
    line(620, 625, 745, 592, 70, DOG)

    # ================= TABLE =================
    # cloth front
    poly([(30,700),(994,700),(994,1024),(30,1024)], CLOTH)
    poly([(30,700),(994,700),(994,760),(30,760)], CLOTH_SH)
    # tabletop
    ellipse(512, 705, 492, 78, CLOTH)
    ellipse(512, 698, 492, 74, WHITE)
    # red runner
    poly([(330,742),(700,742),(760,1024),(270,1024)], RED)
    poly([(330,742),(700,742),(714,800),(316,800)], RED_D)
    # cloth fold shading
    for fx in (120, 230, 820, 920):
        path([(fx,780),(fx-12,1024)], 10, CLOTH_SH)

    # ---- torn turkey on platter, front-left of dog ----
    ellipse(360, 792, 185, 44, C("#cfd6dd"))          # platter
    ellipse(360, 784, 185, 42, C("#eef2f5"))
    rellipse(350, 738, 128, 72, -6, MEAT)              # turkey body
    rellipse(322, 712, 80, 44, -10, C("#c9834a"))
    ellipse(300, 695, 26, 16, C("#e0a05e"))
    # ripped-open cavity: dark interior, irregular pale torn meat around it
    ellipse(410, 738, 52, 36, C("#6e3d1c"))
    for (sx, sy, sr) in [(368,722,22),(400,708,20),(438,718,20),(452,746,18),
                         (428,766,20),(392,768,20),(364,748,18)]:
        ellipse(sx, sy, sr, sr*0.7, C("#e3b877"))
    ellipse(410, 740, 34, 23, C("#7e451f"))
    for (sx, sy) in [(388,730),(420,752),(438,732),(402,758)]:
        ellipse(sx, sy, 11, 8, C("#d9a84e"))   # stuffing crumbs
    rellipse(404, 738, 22, 11, -12, SAUCE)     # sauce splashed inside
    # torn shreds hanging off the carcass
    for (sx, sy, a) in [(300,782,70),(345,792,85),(452,770,55),(262,758,40)]:
        rellipse(sx, sy, 30, 11, a, C("#e8b06a"))
    # remaining drumstick on turkey + bare bone sticking out
    line(452, 712, 508, 672, 24, BONE)
    ellipse(514, 664, 16, 16, BONE); ellipse(492, 656, 15, 15, BONE)
    rellipse(238, 762, 44, 30, 24, MEAT_D)             # other leg, gnawed
    line(205, 782, 168, 806, 18, BONE)
    ellipse(162, 812, 13, 13, BONE); ellipse(180, 820, 12, 12, BONE)
    # scattered peas / carrots / sauce splats on cloth
    for (px, py) in [(180,760),(560,790),(610,748),(150,835),(590,845),(250,880)]:
        ellipse(px, py, 11, 11, GREEN_L)
    for (px, py, a) in [(205,805,30),(575,820,-20),(640,790,50)]:
        rellipse(px, py, 26, 9, a, C("#e07b2a"))
    for (px, py, pr) in [(545,725,20),(170,720,16),(620,850,24),(300,845,18)]:
        ellipse(px, py, pr, pr*0.6, SAUCE)

    # ---- red paw prints trailing across the cloth ----
    def pawprint(cx, cy, s, ang):
        a = math.radians(ang)
        def rot(dx, dy):
            return (cx + dx*math.cos(a)-dy*math.sin(a), cy + dx*math.sin(a)+dy*math.cos(a))
        x, y = rot(0, 10*s); ellipse(x, y, 20*s, 16*s, SAUCE)
        for dx in (-24, -8, 8, 24):
            x, y = rot(dx*s, -14*s); ellipse(x, y, 8*s, 11*s, SAUCE)
    # trail on the white cloth, clear of the red runner and caption
    pawprint(150, 862, 1.05, 18)
    pawprint(105, 788, 0.9, -12)
    pawprint(815, 862, 1.05, -16)
    pawprint(905, 812, 0.9, 14)
    pawprint(770, 800, 0.8, 30)

    # candle + wine glass knocked over (chaos details)
    rect(88, 612, 26, 74, CREAM); ellipse(101, 600, 11, 18, GOLD); ellipse(101, 604, 5, 9, C("#fff2b0"))
    rect(80, 684, 42, 10, GOLD)
    # spilt wine puddle where a glass went over
    ellipse(700, 752, 42, 11, RED)
    ellipse(664, 762, 18, 7, RED)
    ellipse(688, 748, 14, 5, C("#e05a6b"))

    # ================= CAT (spotless, deadpan) =================
    cx0 = 888
    # tail curled neatly around its feet, tip striped
    path([(cx0+58,750),(cx0+92,748),(cx0+100,706),(cx0+88,668)], 24, CAT)
    path([(cx0+96,716),(cx0+88,690)], 24, CAT_D)
    ellipse(cx0+86, 662, 14, 14, CAT_D)
    # body sitting upright on table
    ellipse(cx0, 668, 72, 92, CAT)
    ellipse(cx0, 692, 44, 62, CAT_L)
    # front legs + neat clean paws
    line(cx0-30, 700, cx0-32, 762, 30, CAT)
    line(cx0+30, 700, cx0+32, 762, 30, CAT)
    ellipse(cx0-32, 768, 24, 14, CAT_L); ellipse(cx0+32, 768, 24, 14, CAT_L)
    # short tabby stripes kept inside the flank silhouette
    for sy in (640, 672, 704):
        line(cx0-60, sy, cx0-42, sy+7, 8, CAT_D)
        line(cx0+60, sy, cx0+42, sy+7, 8, CAT_D)
    # head
    poly([(cx0-58,478),(cx0-66,408),(cx0-14,452)], CAT)   # ears
    poly([(cx0+58,478),(cx0+66,408),(cx0+14,452)], CAT)
    poly([(cx0-52,462),(cx0-56,428),(cx0-24,452)], PINK)
    poly([(cx0+52,462),(cx0+56,428),(cx0+24,452)], PINK)
    ellipse(cx0, 518, 76, 68, CAT)
    ellipse(cx0, 548, 40, 30, CAT_L)
    for fx in (-24, 0, 24):                    # forehead tabby stripes
        line(cx0+fx, 458, cx0+fx, 480, 8, CAT_D)
    # deadpan half-lidded eyes, looking at viewer
    for ex in (cx0-32, cx0+32):
        ellipse(ex, 512, 17, 15, C("#f4c542"))
        ellipse(ex, 512, 6, 12, INK)
        rect(ex-19, 492, 38, 13, CAT)                  # heavy lid
        line(ex-19, 506, ex+19, 506, 6, CAT_D)
    # tiny nose + flat unimpressed mouth
    poly([(cx0-8,540),(cx0+8,540),(cx0,550)], PINK)
    line(cx0-16, 562, cx0+16, 562, 6, INK)
    # whiskers
    for sgn in (-1, 1):
        for dy in (-8, 4, 16):
            line(cx0+sgn*38, 545+dy, cx0+sgn*92, 540+dy*2, 4, WHITE)
    # little red bow tie: dressed for dinner, clearly innocent
    poly([(cx0,592),(cx0-34,576),(cx0-34,608)], RED)
    poly([(cx0,592),(cx0+34,576),(cx0+34,608)], RED)
    ellipse(cx0, 592, 10, 10, RED_D)

    # ---- the accusing paw, in front, one toe aimed at the cat ----
    line(720, 604, 772, 596, 62, DOG)
    ellipse(784, 594, 46, 40, DOG_L)
    line(816, 590, 856, 586, 25, DOG_L)        # the pointing toe, aimed
    ellipse(860, 586, 13, 13, DOG_L)           # at the cat, not touching it
    for fx in (-16, 10):                       # curled toes under the paw
        arc(784+fx, 612, 15, 15, 10, 180, 6, DOG_D)
    ellipse(762, 574, 17, 12, SAUCE)           # sauce on the accusing paw
    ellipse(838, 588, 9, 6, SAUCE)

    # ================= caption banner =================
    rect(0, 928, W, 96, RED_D)
    rect(0, 928, W, 8, GOLD)
    text("THE CAT DID IT.", 512, 948, 8, CREAM)

# ================= output =================
def downsample():
    out = bytearray(W*H*3)
    for y in range(H):
        for x in range(W):
            r = g = b = 0
            for dy in range(SS):
                base = ((y*SS+dy)*SW + x*SS) * 3
                for dx in range(SS):
                    i = base + dx*3
                    r += buf[i]; g += buf[i+1]; b += buf[i+2]
            o = (y*W+x)*3; n = SS*SS
            out[o] = r//n; out[o+1] = g//n; out[o+2] = b//n
    return out

def write_png(path, pixels):
    raw = bytearray()
    stride = W*3
    for y in range(H):
        raw.append(0)
        raw += pixels[y*stride:(y+1)*stride]
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag+data) & 0xffffffff)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)

if __name__ == "__main__":
    draw()
    outdir = "/output" if os.path.isdir("/output") else "."
    path = os.path.join(outdir, "entry.png")
    write_png(path, downsample())
    print("wrote", path)
