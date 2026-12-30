"""a TrueType font of this computer, to write with"""
import os

MAC, LINUX = '/System/Library/Fonts/Supplemental/Arial', '/usr/share/fonts/truetype/'
FONTS = [(MAC + '.ttf', MAC + ' Bold.ttf'), ('C:/Windows/Fonts/arial.ttf', 'C:/Windows/Fonts/arialbd.ttf'),
         (LINUX + 'msttcorefonts/Arial.ttf', LINUX + 'msttcorefonts/Arial_Bold.ttf')] + [
    (LINUX + name + end, LINUX + name + '-Bold.ttf') for name, end in (
        ('liberation/LiberationSans', '-Regular.ttf'), ('liberation2/LiberationSans', '-Regular.ttf'), ('dejavu/DejaVuSans', '.ttf'))]


def font_file(bold):
    for files in FONTS:
        if os.path.exists(files[bold]):
            with open(files[bold], 'rb') as opened:
                return opened.read()
    raise ValueError('Text found no font on this computer')
