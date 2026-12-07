"""Generate a narrated demo video for Mum's Stylist.

Pipeline:
1. Uses ILMU vision (ilmu-vision-v1.3) on sampled video frames to verify/draft
   the narration script (frames must already exist under scripts/vo_frames/).
2. Synthesizes the narration with ILMU TTS (ilmu-tts-v2.1) per timed segment.
3. Mixes the narration over the original video audio and writes the final MP4.

Usage:
  python scripts/make_voiceover.py [input_video] [output_video]

Environment: reads ILMU_API_KEY / ILMU_BASE_URL from server/.env or the process
environment. Default voice: voice_1 (female). TTS is billed per input character.
"""

import base64
import json
import os
import subprocess
import sys
import wave
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
FRAMES_DIR = ROOT / "scripts" / "vo_frames"
SEGMENTS_FILE = ROOT / "scripts" / "vo_segments.json"
DEFAULT_VIDEO = r"d:\Videos\屏幕录制\jom-bina.mp4"
DEFAULT_OUTPUT = str(ROOT / "scripts" / "output" / "jom-bina-narrated.mp4")

# Narration segments timed to the 2:08 demo video (start, end, text).
SEGMENTS = [
    (0, 8, "Meet Mum's Stylist — your private wardrobe and outfit matcher, built to help mums shop with intention."),
    (8, 20, "Start by signing in, or use the shared demo account to explore right away. Every wardrobe is private to its owner."),
    (20, 32, "Add pieces you already own — clothes, hijabs, shoes, bags, hats, and bracelets — each photo is tagged with colour, pattern, occasion, and formality."),
    (32, 44, "When a new outfit catches your eye while shopping, upload the photo here. Select the garment type, and crop the item to give the stylist a clean look."),
    (44, 56, "Optionally, pick the wardrobe pieces you want to check against, so the analysis focuses on what you would actually wear it with."),
    (56, 68, "Mum's Stylist sends the photos to ILMU's vision model, which studies colour harmony, occasion fit, and how the new piece coordinates with your own wardrobe."),
    (68, 84, "Then it answers with a match score out of one hundred, a verdict you can trust, clear reasons, and simple suggestions to complete the look."),
    (84, 100, "The mannequin view puts the whole outfit together — shopping photos and wardrobe pieces, with backgrounds removed, so you see the look before you buy."),
    (100, 112, "Every check is saved as a look, so you can revisit outfits and compare decisions over time."),
    (112, 128, "Built with Vue, Flask, and SQLite, powered by ILMU vision. Mum's Stylist — buy better, wear smarter. Jom bina!"),
]

VISION_MODEL = "ilmu-vision-v1.3"
TTS_MODEL = "ilmu-tts-v2.1"
VOICE = "voice_1"
SPEECH_RATE = 48000


def load_env():
    env = dict(os.environ)
    env_path = ROOT / "server" / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                env.setdefault(key.strip(), value.strip())
    return env


def ilmu_chat(env, messages, max_tokens=1200):
    resp = requests.post(
        f"{env['ILMU_BASE_URL']}/chat/completions",
        headers={"Authorization": f"Bearer {env['ILMU_API_KEY']}"},
        json={"model": VISION_MODEL, "messages": messages, "max_tokens": max_tokens},
        timeout=180,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def tts(env, text, out_path, voice=VOICE, speed=1.0):
    resp = requests.post(
        f"{env['ILMU_BASE_URL']}/audio/speech",
        headers={"Authorization": f"Bearer {env['ILMU_API_KEY']}"},
        json={
            "model": TTS_MODEL,
            "input": text,
            "voice": voice,
            "language": "en",
            "speed": speed,
            "response_format": "wav",
            "sample_rate": SPEECH_RATE,
        },
        timeout=300,
    )
    resp.raise_for_status()
    Path(out_path).write_bytes(resp.content)
    return len(resp.content)


def wav_duration(path):
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def ensure_frames(video, interval=10):
    if any(FRAMES_DIR.glob("frame_*.jpg")):
        return sorted(FRAMES_DIR.glob("frame_*.jpg"))
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-i", video,
            "-vf", f"fps=1/{interval},scale=900:-1", "-q:v", "5",
            str(FRAMES_DIR / "frame_%02d.jpg"),
        ],
        check=True,
    )
    return sorted(FRAMES_DIR.glob("frame_*.jpg"))


