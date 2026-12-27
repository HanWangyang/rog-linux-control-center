# SPDX-License-Identifier: GPL-3.0-only
"""Local, per-account icon. Only the GTK picker supplies a filename.

Keep the installed launcher and artwork intact. The theme entry points to
a private PNG with a new name on each change, so the panel can drop its
old image. The resident process only checks a small file, never loads GTK
or an image decoder.
"""
import base64
from hashlib import sha256
import io
import os
from pathlib import Path
import stat
import tempfile

NAME = 'local.rog.Lighting'
LIMIT = 4 * 1024 * 1024
SIZE = 256


class Conflict(Exception):
    pass


def _read(path, limit):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), 'rb') as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
            raise ValueError('Invalid icon')
        data = f.read(limit + 1)
        if len(data) != info.st_size:
            raise ValueError('Image changed')
        return data


def tray_filename(data):
    """GNOME caches file icons by path, even when a package replaces the SVG."""
    return 'tray-' + sha256(data).hexdigest()[:16] + '.svg'


class Choice:
    def __init__(self, data_home):
        data = Path(data_home)
        if not data.is_absolute():
            raise ValueError('Expected an absolute data directory')
        self.icons = data / 'icons'
        self.applications = data / 'applications'
        self.theme = self.icons / 'hicolor'
        self.entry = self.theme / 'scalable/apps' / (NAME + '.png')
        self.folder = data / 'rog-linux-control-center' / 'icons'

    def _owned(self):
        # Never replace a manually installed theme file or follow a foreign
        # symlink. Check both the exact target directory and the PNG digest.
        try:
            info = self.entry.lstat()
        except FileNotFoundError:
            return None, None
        if not stat.S_ISLNK(info.st_mode) or info.st_uid != os.getuid():
            raise Conflict
        target = self.entry.readlink()
        # Older versions prefixed some personal PNGs. Keep their paths intact.
        digest = target.stem.removeprefix('lid-')
        if target.parent != self.folder or len(digest) != 64 or target.suffix != '.png':
            raise Conflict
        try:
            data = _read(target, 320 * 1024)
        except (OSError, ValueError):
            raise Conflict from None
        if not data.startswith(b'\x89PNG\r\n\x1a\n') or sha256(data).hexdigest() != digest:
            raise Conflict
        return target, data

    def current(self):
        try:
            return self._owned()
        except (OSError, Conflict):
            return None, None

    def selection(self):
        path, data = self.current()
        if path is None:
            return dict(icon='', kind='default')
        return dict(icon='data:image/png;base64,' + base64.b64encode(data).decode('ascii'),
                    kind='custom')

    def apply(self, png):
        old, previous = self._owned()
        target = self.folder / (sha256(png).hexdigest() + '.png') if png is not None else None
        if target == old and png == previous:
            return
        if png is None:
            self.entry.unlink()
        else:
            if any(os.path.lexists(self.entry.with_suffix(ext)) for ext in ('.svg', '.xpm')):
                raise Conflict
            self.entry.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
            self.folder.mkdir(parents=True, mode=0o700, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=self.folder) as staging:
                tmp = Path(staging) / 'icon.png'
                tmp.write_bytes(png)
                tmp.chmod(0o600)
                try:
                    os.link(tmp, target)
                    created = True
                except FileExistsError:
                    created = False
                    if _read(target, 320 * 1024) != png:
                        raise Conflict
                try:
                    if old is None:
                        self.entry.symlink_to(target)
                    else:
                        link = Path(staging) / 'pending'
                        link.symlink_to(target)
                        if self._owned()[0] != old:
                            raise Conflict
                        os.replace(link, self.entry)
                except Exception:
                    if created:
                        target.unlink(missing_ok=True)
                    raise
        if old:
            old.unlink(missing_ok=True)
        # GNOME Shell checks hicolor in response to GAppInfoMonitor, not
        # changes to the PNG. Keep Icon= named so running and pinned copies
        # both reload, without shadowing the installed .desktop launcher.
        previous = int(self.theme.stat().st_mtime)
        os.utime(self.theme, None)
        if previous == int(self.theme.stat().st_mtime):
            # St compares whole seconds. Retry this stamp before Shell's
            # deferred rescan, without blocking GTK or dating files ahead.
            from gi.repository import GLib
            GLib.timeout_add(1050, self._retry_stamp, previous)
        try:
            self.applications.mkdir(mode=0o700, exist_ok=True)
            if stat.S_ISDIR(self.applications.lstat().st_mode):
                os.utime(self.applications, None, follow_symlinks=False)
        except OSError:
            # A read-only app directory must not break the saved choice.
            pass

    def _retry_stamp(self, previous):
        try:
            if int(self.theme.stat().st_mtime) == previous:
                os.utime(self.theme, None)
        except OSError:
            pass
        return False


def raster(path):
    """Return one square PNG with no source metadata or external resources."""
    from PIL import Image, ImageOps
    raw = _read(path, LIMIT)
    if path.suffix.lower() == '.svg':
        # A stream without a base URI cannot resolve neighbouring files.
        # Only use the SVG loader. Reject embedded images, filters and links.
        import gi
        gi.require_version('GdkPixbuf', '2.0')
        from gi.repository import GdkPixbuf, Gio, GLib
        from xml.etree import ElementTree
        if b'<!doctype' in raw.lower() or b'\0' in raw:
            raise ValueError
        try:
            root = ElementTree.fromstring(raw)
            if root.tag != '{http://www.w3.org/2000/svg}svg':
                raise ValueError
            for node in root.iter():
                if node.tag.split('}')[-1] in ('image','script','foreignObject','filter','use'):
                    raise ValueError
            stream = Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(raw))
            pix = GdkPixbuf.Pixbuf.new_from_stream_at_scale(stream, SIZE, SIZE, True, None)
        except (ElementTree.ParseError, GLib.Error, LookupError) as err:
            raise ValueError from err
        image = Image.frombytes('RGBA' if pix.get_has_alpha() else 'RGB',
                                (pix.get_width(), pix.get_height()), pix.get_pixels(),
                                'raw', 'RGBA' if pix.get_has_alpha() else 'RGB', pix.get_rowstride())
    else:
        try:
            with Image.open(io.BytesIO(raw), formats=['PNG','JPEG']) as src:
                if max(src.size) > 4096 or getattr(src, 'is_animated', False):
                    raise ValueError
                image = ImageOps.exif_transpose(src).convert('RGBA')
        except (Image.DecompressionBombError, SyntaxError, OSError) as err:
            raise ValueError from err
    if image.mode != 'RGBA':
        image = image.convert('RGBA')
    if not image.getbbox():
        raise ValueError
    image = ImageOps.contain(image, (SIZE, SIZE), Image.Resampling.LANCZOS)
    canvas = Image.new('RGBA', (SIZE, SIZE))
    canvas.paste(image, ((SIZE-image.width)//2, (SIZE-image.height)//2))
    output = io.BytesIO()
    canvas.save(output, format='PNG')
    return output.getvalue()
