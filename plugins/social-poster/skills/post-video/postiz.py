#!/usr/bin/env python3
"""Upload a finished video to Postiz and schedule it on TikTok, YouTube, Instagram and Facebook at the next free slot.

Python 3 standard library only. Time slots are configured centrally in Postiz (Calendar -> channel "..." ->
"Edit Time Slots"); this script asks Postiz for the next free slot, it never decides times itself.

  postiz.py setup                                   create the config file for the API key and open it
  postiz.py check                                   test the key, show the channels and the video folder
  postiz.py folder [PATH]                           show or set the folder the team's videos come from
  postiz.py videos                                  list videos in that folder: NEW / SCHEDULED / SKIPPED
  postiz.py skip VIDEO                              mark a video as "do not post" so it is no longer NEW
  postiz.py frames VIDEO                            save preview image(s) of the video, print their paths
  postiz.py post   VIDEO --meta meta.json [--now] [--dry-run] [--force]

Brand: always Market Analytics (caption guide: brand.md next to this script).

meta.json: {"caption": "...", "youtube_title": "...", "youtube_description": "...",
            "tiktok_title": "...", "tags": ["forex", ...]}
"""
import argparse
import datetime as dt
import hashlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
BRAND = HERE / "brand.md"
CONF_DIR = Path.home() / ".config" / "social-poster"
CONF = CONF_DIR / "config.env"
LOG = CONF_DIR / "posted.json"
DEFAULT_BASE = "https://api.postiz.com/public/v1"
PLATFORMS = ("tiktok", "youtube", "instagram", "facebook")


def die(msg, code=1):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(code)


# ---------- config ----------

def read_conf():
    conf = {}
    if CONF.exists():
        for line in CONF.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                conf[k.strip()] = v.strip().strip('"').strip("'")
    return conf


def write_conf_value(name, value):
    """Set one NAME=value line in the config file without touching the other lines (e.g. the API key)."""
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    lines = CONF.read_text().splitlines() if CONF.exists() else []
    new = "%s=%s" % (name, value)
    for i, line in enumerate(lines):
        if line.strip().split("=", 1)[0].strip() == name:
            lines[i] = new
            break
    else:
        lines.append(new)
    CONF.write_text("\n".join(lines) + "\n")
    os.chmod(CONF, 0o600)


def load_conf():
    conf = read_conf()
    key = os.environ.get("POSTIZ_API_KEY") or conf.get("POSTIZ_API_KEY")
    if not key:
        die("NO_API_KEY: no Postiz API key yet. Run `postiz.py setup` and paste the key into %s" % CONF, 3)
    return key, (os.environ.get("POSTIZ_API_BASE") or conf.get("POSTIZ_API_BASE") or DEFAULT_BASE).rstrip("/")


def cmd_setup(a):
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    if not CONF.exists():
        CONF.write_text(
            "# Social Poster config. Paste your team's Postiz API key after the = and save.\n"
            "# Postiz -> Settings -> Developers -> Public API key\n"
            "POSTIZ_API_KEY=\n"
            "# Folder your finished videos land in (Claude asks for it and fills it in)\n"
            "VIDEO_FOLDER=\n"
            "# Only change for a self-hosted Postiz: https://<your-domain>/api/public/v1\n"
            "POSTIZ_API_BASE=%s\n" % DEFAULT_BASE)
    os.chmod(CONF, 0o600)
    if sys.platform == "darwin" and not a.no_open:
        subprocess.run(["open", "-e", str(CONF)])
    print("Config file: %s" % CONF)
    print("Paste the Postiz API key after POSTIZ_API_KEY= , save, then run `postiz.py check`.")


# ---------- HTTP ----------

