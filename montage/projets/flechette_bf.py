#!/usr/bin/env python3
"""Montage « Fléchette Black Friday » (LSMX, novembre 2026).

python3 montage/projets/flechette_bf.py DOSSIER_RUSHS SORTIE.mp4

Rushs attendus dans DOSSIER_RUSHS :
  IMG_0978.MOV  lancer (60 i/s)          IMG_0980.MOV  vue fléchette (60 i/s)
  IMG_0981.MOV  plan large cible (30)    IMG_0985.MOV  face caméra (60 i/s)
FIN_JOURJ.mp4 : teaser/out/jourj/lsmx-bf-jourj.mp4 (sa fin sert de carte finale).
"""
import json, os, subprocess, sys, tempfile, wave
import cv2
import numpy as np

RUSH, OUT = sys.argv[1], sys.argv[-1]
W, H, FPS = 1080, 1920, 30
TMP = tempfile.mkdtemp(prefix="flechette_")
HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.environ.get("LSMX_FONTS", os.path.join(TMP, "fonts"))
R = lambda n: os.path.join(RUSH, n)

# ------------------------------------------------------------------ lecture image par image
class Reader:
    """Lit un rush dans l'ordre ; get(t) renvoie l'image au temps t (temps du rush)."""
    def __init__(self, path, start, dur, fps, interp=None):
        vf = "scale=1080:1920:flags=lanczos"
        if interp:
            vf += f",minterpolate=fps={interp}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1"
            fps = interp
        self.p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{start}", "-t", f"{dur}", "-i", path,
                                   "-vf", vf, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
        self.start, self.fps, self.idx, self.cur = start, fps, -1, None

    def get(self, t):
        target = max(0, int(round((t - self.start) * self.fps)))
        while self.idx < target:
            buf = self.p.stdout.read(W * H * 3)
            if len(buf) < W * H * 3:
                break
            self.cur = np.frombuffer(buf, np.uint8).reshape(H, W, 3); self.idx += 1
        return self.cur.copy()


# ------------------------------------------------------------------ outils image
def lut_curve(fn):
    x = np.arange(256) / 255.0
    return np.clip(fn(x) * 255, 0, 255).astype(np.uint8)

S = lambda x, k: 1 / (1 + np.exp(-k * (x - 0.5)))
def scurve(k):
    lo, hi = S(0, k), S(1, k)
    return lambda x: (S(x, k) - lo) / (hi - lo)

# look « film » : contraste en S, ombres bleutées, hautes lumières chaudes
CINE = [lut_curve(lambda x: scurve(6.5)(x) * 0.97 + 0.03 * (1 - x) * 1.6),   # B (ombres bleues)
        lut_curve(lambda x: scurve(6.5)(x) * 0.99 + 0.01),                     # G
        lut_curve(lambda x: scurve(6.5)(x) * 1.03 - 0.02)]                     # R (chaud)
POP = [lut_curve(lambda x: scurve(4.5)(x))] * 3                                 # look TikTok net

yy, xx = np.mgrid[0:H, 0:W]
VIG = (1 - 0.35 * (((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H / 2) / (H * 0.75)) ** 2)).clip(0.6, 1)[..., None].astype(np.float32)
VIG_SOFT = (1 - 0.3 * (((xx - W / 2) / (W * 0.8)) ** 2 + ((yy - H / 2) / (H * 0.8)) ** 2)).clip(0.6, 1)[..., None].astype(np.float32)
rng = np.random.default_rng(5)
GRAIN = [rng.normal(0, 7, (H // 2, W // 2)).astype(np.float32) for _ in range(4)]

def grade(img, look, f):
    img = cv2.merge([cv2.LUT(c, l) for c, l in zip(cv2.split(img), look)])
    if look is CINE:
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV); hsv[..., 1] = (hsv[..., 1] * 0.88).astype(np.uint8)
        img = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
        out = img.astype(np.float32) * VIG
    else:
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV); hsv[..., 1] = np.clip(hsv[..., 1] * 1.18, 0, 255).astype(np.uint8)
        img = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
        out = img.astype(np.float32) * VIG_SOFT
    return np.clip(out, 0, 255).astype(np.uint8)

def zoom(img, cx, cy, s):
    if s <= 1.0001:
        return img
    w, h = W / s, H / s
    x0 = min(max(cx - w / 2, 0), W - w); y0 = min(max(cy - h / 2, 0), H - h)
    M = np.float32([[s, 0, -x0 * s], [0, s, -y0 * s]])
    return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

def zoom_blur(img, cx, cy, s, amount, n=7):
    acc = np.zeros((H, W, 3), np.float32)
    for i in range(n):
        acc += zoom(img, cx, cy, s * (1 + amount * i / (n - 1))).astype(np.float32)
    return (acc / n).astype(np.uint8)

def shift(img, dx, dy):
    M = np.float32([[1.02, 0, dx - W * 0.01], [0, 1.02, dy - H * 0.01]])
    return cv2.warpAffine(img, M, (W, H), borderMode=cv2.BORDER_REPLICATE)

def bars(img, k):
    """bandes cinéma : k=1 fermées (150 px), k=0 ouvertes"""
    h = int(150 * k)
    if h > 0:
        img[:h] = 0; img[H - h:] = 0
    return img

ease = lambda x: 1 - (1 - min(max(x, 0), 1)) ** 3
easeIn = lambda x: min(max(x, 0), 1) ** 3

# ------------------------------------------------------------------ encodage
enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                        "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "8",
                        "-pix_fmt", "yuv420p", os.path.join(TMP, "base.mp4")], stdin=subprocess.PIPE)
