import numpy as np
from PIL import Image, ImageDraw

GREY, INK, CUT = (200, 210, 222), (38, 42, 48), (242, 170, 72)
VIEWS = {
    'front right': (0.6, -1, 0.6), 'back left, from below': (-0.6, 1, -0.6),
    'front': (0, -1, 0), 'front, cut through the middle': (0, -1, 0),
}


def picture(mesh, face_of, toward, size, cut=False):
    """seen from `toward`. cut: only what lies behind the middle, orange where it goes through plastic"""
    toward = np.array(toward) / np.linalg.norm(toward)
    right = np.cross((0, 0, 1), toward)
    right /= np.linalg.norm(right)
    up = np.cross(toward, right)
    middle, reach = mesh.bounds.mean(0), np.ptp(mesh.bounds, 0).max() * 2
    flat = (mesh.vertices - middle) @ np.array([right, up]).T
    width, height = size[0] * 2, size[1] * 2  # twice as fine, and made smaller at the end
    scale = 1.1 * max(np.ptp(flat[:, 0]) / width, np.ptp(flat[:, 1]) / height)
    x, y = np.meshgrid(np.arange(width) - width / 2, height / 2 - np.arange(height))
    x, y = x * scale + (flat[:, 0].min() + flat[:, 0].max()) / 2, y * scale + (flat[:, 1].min() + flat[:, 1].max()) / 2
    start = middle + x.reshape(-1, 1) * right + y.reshape(-1, 1) * up + toward * (0 if cut else reach)
    hit = mesh.ray.intersects_first(start, np.tile(-toward, (len(start), 1)))

    normal = mesh.face_normals[hit]
    light = toward + right / 3
    shade = 0.45 + 0.55 * np.clip(normal @ light / np.linalg.norm(light), 0, 1)
    colour = np.array(GREY) * shade[:, None]
    colour[normal @ toward < 0] = CUT
    face = np.where(hit < 0, -1, face_of[hit]).reshape(height, width)
    edge = np.zeros_like(face, bool)
    edge[:, 1:] |= face[:, 1:] != face[:, :-1]
    edge[1:] |= face[1:] != face[:-1]
    colour[edge.ravel()] = INK
    seen = np.where((hit >= 0) | edge.ravel(), 255, 0)
    pixels = np.column_stack([colour, seen]).reshape(height, width, 4).astype('uint8')
    return Image.fromarray(pixels).resize(size, Image.Resampling.BOX)


def thumb(mesh, face_of):
    return picture(mesh, face_of, VIEWS['front right'], (512, 384))


def sheet(mesh, face_of):
    width, height = 560, 440
    out = Image.new('RGB', (width * 2, height * 2), 'white')
    for index, (name, toward) in enumerate(VIEWS.items()):
        view = picture(mesh, face_of, toward, (width, height), cut='cut' in name)
        corner = index % 2 * width, index // 2 * height
        out.paste(view, corner, view)
        ImageDraw.Draw(out).text((corner[0] + 8, corner[1] + 6), name, INK, font_size=16)
    return out
