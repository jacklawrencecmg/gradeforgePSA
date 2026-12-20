"""Bound decompression before allocating a color frame. Originals stay untouched."""
from io import BytesIO
from PIL import Image, ImageCms, ImageOps
import cv2
import numpy as np

MAX_PIXELS=52_000_000
MAX_AXIS=16384


def decode(data):
    if not data or len(data)>30*1024*1024:
        return None
    try:
        with Image.open(BytesIO(data),formats=("JPEG","PNG","WEBP","BMP","TIFF")) as photo:
            if max(photo.size)>MAX_AXIS or photo.width*photo.height>MAX_PIXELS:
                return None
            if getattr(photo,"is_animated",False):
                return None
            profile=photo.info.get("icc_profile")
            if profile and len(profile)<=1024*1024 and photo.mode in ("RGB","CMYK"):
                try:
                    rgb=ImageCms.profileToProfile(ImageOps.exif_transpose(photo),
                        ImageCms.getOpenProfile(BytesIO(profile)),ImageCms.createProfile("sRGB"),outputMode="RGB")
                    return cv2.cvtColor(np.asarray(rgb),cv2.COLOR_RGB2BGR)
                except (ImageCms.PyCMSError, OSError, ValueError):
                    pass
        return cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)
    except (OSError,ValueError,TypeError,SyntaxError,OverflowError,cv2.error,Image.DecompressionBombError):
        return None