frames = 0
def emit(img):
    global frames
    enc.stdin.write(np.ascontiguousarray(img).tobytes()); frames += 1
now = lambda: frames / FPS
CUES = {}   # moments clés (s, timeline finale) pour le son et les titres

# ================================================================== A1 — le lancer (vitesse réelle)
A = Reader(R("IMG_0978.MOV"), 0.45, 0.85, 59.94)
for i in range(int(0.83 * FPS)):
    t = 0.45 + i / FPS
    img = A.get(t)
    img = zoom(img, 700, 800, 1.06 + 0.04 * i / 25)                 # léger push-in
    emit(bars(grade(img, CINE, frames), 1))

# ================================================================== A2 — ralenti progressif + zoom sur la fléchette
TRACK = [(1.28, 384, 703), (1.33, 410, 703), (1.35, 470, 706), (1.367, 520, 708), (1.40, 589, 719),
         (1.434, 656, 730), (1.467, 718, 742), (1.50, 776, 757)]
def dart(t):
    ts = [p[0] for p in TRACK]
    return float(np.interp(t, ts, [p[1] for p in TRACK])), float(np.interp(t, ts, [p[2] for p in TRACK]))

A2 = Reader(R("IMG_0978.MOV"), 1.26, 0.30, 59.94, interp=240)
B = Reader(R("IMG_0980.MOV"), 2.0, 1.75, 59.94)
BI = Reader(R("IMG_0980.MOV"), 2.86, 0.24, 59.94, interp=150)

def cube(f1, f2, a):
    """Rotation 3D façon cube : f1 (vue de côté) part à gauche, f2 (vue arrière) arrive de droite."""
    D, h = 2.6 * W, W / 2
    def proj(pts):
        out = []
        for x, y, zr in pts:
            xr = x * np.cos(a) + zr * np.sin(a); zz = -x * np.sin(a) + zr * np.cos(a)
            k = D / (zz + h + D)
            out.append([W / 2 + xr * k, H / 2 + y * k])
        return np.float32(out)
    src = np.float32([[0, 0], [W, 0], [W, H], [0, H]])
    q1 = proj([(-h, -H / 2, -h), (h, -H / 2, -h), (h, H / 2, -h), (-h, H / 2, -h)])
    q2 = proj([(h, -H / 2, -h), (h, -H / 2, h), (h, H / 2, h), (h, H / 2, -h)])
    canvas = np.zeros((H, W, 3), np.float32)
    for img, q, light in ((f1, q1, np.cos(a) ** 0.6), (f2, q2, np.sin(a) ** 0.6)):
        if light < 0.02:
            continue
        M = cv2.getPerspectiveTransform(src, q)
        warped = cv2.warpPerspective(img, M, (W, H), flags=cv2.INTER_CUBIC)
        mask = cv2.warpPerspective(np.full((H, W), 255, np.uint8), M, (W, H)) > 0
        canvas[mask] = warped[mask] * (0.35 + 0.65 * light)
    # on recadre pour éviter les bords noirs au milieu de la rotation
    z = 1 + 0.32 * np.sin(2 * a)
    return zoom(np.clip(canvas, 0, 255).astype(np.uint8), W / 2, H / 2, z)

