from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw

GREY, INK, CUT = (200, 210, 222), (38, 42, 48), (242, 170, 72)
VIEWS = {
    'front right': (0.6, -1, 0.6), 'back left, from below': (-0.6, 1, -0.6),
    'front': (0, -1, 0), 'front, cut through the middle': (0, -1, 0),
}
BATCH = 1 << 17  # pixels filled in one go, few enough to stay in the cache


def raster(x, y, z, width, height, cut, solid):
    """z-buffer. x, y in pixels and z towards the eye, three corners per triangle, a row each.
    the triangle seen at every pixel, -1 where there is none. cut: nothing with z above 0.
    solid: the mesh is closed, so what faces away is never seen"""
    seen = np.full(width * height, -1)
    depth = np.full(width * height, -np.inf, np.float32)

    # most tiny triangles lie between the pixels and can go at once
    left = np.maximum(np.ceil(np.minimum(np.minimum(x[0], x[1]), x[2]) - 1e-7), 0)
    right = np.minimum(np.floor(np.maximum(np.maximum(x[0], x[1]), x[2]) + 1e-7), width - 1)
    top = np.maximum(np.ceil(np.minimum(np.minimum(y[0], y[1]), y[2]) - 1e-7), 0)
    bottom = np.minimum(np.floor(np.maximum(np.maximum(y[0], y[1]), y[2]) + 1e-7), height - 1)
    area = (x[1] - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (y[1] - y[0])
    facing = -area if solid else np.abs(area)  # y goes down, so what faces the eye has a negative area
    keep = (left <= right) & (top <= bottom) & (facing > 1e-8)  # no area: seen edge on
    if cut:
        keep &= np.minimum(np.minimum(z[0], z[1]), z[2]) <= 0
    index = np.flatnonzero(keep)
    x, y, z, area = x[:, index], y[:, index], z[:, index], area[index]

    slope_x = ((z[1] - z[0]) * (y[2] - y[0]) - (z[2] - z[0]) * (y[1] - y[0])) / area
    slope_y = ((x[1] - x[0]) * (z[2] - z[0]) - (x[2] - x[0]) * (z[1] - z[0])) / area
    flat = z[0] - slope_x * x[0] - slope_y * y[0]

    # corners from top to bottom: a, b, c. neighbours then work out their shared side in the same way
    order = np.argsort(y, axis=0)
    (xa, xb, xc), (ya, yb, yc) = np.take_along_axis(x, order, 0), np.take_along_axis(y, order, 0)

    # one span for every row of every triangle
    rows = (bottom[index] - top[index]).astype(np.int64) + 1
    of = np.repeat(np.arange(len(index)), rows)
    row = np.arange(len(of)) + np.repeat(top[index].astype(np.int64) - (np.cumsum(rows) - rows), rows)
    ya, yb, yc, xa, xb, xc = ya[of], yb[of], yc[of], xa[of], xb[of], xc[of]
    with np.errstate(divide='ignore', invalid='ignore'):  # level sides, which are not used
        long = xa + np.clip((row - ya) / (yc - ya), 0, 1) * (xc - xa)
        upper = (row < yb) | (yc == yb)
        short = np.where(upper, xa + np.clip((row - ya) / (yb - ya), 0, 1) * (xb - xa),
                         xb + np.clip((row - yb) / (yc - yb), 0, 1) * (xc - xb))
    first = np.maximum(np.ceil(np.minimum(long, short) - 1e-7), 0).astype(np.int64)
    count = np.minimum(np.floor(np.maximum(long, short) + 1e-7), width - 1).astype(np.int64) - first + 1
    filled = count > 0
    of, row, first, count = of[filled], row[filled], first[filled], count[filled]

    # in single precision from here, which fills much faster
    start = (flat[of] + slope_y[of] * row + slope_x[of] * first).astype(np.float32)
    step = slope_x.astype(np.float32)[of]
    where = row * width + first
    triangle = index[of]
    end = np.cumsum(count)
    total = int(end[-1]) if len(end) else 0
    cuts = [0, *np.searchsorted(end, range(BATCH, total, BATCH)).tolist(), len(end)]
    for a, b in zip(cuts, cuts[1:]):
        n = count[a:b]
        if not len(n):
            continue
        before = end[a:b] - n - (end[a] - n[0])
        total = int(before[-1] + n[-1])
        pixel = np.arange(total) + np.repeat(where[a:b] - before, n)
        near = np.arange(total, dtype=np.float32)
        near *= np.repeat(step[a:b], n)
        near += np.repeat(start[a:b] - step[a:b] * before.astype(np.float32), n)
        who = np.repeat(triangle[a:b], n)
        if cut:
            behind = near <= 0
            pixel, near, who = pixel[behind], near[behind], who[behind]
        np.maximum.at(depth, pixel, near)
        won = np.flatnonzero(near >= depth[pixel])
        seen[pixel[won]] = who[won]
    return seen.reshape(height, width)


def closed(mesh):
    """every side of every triangle is matched by one going the other way, so no inside can be seen"""
    x, y, z = np.round(mesh.vertices * 1000).astype(np.int64).T + (1 << 20)
    _, same = np.unique(x << 42 | y << 21 | z, return_inverse=True)  # faces have corners of their own
    a, b, c = same[mesh.faces.T]
    solid = (a != b) & (b != c) & (c != a)
    a, b, c = a[solid], b[solid], c[solid]
    start, end = np.concatenate([a, b, c]), np.concatenate([b, c, a])
    return np.array_equal(np.sort(start * len(x) + end), np.sort(end * len(x) + start))


def picture(mesh, face_of, toward, size, cut=False, solid=False):
    """seen from `toward`. cut: only what lies behind the middle, orange where it goes through plastic"""
    toward = np.array(toward) / np.linalg.norm(toward)
    right = np.cross((0, 0, 1), toward)
    right /= np.linalg.norm(right)
    up = np.cross(toward, right)
    corners = mesh.vertices - mesh.bounds.mean(0)
    u, v, z = corners @ right, corners @ up, corners @ toward
    width, height = size[0] * 2, size[1] * 2  # twice as fine, and made smaller at the end
    scale = 1.1 * max(np.ptp(u) / width, np.ptp(v) / height)
    x = (u - (u.min() + u.max()) / 2) / scale + width / 2
    y = height / 2 - (v - (v.min() + v.max()) / 2) / scale
    faces = mesh.faces.T
    seen = raster(x[faces], y[faces], z[faces], width, height, cut, solid and not cut)

    # the colour and face of every triangle, and one more at the end for none, which is where -1 leads
    light = toward + right / 3
    shade = 0.45 + 0.55 * np.clip(mesh.face_normals @ light / np.linalg.norm(light), 0, 1)
    paint = np.zeros((len(shade) + 1, 4), np.uint8)
    paint[:-1, :3] = np.array(GREY) * shade[:, None]
    paint[:-1, :3][mesh.face_normals @ toward < 0] = CUT
    paint[:-1, 3] = 255
    pixels = paint.view(np.uint32).ravel()[seen]
    face = np.append(face_of, -1).astype(np.int32)[seen]
    edge = np.zeros(face.shape, bool)
    edge[:, 1:] = face[:, 1:] != face[:, :-1]
    edge[1:] |= face[1:] != face[:-1]
    pixels[edge] = np.array([*INK, 255], np.uint8).view(np.uint32)[0]
    # wholly clear or wholly solid, so already premultiplied, which saves PIL the work
    fine = Image.frombuffer('RGBa', (width, height), pixels, 'raw', 'RGBa', 0, 1)
    return fine.resize(size, Image.Resampling.BOX).convert('RGBA')


def thumb(mesh, face_of):
    return picture(mesh, face_of, VIEWS['front right'], (512, 384), solid=closed(mesh))


def sheet(mesh, face_of):
    width, height = 560, 440
    out = Image.new('RGB', (width * 2, height * 2), 'white')
    solid = closed(mesh)
    with ThreadPoolExecutor() as pool:  # made anew each time, so that it works after a fork
        views = pool.map(lambda view: picture(mesh, face_of, view[1], (width, height), 'cut' in view[0], solid), VIEWS.items())
        for index, (name, view) in enumerate(zip(VIEWS, views)):
            corner = index % 2 * width, index // 2 * height
            out.paste(view, corner, view)
            ImageDraw.Draw(out).text((corner[0] + 8, corner[1] + 6), name, INK, font_size=16)
    return out