def request(method, path, key, base, body=None, headers=None, query=None, timeout=900):
    url = base + path + ("?" + urllib.parse.urlencode(query) if query else "")
    h = {"Authorization": key, "Accept": "application/json", "User-Agent": "social-poster/1.0"}
    h.update(headers or {})
    if isinstance(body, (dict, list)):
        body = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=body, method=method, headers=h),
                                        timeout=timeout) as r:
                raw = r.read().decode() or "null"
                return json.loads(raw)
        except urllib.error.HTTPError as e:
            text = e.read().decode(errors="replace")[:600]
            if e.code == 401:
                die("Postiz rejected the API key (401). Check POSTIZ_API_KEY in %s" % CONF, 3)
            if e.code == 429:
                die("Postiz rate limit reached (429): too many posts this hour. Try again in an hour.", 4)
            if e.code >= 500 and attempt < 3:
                time.sleep(5 * (attempt + 1))
                continue
            die("Postiz %s %s -> HTTP %s: %s" % (method, path, e.code, text))
        except urllib.error.URLError as e:
            if attempt < 3:
                time.sleep(5 * (attempt + 1))
                continue
            die("cannot reach Postiz (%s): %s" % (base, e.reason))


def multipart(field, path):
    boundary = uuid.uuid4().hex
    ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    head = ('--%s\r\nContent-Disposition: form-data; name="%s"; filename="%s"\r\nContent-Type: %s\r\n\r\n'
            % (boundary, field, path.name.replace('"', ""), ctype)).encode()
    tail = ("\r\n--%s--\r\n" % boundary).encode()
    return head + path.read_bytes() + tail, "multipart/form-data; boundary=" + boundary


# ---------- brand + channels ----------

def brand_info():
    m = re.match(r"^---\n(.*?)\n---", BRAND.read_text(encoding="utf-8"), re.S)
    info = {}
    for line in (m.group(1) if m else "").splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            info[k.strip()] = v.split(" #")[0].strip().strip('"')
    return info


def channels(key, base):
    """One TikTok, YouTube and Instagram channel. If several exist, prefer the one assigned to the brand's customer."""
    want = brand_info().get("postiz_customer", "").lower()
    items = [i for i in (request("GET", "/integrations", key, base) or []) if not i.get("disabled")]
    items.sort(key=lambda i: ((i.get("customer") or {}).get("name", "").lower() != want))
    picked = {}
    for it in items:
        ident = it.get("identifier", "")
        plat = next((x for x in PLATFORMS if ident.startswith(x)), None)  # e.g. tiktok-business, instagram-standalone
        if plat and plat not in picked:
            picked[plat] = it
    return picked, items


def cmd_check(a):
    key, base = load_conf()
    picked, items = channels(key, base)
    print("API key OK (%s). Channels in the workspace:" % base)
    for it in items:
        print("  %-22s %s" % (it.get("identifier"), it.get("name")))
    print("\nPosts go to: %s" % (", ".join("%s (%s)" % (p, c["name"]) for p, c in picked.items()) or "NOTHING"))
    missing = [p for p in PLATFORMS if p not in picked]
    if missing:
        print("Not connected in Postiz yet: %s" % ", ".join(missing))
    folder = video_folder()
    print("Video folder: %s" % (folder or "NO_FOLDER (not set yet: ask the user, then `postiz.py folder PATH`)"))


# ---------- video folder ----------

VIDEO_EXT = (".mp4", ".mov")


def video_folder():
    f = read_conf().get("VIDEO_FOLDER", "").strip()
    return Path(f).expanduser() if f else None


def cmd_folder(a):
    if a.path:
        f = Path(a.path).expanduser().resolve()
        if not f.is_dir():
            die("folder not found: %s" % f)
        write_conf_value("VIDEO_FOLDER", str(f))
        n = len([v for v in f.iterdir() if v.suffix.lower() in VIDEO_EXT])
        print("Video folder set: %s (%d video%s in it)" % (f, n, "" if n == 1 else "s"))
        return
    f = video_folder()
    if not f:
        die("NO_FOLDER: no video folder set yet. Ask the user which folder, then run `postiz.py folder PATH`", 6)
    if not f.is_dir():
        die("NO_FOLDER: the video folder %s does not exist any more. Ask the user for the new one." % f, 6)
    print(f)


def load_log():
    return json.loads(LOG.read_text()) if LOG.exists() else {}