CUES["ralenti"] = now()
t_src, n2 = 1.28, int(1.25 * FPS)
side = None
for i in range(n2):                                                   # la caméra rejoint la fléchette et la suit de côté
    u = i / n2
    v = 1.0 - 0.86 * ease(u / 0.3)                                    # vitesse : 1x → 0,14x
    t_src += v / FPS
    img = A2.get(t_src)
    cx, cy = dart(t_src)
    s = 1.0 + 0.95 * ease(u / 0.8)                                    # zoom modéré (qualité)
    side = zoom(img, cx + 0.05 * W / s, cy, s)
    emit(bars(grade(side, CINE, frames), 1))
CUES["orbite"] = now()
NORB = int(0.6 * FPS); tb = 2.05; prev = None
for i in range(NORB):                                                 # rotation jusqu'à se retrouver derrière la fléchette
    u = (i + 1) / NORB
    a = (np.pi / 2) * (0.5 - 0.5 * np.cos(np.pi * u))                 # accélère puis freine
    t_src += 0.14 / FPS
    img = A2.get(t_src); cx, cy = dart(t_src)
    f1 = zoom(img, cx + 0.05 * W / 1.95, cy, 1.95 + 0.4 * u)
    f2 = zoom(B.get(tb), W / 2, H / 2, 1.25 - 0.25 * u)
    out = cube(f1, f2, a)
    if prev is not None:                                              # flou de mouvement
        out = cv2.addWeighted(out, 0.6, prev, 0.4, 0)
    prev = out
    emit(bars(grade(out, CINE, frames), 1)); tb += 0.6 / FPS
CUES["whip"] = now()

# ================================================================== B — vue de la fléchette
t = tb; i = 0
while t < 2.88:                                                       # approche, accélérée 1,25x
    img = B.get(t)
    emit(bars(grade(img, CINE, frames), 1)); t += 1.25 / FPS; i += 1
CUES["ralenti_impact"] = now()
t = 2.88
while t < 3.06:                                                       # ralenti à l'impact (0,4x)
    emit(bars(grade(BI.get(t), CINE, frames), 1)); t += 0.4 / FPS
CUES["impact"] = now()
SH = [(10, -6), (-7, 5), (4, -3), (-2, 1)]
t = 3.06; i = 0; last = None
while t < 3.50:                                                       # tenue + micro-secousse
    img = B.get(t)
    if i < len(SH):
        img = shift(img, *SH[i])
    last = img; emit(bars(grade(img, CINE, frames), 1)); t += 1 / FPS; i += 1
for i in range(8):                                                    # image figée
    emit(bars(grade(last, CINE, frames), 1))

# ================================================================== C — plan large (contrechamp)
C = Reader(R("IMG_0981.MOV"), 0.6, 0.4, 29.97)
CUES["large"] = now()
t = 0.62; i = 0
while t < 0.97:
    img = zoom(C.get(t), 520, 760, 1.25 + 0.05 * i / 15)
    emit(bars(grade(img, CINE, frames), 1)); t += 0.7 / FPS; i += 1

# ================================================================== D — face caméra (jump cuts + punch-in)
D = Reader(R("IMG_0985.MOV"), 0.40, 6.4, 59.94)
KEEP = [(0.40, 1.89), (2.02, 3.09), (3.34, 4.71), (4.80, 5.47), (5.66, 6.72)]
PUNCH = [1.0, 1.09, 1.0, 1.13, 1.04]
CUES["face"] = now(); DMAP = []
for k, (a, b) in enumerate(KEEP):
    DMAP.append((a, b, now()))
    t = a; i = 0
    while t < b:
        img = D.get(t)
        img = zoom(img, 560, 760, PUNCH[k])
        img = grade(img, POP, frames)
        if k == 0:                                                    # ouverture des bandes cinéma
            img = bars(img, 1 - ease(i / 10))
        emit(img); t += 1 / FPS; i += 1

def dtime(t_src):
    for a, b, o in DMAP:
        if a - 0.01 <= t_src <= b + 0.01:
            return o + (t_src - a)
    return None

CUES["fin"] = now()
for i in range(10):                                                   # tenue finale 0,33 s
    emit(img)
TOTAL = now()
enc.stdin.close(); enc.wait()

