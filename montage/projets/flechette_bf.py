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

# ================================================================== A — le lancer, vitesse réelle
TRACK = [(1.28, 384, 703), (1.33, 410, 703), (1.35, 470, 706), (1.367, 520, 708), (1.40, 589, 719),
         (1.434, 656, 730), (1.467, 718, 742), (1.50, 776, 757)]
def dart(t):
    ts = [p[0] for p in TRACK]
    return float(np.interp(t, ts, [p[1] for p in TRACK])), float(np.interp(t, ts, [p[2] for p in TRACK]))

A = Reader(R("IMG_0978.MOV"), 0.15, 1.2, 59.94)
AZ = Reader(R("IMG_0978.MOV"), 1.20, 0.34, 59.94, interp=120)
t = 0.15
while t < 1.22:                                                       # préparation + lancer, vitesse réelle
    img = zoom(A.get(t), 700, 800, 1.04 + 0.05 * (t - 0.15) / 1.07)
    emit(bars(grade(img, CINE, frames), 1)); t += 1 / FPS
CUES["lacher"] = now()
# zoom qui rattrape la fléchette (léger ralenti 0,5x seulement pendant le zoom)
t, n = 1.22, int(0.56 * FPS)
for i in range(n):
    u = (i + 1) / n
    t += 0.5 / FPS
    cx, cy = dart(t)
    k = 0.5 - 0.5 * np.cos(np.pi * u)                                 # démarre et s'arrête en douceur
    s_ = 1.09 + 1.35 * k
    fx = 700 + (cx + 0.08 * W / s_ - 700) * min(1, 1.6 * k)           # le cadre glisse vers la fléchette
    fy = 800 + (cy - 800) * min(1, 1.6 * k)
    emit(bars(grade(zoom(AZ.get(t), fx, fy, s_), CINE, frames), 1))

# ================================================================== coupe nette → vue de la fléchette (vitesse réelle)
B = Reader(R("IMG_0980.MOV"), 1.65, 1.95, 59.94)
tb = 1.95
CUES["pov"] = now()
while tb < 3.04:                                                      # vitesse réelle jusqu'à l'impact
    emit(bars(grade(B.get(tb), CINE, frames), 1)); tb += 1 / FPS
CUES["impact"] = now()
KICK = [1.045, 1.03, 1.017, 1.007]; SH = [(9, -6), (-6, 4), (3, -2), (-1, 1)]
i = 0
while tb < 3.55:                                                      # impact : petit coup de caméra, puis tenue
    img = B.get(tb)
    if i < 4:
        img = shift(zoom(img, W / 2, H * 0.45, KICK[i]), *SH[i])
    emit(bars(grade(img, CINE, frames), 1)); tb += 1 / FPS; i += 1

# ================================================================== contrechamp large (coupe sèche)
C = Reader(R("IMG_0981.MOV"), 0.6, 0.45, 29.97)
CUES["large"] = now()
t = 0.62; i = 0; lastC = None
while t < 0.95:
    lastC = zoom(C.get(t), 520, 760, 1.22 + 0.06 * i / 10)
    emit(bars(grade(lastC, CINE, frames), 1)); t += 1 / FPS; i += 1

# ================================================================== whip pan → face caméra
D = Reader(R("IMG_0985.MOV"), 0.40, 6.4, 59.94)
first = zoom(D.get(0.40), 560, 760, 1.0)
CUES["whip_face"] = now()
for i in range(5):
    k = ease((i + 1) / 5); off = int(W * k)
    canvas = np.zeros_like(first)
    canvas[:, :W - off] = lastC[:, off:]; canvas[:, W - off:] = first[:, :off]
    ksz = int(10 + 160 * np.sin(np.pi * (i + 0.5) / 5))
    canvas = cv2.blur(canvas, (ksz, 1))
    look = POP if k > 0.5 else CINE
    emit(bars(grade(canvas, look, frames), 1))

# ================================================================== D — face caméra (jump cuts + punch-in)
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
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Anton,128,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,1,0,1,9,5,2,80,140,560,1
Style: BF,Anton,135,&H00FFFFFF,&H00FFFFFF,&H00050505,&H00050505,0,0,0,0,100,100,2,0,3,22,0,8,80,140,300,1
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

def impact_pro(d=1.4):
    """Fléchette qui se plante, version cinéma : clic + « tchock » boisé + sub qui descend + petite réverb."""
    t = tt(d); n = len(t)
    click = nz.standard_normal(n) * np.exp(-t * 2500)
    hp = nz.standard_normal(n); hp = hp - onepole(hp, 0.35)
    thock = onepole(hp, 0.6) * np.exp(-t * 70) * 1.3
    body = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * k) for f, a, k in ((182, 0.9, 26), (265, 0.6, 34), (431, 0.35, 48), (870, 0.18, 70)))
    sub = np.sin(2 * np.pi * np.cumsum(42 + 38 * np.exp(-t * 14)) / SR) * np.exp(-t * 6) * 1.1
    dry = 0.7 * click + thock + body + sub
    ir = onepole(nz.standard_normal(int(0.7 * SR)), 0.25) * np.exp(-tt(0.7) * 7)
    wet = np.convolve(dry[: int(0.25 * SR)], ir)[:n] * 0.012
    x = dry + np.pad(wet, (0, max(0, n - len(wet))))[:n]
    return np.tanh(1.3 * x / np.abs(x).max())
def gros_boom(d=1.8):
    """Boom grave très tendance (style « vine boom ») : attaque sèche + basse qui descend + saturation."""
    t = tt(d)
    f = 48 + 95 * np.exp(-t * 22)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 2.6)
    harm = np.sin(2 * np.pi * 2 * np.cumsum(f) / SR) * np.exp(-t * 6) * 0.35
    knock = onepole(nz.standard_normal(len(t)), 0.25) * np.exp(-t * 55) * 0.9
    x = np.tanh(2.4 * (body + harm + knock))
    return x * np.minimum(1, t / 0.002)
def riser_inverse(d=0.7):
    t = tt(d); k = t / d
    x = onepole(nz.standard_normal(len(t)), 0.03 + 0.6 * k ** 2) * k ** 3 * 2.2
    x[-int(0.02 * SR):] *= np.linspace(1, 0, int(0.02 * SR))
    return x

dr = drone(CUES["impact"] - 0.08)
put(dr, 0.0, 0.32)                                                     # nappe grave (coupée juste avant l'impact)
put(whoosh(0.35, bright=0.3), CUES["lacher"] - 0.12, 0.55)             # bras qui lance
put(whoosh(0.9, up=True, bright=0.5), CUES["pov"] - 0.05, 0.7)     # vol vers la cible
put(whoosh(0.5, up=True, bright=0.55), CUES["pov"] - 0.25, 0.6)       # ruée vers la cible
put(riser_inverse(0.7), CUES["impact"] - 0.7, 0.55)                    # aspiration juste avant
put(gros_boom(), CUES["impact"], 1.0)                                  # impact : boom grave façon meme
put(gros_boom(1.0) * 0.25, CUES["large"], 0.5)                          # rappel sur le contrechamp
put(whoosh(0.3, up=False, bright=0.6), CUES["whip_face"] - 0.05, 0.75) # whip pan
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