def cmd_videos(a):
    f = video_folder()
    if not f or not f.is_dir():
        die("NO_FOLDER: no video folder set yet. Ask the user which folder, then run `postiz.py folder PATH`", 6)
    log = load_log()
    vids = sorted(v for v in f.iterdir() if v.is_file() and v.suffix.lower() in VIDEO_EXT)
    if not vids:
        print("No videos in %s" % f)
        return
    print("Videos in %s:" % f)
    for v in vids:
        e = log.get(sha(v))
        if not e:
            state = "NEW"
        elif e.get("skipped"):
            state = "SKIPPED"
        else:
            state = "SCHEDULED %s" % e.get("scheduled_local")
        print("  %-22s %s" % (state, v))


def cmd_skip(a):
    video = Path(a.video).expanduser().resolve()
    if not video.exists():
        die("video not found: %s" % video)
    log = load_log()
    digest = sha(video)
    if digest in log and not log[digest].get("skipped"):
        die("this video is already scheduled (%s), nothing to skip" % log[digest].get("scheduled_local"))
    log[digest] = {"file": video.name, "skipped": True, "at": dt.datetime.now().isoformat(timespec="seconds")}
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    LOG.write_text(json.dumps(log, indent=2, ensure_ascii=False))
    print("Skipped: %s (it will not show as NEW any more; posting it later still works)" % video.name)


# ---------- frames ----------

def cmd_frames(a):
    video = Path(a.video).expanduser().resolve()
    if not video.exists():
        die("video not found: %s" % video)
    out = Path(tempfile.mkdtemp(prefix="social-poster-frames-"))
    ff = shutil.which("ffmpeg")
    if ff:
        for i, pct in enumerate((0.1, 0.35, 0.6, 0.85)):
            dur = subprocess.run([ff, "-i", str(video)], capture_output=True, text=True).stderr
            m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", dur)
            secs = (int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))) if m else 10
            subprocess.run([ff, "-loglevel", "error", "-ss", str(secs * pct), "-i", str(video), "-frames:v", "1",
                            "-vf", "scale=540:-2", str(out / ("frame%d.jpg" % i))])
    elif sys.platform == "darwin":
        subprocess.run(["qlmanage", "-t", "-s", "1080", "-o", str(out), str(video)], capture_output=True)
    files = sorted(out.glob("*"))
    if not files:
        die("could not extract a preview image (no ffmpeg, no macOS Quick Look)")
    for f in files:
        print(f)


# ---------- posting ----------

def iso(d):
    return d.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def parse(s):
    d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)  # Postiz sends slot times in UTC without "Z"


def taken(key, base, channel_ids, when):
    res = request("GET", "/posts", key, base, query={"startDate": iso(when - dt.timedelta(minutes=1)),
                                                     "endDate": iso(when + dt.timedelta(minutes=1))})
    for p in (res or {}).get("posts", []):
        if (p.get("integration") or {}).get("id") in channel_ids and p.get("state") in ("QUEUE", "DRAFT", None):
            return True
    return False


def next_slot(key, base, chans):
    """Same time on all platforms: the latest of the channels' next free slots, skipping any already-used time."""
    when = max(parse(request("GET", "/find-slot/%s" % c["id"], key, base)["date"]) for c in chans.values())
    ids = {c["id"] for c in chans.values()}
    for _ in range(60):
        if not taken(key, base, ids, when):
            return when
        when += dt.timedelta(days=1)  # Postiz slots repeat daily: same time, next day
    die("no free slot found in the next 60 days")


def settings_for(plat, ident, meta, ai):
    if plat == "youtube":
        return {"__type": "youtube", "title": meta["youtube_title"][:100], "type": "public",
                "selfDeclaredMadeForKids": "no", "made_with_ai": ai,
                "tags": [{"value": t, "label": t} for t in meta.get("tags", [])[:15]]}
    if plat == "facebook":
        return {"__type": "facebook", "post_type": "post", "title": meta["youtube_title"].replace("#Shorts", "").strip()}
    if plat == "instagram":
        return {"__type": ident, "post_type": "post", "is_trial_reel": False, "collaborators": [],
                "made_with_ai": ai}
    return {"__type": ident, "title": (meta.get("tiktok_title") or meta["youtube_title"])[:90],
            "privacy_level": "PUBLIC_TO_EVERYONE", "duet": True, "stitch": True, "comment": True,
            "autoAddMusic": "no", "brand_content_toggle": False, "brand_organic_toggle": False,
            "video_made_with_ai": ai, "content_posting_method": "DIRECT_POST"}