# ================================================================== titres + sous-titres (ASS)
WORDS = json.load(open(os.path.join(TMP, "mots.json"))) if os.path.exists(os.path.join(TMP, "mots.json")) else None
SUBS = [  # (début, fin) dans le rush face caméra, texte affiché (corrigé)
    [(0.94, 1.56, "ATTENDS"), (1.56, 1.80, "QUOI ?")],
    [(2.10, 2.22, "T'AS"), (2.22, 2.38, "TOUJOURS"), (2.38, 2.54, "PAS"), (2.54, 2.78, "COMPRIS"), (2.78, 3.0, "LÀ ?")],
    [(3.42, 3.60, "Y'A"), (3.60, 4.16, "-20 %"), (4.16, 4.34, "SUR"), (4.34, 4.42, "LE"), (4.42, 4.70, "SITE !")],
    [(4.88, 5.04, "QU'EST-CE"), (5.04, 5.40, "T'ATTENDS ?")],
    [(5.74, 5.82, "VA"), (5.82, 5.98, "FAIRE"), (5.98, 6.12, "TON"), (6.12, 6.60, "PANIER !")],
]
def ts(t):
    t = max(0, t); h, r = divmod(t, 3600); m, s = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"

YEL, RED = "&H00D6FF&", "&H1B00E3&"
ev = []
for phrase in SUBS:
    groups = [phrase[:3], phrase[3:]] if len(phrase) > 3 else [phrase]
    for g in groups:
        for j, (a, b, w) in enumerate(g):
            s0 = dtime(a); s1 = dtime(g[j + 1][0]) if j + 1 < len(g) else dtime(min(b, 6.7))
            if s0 is None or s1 is None:
                continue
            txt = " ".join((r"{\c" + YEL + r"\fscx115\fscy115}" + x[2] + r"{\c&HFFFFFF&\fscx100\fscy100}") if k == j else x[2]
                           for k, x in enumerate(g))
            pop = r"{\fscx80\fscy80\t(0,90,\fscx100\fscy100)}" if j == 0 else ""
            ev.append((s0, max(s1, s0 + 0.1), "Cap", pop + txt))

F0, F1 = CUES["face"], CUES["fin"]
t20 = dtime(3.60); tsite = dtime(4.42); tpan = dtime(6.12)
slam = r"{\fscx250\fscy250\alpha&HFF&\t(0,60,\alpha&H00&)\t(0,200,\fscx100\fscy100)}"
ev += [
    (F0 + 0.15, F1, "BF", slam + r"BLACK {\c" + RED + r"}FRIDAY"),
    (t20, F1, "Badge", r"{\frz4}" + slam + "-20 %"),
    (tsite, F1, "Site", r"{\fscx60\fscy60\t(0,160,\fscx100\fscy100)}lsmx-pieces.com"),
]
head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Anton,128,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,1,0,1,9,5,2,80,140,560,1
Style: BF,Anton,160,&H00FFFFFF,&H00FFFFFF,&H00050505,&H00050505,0,0,0,0,100,100,2,0,3,22,0,8,80,140,300,1
Style: Badge,Anton,250,&H00FFFFFF,&H00FFFFFF,{RED},&H00000000,0,0,0,0,100,100,0,0,3,30,0,8,80,140,520,1
Style: Site,Inter Black,62,&H00FFFFFF,&H00FFFFFF,{RED},&H00000000,0,0,0,0,100,100,0,0,3,20,0,8,80,140,900,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
ass = os.path.join(TMP, "titres.ass")
open(ass, "w").write(head + "\n".join(f"Dialogue: 0,{ts(a)},{ts(b)},{s},,0,0,0,,{x}" for a, b, s, x in ev) + "\n")

# ================================================================== son (100 % généré + voix)
SR = 48000
N = int((TOTAL + 0.1) * SR)
L = np.zeros(N); Rr = np.zeros(N)
nz = np.random.default_rng(9)
def tt(d): return np.arange(int(d * SR)) / SR
def put(sig, t0, g=1.0, pan=0.0):
    i = int(t0 * SR)
    if i >= N or i < 0: return
    j = min(N, i + len(sig)); s = sig[:j - i] * g
    L[i:j] += s * (1 - max(0, pan)); Rr[i:j] += s * (1 + min(0, pan))
