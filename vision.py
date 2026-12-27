"""Measurements on displayed frames. Pixel coordinates refer to the supplied crop."""
import cv2
import numpy as np

cv2.setNumThreads(2)


def detect_circle(image):
    height, width = image.shape[:2]
    scale = 600 / max(width, height)
    view = cv2.resize(image, (round(width * scale), round(height * scale)))
    low = view.min(axis=2)
    bright = (low > 145) & (view.max(axis=2) - low < 55)
    mask = np.uint8(bright) * 255
    # White circle outlines are thin. Exclude larger bright labels and roads.
    mask = cv2.subtract(mask, cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5,5), np.uint8)))
    edges = cv2.GaussianBlur(mask,(3,3),0)
    extent = min(view.shape[:2])
    proposals = cv2.HoughCircles(edges, cv2.HOUGH_GRADIENT, 1.25, 14, param1=65, param2=39,
                                  minRadius=round(extent*.08), maxRadius=round(extent*.68))
    if proposals is None:
        return None
    angles = np.linspace(0,2*np.pi,360,endpoint=False)
    cos, sin = np.cos(angles), np.sin(angles)
    best = None
    support = .51
    for x,y,r in proposals[0][:45]:
        radii = r + np.arange(-3,4).reshape(-1,1)
        xx = np.rint(x + radii*cos).astype(int)
        yy = np.rint(y + radii*sin).astype(int)
        visible = (xx>=0)&(xx<mask.shape[1])&(yy>=0)&(yy<mask.shape[0])
        hits = np.zeros_like(visible)
        hits[visible] = mask[yy[visible],xx[visible]]>0
        ring = hits.any(axis=0)
        # A short arc over text must never stand in for a full circle.
        if ring.mean() <= support or min(ring.reshape(4,90).mean(axis=1))<.20:
            continue
        support = float(ring.mean())
        best = dict(x=round(float(x)/scale), y=round(float(y)/scale), radius=round(float(r)/scale),
                    support=round(100*support))
    return best


def orange_cluster(panel):
    """BMPS 2026 M14 palette. Estimate a nameplate anchor, not individual players."""
    hsv = cv2.cvtColor(panel, cv2.COLOR_BGR2HSV)
    color = cv2.inRange(hsv, (7,145,152), (17,255,255))
    merged = cv2.morphologyEx(color, cv2.MORPH_CLOSE, np.ones((4,12),np.uint8))
    candidates = []
    for x,y,w,h,area in cv2.connectedComponentsWithStats(merged)[2][1:].tolist():
        if not (55 <= w <= 190 and 16 <= h <= 76 and area >= 820):
            continue
        if x < 6 or x+w > panel.shape[1]-6:
            continue
        # Look for a broad orange label with light lettering.
        label = panel[y:y+h, x:x+w]
        if np.count_nonzero(label.min(axis=2)>170) < 40:
            continue
        candidates.append((area,x,y,w,h))
    if not candidates:
        return None
    candidates.sort(reverse=True)
    area,x,y,w,h = candidates[0]
    if len(candidates)>1 and candidates[1][0] > area*.60:
        return None
    # Player pips sit above the text. Overlapping nameplates widen this estimate.
    base = y+h-13
    return dict(x=round(x+w/2),y=max(0,base-29),width=w)


def map_reading(frame):
    view = cv2.resize(frame, (1330,748),interpolation=cv2.INTER_AREA)
    panel = view[:,320:1010]
    circle = detect_circle(panel)
    marker = orange_cluster(panel)
    result = {"circle":circle, "marker":marker}
    if circle and marker:
        for axis in ("x","y"):
            result["d"+axis] = round((marker[axis]-circle[axis])/circle["radius"],3)
        result["radius_fraction"] = round(float(np.hypot(result["dx"],result["dy"])),3)
    return result


def status_bars(frame, bounds):
    """Count visible green bars in a four-slot BMPS HUD strip."""
    x,y,w,h = bounds
    view = cv2.resize(frame,(1330,748),interpolation=cv2.INTER_AREA)
    strip = view[y:y+h,x:x+w]
    hsv = cv2.cvtColor(strip,cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv,(36,78,105),(87,255,255))
    counts = (mask>0).mean(axis=0)
    indices = np.flatnonzero(counts>.18)
    if not len(indices):
        return None
    bands = np.split(indices,np.flatnonzero(np.diff(indices)>1)+1)
    bars = [b for b in bands if w*.055 <= len(b) <= w*.24]
    return len(bars) if 1 <= len(bars) <= 4 else None


def gameplay_reading(frame):
    # This layout has a right-hand rank table; the team in each row may change.
    view = cv2.resize(frame,(1330,748),interpolation=cv2.INTER_AREA)
    header = cv2.cvtColor(view[202:220,1115:1320],cv2.COLOR_BGR2HSV)
    if np.mean(cv2.inRange(header,(82,100,55),(105,255,255))>0) < .5:
        return []
    return [status_bars(view, (1225,232+round(i*28.45),36,18)) for i in range(16)]


def duel_reading(frame):
    """Two-team banner. Team order may swap between samples."""
    view = cv2.resize(frame, (1330,748), interpolation=cv2.INTER_AREA)
    for left in (559,749):
        band = cv2.cvtColor(view[86:109,left:left+125], cv2.COLOR_BGR2HSV)
        if np.mean(cv2.inRange(band,(75,65,55),(105,255,255))>0) < .40:
            return []
    return [status_bars(view, (left,42,67,36)) for left in (614,804)]


def measure(frame, layout):
    if layout == "map":
        return map_reading(frame)
    if layout == "duel":
        return {"bars": duel_reading(frame)}
    counts = [] if duel_reading(frame) else gameplay_reading(frame)
    return {"bars": counts if sum(n is not None for n in counts) >= 3 else []}


def measure_rgba(raw, layout):
    pixels = np.frombuffer(raw, np.uint8).reshape((748,1330,4))
    return measure(cv2.cvtColor(pixels, cv2.COLOR_RGBA2BGR), layout)


def scan():
    """Emit one JSON record per requested timestamp of a local video."""
    import argparse
    import json
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--layout", choices=("map", "table", "duel"), required=True)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--end", type=int, required=True)
    parser.add_argument("--step", type=int, default=5)
    args = parser.parse_args()
    if not args.file.is_file() or not 0 <= args.start <= args.end or args.step < 1:
        parser.error("Select a local file and valid time range in seconds.")
    video = cv2.VideoCapture(str(args.file.resolve()))
    try:
        for second in range(args.start, args.end + 1, args.step):
            if not video.set(cv2.CAP_PROP_POS_MSEC, second * 1000):
                parser.error(f"Cannot seek to {second}s")
            ok, frame = video.read()
            if not ok:
                parser.error(f"Cannot read frame at {second}s")
            print(json.dumps(dict(second=second, layout=args.layout, **measure(frame, args.layout))), flush=True)
    finally:
        video.release()


if __name__ == "__main__":
    scan()