def load_meta(path):
    meta = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    for k in ("caption", "youtube_title"):
        if not str(meta.get(k, "")).strip():
            die("meta.json is missing '%s'" % k)
    if len(meta["youtube_title"]) > 100:
        die("youtube_title is longer than 100 characters")
    if len(meta["caption"]) > 2200:
        die("caption is longer than 2200 characters (TikTok/Instagram limit)")
    meta["tags"] = [t.lstrip("#") for t in meta.get("tags") or re.findall(r"#(\w+)", meta["caption"])]
    meta.setdefault("youtube_description", meta["caption"])
    return meta


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def cmd_post(a):
    video = Path(a.video).expanduser().resolve()
    if not video.exists():
        die("video not found: %s" % video)
    meta = load_meta(a.meta)
    key, base = load_conf()
    chans, _ = channels(key, base)
    if not chans:
        die("no TikTok/YouTube/Instagram/Facebook channel is connected in Postiz")
    log = load_log()
    digest = sha(video)
    if digest in log and not log[digest].get("skipped") and not a.force:
        e = log[digest]
        die("DUPLICATE: this exact video was already scheduled on %s for %s. Use --force to post it again."
            % (e.get("scheduled_local"), ", ".join(e.get("platforms", []))), 5)
    ai = brand_info().get("made_with_ai", "true").lower() != "false"
    when = dt.datetime.now(dt.timezone.utc) if a.now else next_slot(key, base, chans)
    local = when.astimezone().strftime("%a %d.%m.%Y %H:%M")
    if a.dry_run:
        print("DRY RUN: %s -> %s at %s" % (video.name, ", ".join(chans), "now" if a.now else local))
        return
    print("Uploading %s (%.1f MB)..." % (video.name, video.stat().st_size / 1e6), flush=True)
    data, ctype = multipart("file", video)
    media = request("POST", "/upload", key, base, body=data, headers={"Content-Type": ctype})
    for _ in range(60):
        if media.get("status") in (None, "ready"):
            break
        if media.get("status") == "failed":
            die("Postiz could not process the video: %s" % media.get("error"))
        time.sleep(5)
        media = request("GET", "/media/%s/status" % media["id"], key, base)
    m = {"id": media["id"], "path": media["path"]}
    posts = []
    for plat, c in chans.items():
        content = meta["youtube_description"] if plat in ("youtube", "facebook") else meta["caption"]
        posts.append({"integration": {"id": c["id"]}, "value": [{"content": content, "image": [m]}],
                      "settings": settings_for(plat, c["identifier"], meta, ai)})
    res = request("POST", "/posts", key, base, body={"type": "now" if a.now else "schedule", "date": iso(when),
                                                     "shortLink": False, "tags": [], "posts": posts})
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    log[digest] = {"file": video.name, "scheduled_utc": iso(when), "platforms": list(chans),
                   "scheduled_local": "now" if a.now else local, "postiz": res,
                   "at": dt.datetime.now().isoformat(timespec="seconds")}
    LOG.write_text(json.dumps(log, indent=2, ensure_ascii=False))
    print("OK: %s %s on %s" % (video.name, "posted now" if a.now else "scheduled for " + local,
                               ", ".join("%s (%s)" % (p, c["name"]) for p, c in chans.items())))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup")
    s.add_argument("--no-open", action="store_true")
    sub.add_parser("check")
    s = sub.add_parser("folder")
    s.add_argument("path", nargs="?")
    sub.add_parser("videos")
    s = sub.add_parser("skip")
    s.add_argument("video")
    s = sub.add_parser("frames")
    s.add_argument("video")
    s = sub.add_parser("post")
    s.add_argument("video")
    s.add_argument("--meta", required=True)
    s.add_argument("--now", action="store_true")
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--force", action="store_true")
    a = p.parse_args()
    {"setup": cmd_setup, "check": cmd_check, "folder": cmd_folder, "videos": cmd_videos, "skip": cmd_skip,
     "frames": cmd_frames, "post": cmd_post}[a.cmd](a)


if __name__ == "__main__":
    main()