def onepole(x, a):
    y = np.empty_like(x); acc = 0.0; a = np.broadcast_to(a, x.shape)
    for k in range(len(x)): acc += a[k] * (x[k] - acc); y[k] = acc
    return y
def whoosh(d, up=True, bright=0.45):
    t = tt(d); k = t / d; a = 0.01 + bright * (k if up else 1 - k) ** 2
    return onepole(nz.standard_normal(len(t)), a) * np.sin(np.pi * k) ** 1.4 * 2.4
def drone(d, f=55):
    t = tt(d)
    x = sum(np.sin(2 * np.pi * f * m * t + m) / m for m in (1, 2, 3, 4.01))
    return x * np.minimum(1, t / 0.4) * np.minimum(1, (d - t) / 0.3) * 0.25
def thunk(d=0.9):  # fléchette qui se plante : clic sec + corps sourd, propre
    t = tt(d)
    click = nz.standard_normal(len(t)) * np.exp(-t * 900) * 0.8
    body = np.sin(2 * np.pi * (95 + 160 * np.exp(-t * 60)) * t) * np.exp(-t * 14)
    tone = np.sin(2 * np.pi * 410 * t) * np.exp(-t * 30) * 0.25
    return np.tanh(1.6 * (click + body + tone))
def boom(d=1.4):
    t = tt(d); f = 36 + 150 * np.exp(-t * 18)
    b = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 2.4)
    return np.tanh(2 * (b + 0.6 * onepole(nz.standard_normal(len(t)), 0.3) * np.exp(-t * 14)))
def heartbeat(t0, n, gap):
    for k in range(n):
        for o, g in ((0, 1), (0.16, 0.6)):
            t = tt(0.25); put(np.sin(2 * np.pi * 52 * t) * np.exp(-t * 18), t0 + k * gap + o, 0.6 * g)

put(drone(CUES["impact"] + 0.4), 0.0, 0.5)                             # nappe grave, tension
put(whoosh(0.5, bright=0.25), CUES["ralenti"] - 0.1, 0.5)              # départ de la fléchette
heartbeat(CUES["ralenti"] + 0.15, 2, 0.55)                             # ralenti : battements
put(whoosh(0.7, up=True, bright=0.6), CUES["orbite"] - 0.1, 0.8)        # rotation autour de la fléchette
put(whoosh(0.7, up=True, bright=0.35), CUES["whip"] + 0.05, 0.55, pan=0.2)  # vol vers la cible
put(thunk(), CUES["impact"], 1.0)                                      # impact propre
put(thunk() * 0.35, CUES["large"] + 0.02, 0.6)                         # écho sur le plan large
put(whoosh(0.35, up=False), CUES["face"] - 0.05, 0.5)
put(boom(), CUES["face"] + 0.15, 0.7)                                  # BLACK FRIDAY
put(boom(1.0), t20, 0.8)                                               # -20 %

# voix : nettoyée, puis recollée sur les jump cuts
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", R("IMG_0985.MOV"), "-af",
                      "highpass=f=90,afftdn=nf=-30,acompressor=threshold=-24dB:ratio=3:attack=5:release=120,volume=12dB",
                      "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"], capture_output=True).stdout
voice = np.frombuffer(raw, np.int16) / 32768.0
for a, b, o in DMAP:
    seg = voice[int(a * SR):int(b * SR)].copy()
    fd = int(0.01 * SR); seg[:fd] *= np.linspace(0, 1, fd); seg[-fd:] *= np.linspace(1, 0, fd)
    put(seg, o, 1.0)

mix = np.stack([L, Rr], 1); mix /= (np.abs(mix).max() + 1e-9) / 0.9
wav = os.path.join(TMP, "son.wav")
with wave.open(wav, "w") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix * 32767).astype(np.int16).tobytes())

# ================================================================== assemblage final
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", os.path.join(TMP, "base.mp4"), "-i", wav,
                "-filter_complex", f"[0:v]ass='{ass}':fontsdir='{FONTS}'[v];[1:a]loudnorm=I=-14:TP=-1.5[a]",
                "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "slow", "-crf", "13", "-tune", "film", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", "-shortest", OUT], check=True)
json.dump({k: round(v, 3) for k, v in CUES.items()} | {"total": round(TOTAL, 2)}, open(OUT + ".cues.json", "w"), indent=1)
print("OK", OUT, f"{TOTAL:.2f} s", CUES)
