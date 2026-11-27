"""Download the recorded sound effects from Mixkit (free to use under the Mixkit Sound Effects Free License).

Run once:  python get_sounds.py
"""
import urllib.request
from pathlib import Path

FOLDER = Path(__file__).resolve().parent / "web" / "sounds"
SOUNDS = {  # our name: Mixkit sound number
    "power-up": 2602,         # Electronics power up
    "cinematic-sweep": 2635,  # Futuristic cinematic sweep
    "wake-sweep": 3114,       # Fast sci fi transition sweep
    "zoom-in": 2618,          # User interface zoom in
    "zoom-out": 2619,         # UI zoom out
    "transition": 3120,       # Technology transition slide
    "calculations": 3122,     # Technology computer calculations
    "alert": 3121,            # Technology alert transition
    "reject": 896,            # Sci-Fi reject notification
    "click": 2577,            # Interface device click
    # more to choose from in the Sounds pop-up
    "tech-bleep": 2521,
    "bleep-confirm": 2520,
    "cyber-yes": 3116,
    "system-loading": 2529,
    "interface-expand": 913,
    "interface-zoom": 890,
    "space-intro": 2523,
    "air-swoosh": 167,
    "stomp-impact": 3057,
    "transition-sweep": 2634,
    "metal-sweep": 2636,
    "scifi-swell": 2669,
    "machine-on": 3180,
}

FOLDER.mkdir(parents=True, exist_ok=True)
for name, number in SOUNDS.items():
    url = f"https://assets.mixkit.co/active_storage/sfx/{number}/{number}-preview.mp3"
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 - fixed https address
        data = response.read(2_000_000)
    if not (data[:3] == b"ID3" or data[:1] == b"\xff"):
        raise SystemExit(f"{name}: that wasn't a sound file, stopping")
    (FOLDER / f"{name}.mp3").write_bytes(data)
    print(f"{name}.mp3  {len(data) // 1024} KB")
print("All sounds saved. Close and reopen the JARVIS window to hear them.")