def verify_script_with_vision(env, frames):
    """Ask ILMU vision to sanity-check the narration against the demo frames."""
    prompt = (
        "You are reviewing narration for a demo video of 'Mum's Stylist', a wardrobe "
        "and outfit matching app (Vue frontend, Flask backend, ILMU vision). The frames "
        "below are sampled every ~10 seconds from the 128-second video. The narration is:\n\n"
        + "\n".join(f"[{s}-{e}s] {t}" for s, e, t in SEGMENTS)
        + "\n\nCheck each segment against the frames: does the narration match what is on "
        "screen at that time? Reply ONLY with a JSON object: "
        '{"ok": true/false, "issues": ["..."]}. If everything fits, {"ok": true, "issues": []}.'
    )
    content = [
        {"type": "text", "text": prompt},
        *[{"type": "image_url", "image_url": {"url": uri}} for uri in frames],
    ]
    out = ilmu_chat(env, [{"role": "user", "content": content}])
    try:
        start = out.index("{")
        end = out.rindex("}") + 1
        return json.loads(out[start:end])
    except (ValueError, json.JSONDecodeError):
        return {"ok": None, "issues": [out[:400]], "raw": True}


def main():
    video = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_VIDEO
    output = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_OUTPUT
    env = load_env()
    if not env.get("ILMU_API_KEY"):
        sys.exit("ILMU_API_KEY not found in environment or server/.env")

    frames = ensure_frames(video)
    frame_uris = [
        "data:image/jpeg;base64," + base64.b64encode(p.read_bytes()).decode()
        for p in frames
    ]
    print(f"[1/4] {len(frames)} frames extracted/sampled")

    print("[2/4] Verifying narration timing against frames (ILMU vision)...")
    verdict = verify_script_with_vision(env, frame_uris)
    print(json.dumps(verdict, indent=2, ensure_ascii=False))
    if verdict.get("ok") is False:
        print("Vision flagged timing issues — adjust SEGMENTS before continuing.")
        print("(Continuing anyway; review the narration text above.)")

    print("[3/4] Synthesizing narration (ILMU TTS)...")
    audio_dir = ROOT / "scripts" / "output" / "tts"
    audio_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    total_chars = 0
    for i, (start, end, text) in enumerate(SEGMENTS):
        wav_path = audio_dir / f"seg_{i:02d}.wav"
        size = tts(env, text, wav_path)
        total_chars += len(text)
        dur = wav_duration(wav_path)
        manifest.append({"i": i, "start": start, "end": end, "text": text, "wav": str(wav_path), "dur": dur})
        print(f"  seg {i:02d}: {start:3d}-{end:3d}s  {dur:5.1f}s audio  {size/1024:.0f} KB")

    # Build the mix filter: original audio ducked, narration at segment starts.
    print("[4/4] Mixing narration into video...")
    out_dir = Path(output).parent
    out_dir.mkdir(parents=True, exist_ok=True)
    inputs = ["-i", video]
    filter_parts = []
    for i, seg in enumerate(manifest):
        inputs += ["-i", seg["wav"]]
    # Volume envelope: keep original audio at 12% under narration, 100% elsewhere.
    # Simpler approach: constant low background volume for the whole video.
    filter_parts.append("[0:a]volume=0.12[bg]")
    mix_in = "[bg]"
    for i, seg in enumerate(manifest):
        delay_ms = int(seg["start"] * 1000)
        filter_parts.append(
            f"[{i + 1}:a]adelay={delay_ms}|{delay_ms}[n{i}]"
        )
        mix_in += f"[n{i}]"
    n = len(manifest)
    filter_parts.append(f"{mix_in}amix=inputs={n + 1}:duration=first:normalize=0[aout]")
    filter_complex = ";".join(filter_parts)

    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", *inputs,
            "-filter_complex", filter_complex,
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            output,
        ],
        check=True,
    )
    print(f"\nDone. Narrated video: {output}")
    print(f"Total narration characters (billed): ~{total_chars}")
    SEGMENTS_FILE.write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
