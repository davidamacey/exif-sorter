"""EXIF Sorter - Organize photos and videos by EXIF creation date."""

from importlib.metadata import version

from .sorter import MediaFileSorter

__version__ = version("exif-sorter")

__all__ = ["MediaFileSorter", "__version__"]
