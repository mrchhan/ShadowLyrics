"""Shadow Creative Studio branding: burned into every ShadowLyrics video.

Removing or altering this mark breaks the ShadowLyrics licence (see LICENSE).
The renderer checks this file's fingerprint and refuses to render if it has been changed.
"""

BRAND = "SHADOWLYRICS  ·  SHADOW CREATIVE STUDIO"
WEBSITE = "www.thecreativeshadow.com"
METADATA = "Made with ShadowLyrics by Shadow Creative Studio — www.thecreativeshadow.com"
MARKER = "ShadowBrand"


def events(w: int, h: int, letterbox: int) -> str:
    """ASS style + event for the permanent mark: footer inside the cinema bar when there is one,
    otherwise a header at the top (clear of TikTok/Reels/Shorts buttons at the bottom)."""
    portrait = h > w
    size = int(h * (0.02 if portrait else 0.024))
    if letterbox:
        y, an = h - letterbox // 2, 5
    else:
        y, an = int(h * (0.045 if portrait else 0.05)), 5
    style = (f"Style: {MARKER},Montserrat,{size},&H50FFFFFF,&H50FFFFFF,&H90000000,&HA0000000,"
             f"-1,0,0,0,100,100,0,0,1,{max(1, size // 14)},0,{an},0,0,0,1")
    text = (f"Dialogue: 9,0:00:00.00,9:59:59.00,{MARKER},,0,0,0,,"
            f"{{\\an{an}\\pos({w // 2},{y})\\fsp{max(2, size // 5)}}}{BRAND}"
            f"\\N{{\\fs{int(size * 0.9)}\\fsp{max(1, size // 10)}\\b0}}{WEBSITE}")
    return style, text
