"""Add a finished long-form YouTube video (landscape) to queue_long.json, AFTER Matěj has OK'd it.

    python tools/add_longform.py <name> <video.mp4> <thumbnail.jpg> <text.txt> --ok "<Matěj's words>"
        [--tags "a,b,c"]                  extra YouTube tags
        [--publish-at 2027-02-14T18:30]   only for a video that belongs to one date (Prague time)
        [--for-kids]                      only for a video that IS made for kids (default: not made for kids)
        [--first]                         put it at the front of the queue instead of the end
        [--dry]                           show the entry, change nothing

text.txt has these parts, each under its own heading line: TITLE, DESCRIPTION, and PINNED COMMENT.
Leave PINNED COMMENT out with --for-kids: YouTube turns comments off on videos made for kids.
The script copies the files to clips/longform/, adds the entry, commits, pushes main and checks the links.
It posts nothing: the daily task "daily-shorts-buffer" (about 20:17) schedules it. ONE long video a day at 18:30 Prague
(Matej, 25 Dec 2026): without --publish-at the script picks the first free day itself.
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = "https://raw.githubusercontent.com/mimi2456/mimiforge-media/main/"
MAX_MB = 95
BASE_TAGS = ["roblox", "roblox animation", "lights out nursery", "monster babies", "mimi forge studio"]


def take(flag, default=None):
    if flag not in args:
        return default
    i = args.index(flag)
    if i + 1 >= len(args):
        sys.exit(f"{flag} needs a value")
    value = args[i + 1]
    del args[i:i + 2]
    return value


def git(*a):
    subprocess.run(["git", "-C", REPO, *a], check=True)


args = sys.argv[1:]
dry = "--dry" in args
first = "--first" in args
kids = "--for-kids" in args
args = [a for a in args if a not in ("--dry", "--first", "--for-kids")]
ok, tags, publish_at = take("--ok"), take("--tags", ""), take("--publish-at")
if len(args) != 4:
    sys.exit(__doc__)
if not ok:
    sys.exit("needs --ok \"<Matěj's OK, quoted>\": never queue a video without his OK")
name, video, thumb, text = args
if not re.fullmatch(r"[a-z0-9-]+", name):
    sys.exit("name: only a-z, 0-9 and -")
eid = "long_" + name

m = re.match(r"\s*TITLE\s*\n(.*?)\n\s*DESCRIPTION\s*\n(.*?)(?:\n\s*PINNED COMMENT\s*\n(.*))?\Z",
             open(text, encoding="utf-8-sig").read(), re.S)
if not m:
    sys.exit("text file needs the headings TITLE and DESCRIPTION, in this order")
title, desc, pin = ((x or "").strip() for x in m.groups())
bad = []
if not title or len(title) > 100 or "\n" in title:
    bad.append("title must be one line of 1-100 characters")
if not desc or len(desc.encode()) > 5000 or "<" in title + desc or ">" in title + desc:
    bad.append("description must be 1-5000 bytes; no < or > in title or description")
if not kids and not pin:
    bad.append("PINNED COMMENT is missing")
if kids and re.search(r"\bcomments?\b", title + " " + desc, re.I):
    bad.append("don't ask for comments: they are off on videos made for kids")
if "16+" in title + desc + pin:
    bad.append("never mention 16+")
mb = os.path.getsize(video) / 1e6
if mb > MAX_MB:
    bad.append(f"video is {mb:.0f} MB, the limit is {MAX_MB} (GitHub refuses 100). Make a smaller copy first, "
               "for example two-pass x264, or AV1 for videos over 10 minutes")
if os.path.getsize(thumb) > 2e6 or not thumb.lower().endswith((".jpg", ".jpeg", ".png")):
    bad.append("thumbnail must be a jpg or png under 2 MB")
if publish_at:
    try:
        when = datetime.datetime.strptime(publish_at, "%Y-%m-%dT%H:%M")
        publish_at = when.strftime("%Y-%m-%dT%H:%M")
    except ValueError:
        bad.append("--publish-at must look like 2027-02-14T15:00")
if bad:
    sys.exit("NOT ADDED:\n- " + "\n- ".join(bad))

all_tags = list(dict.fromkeys(BASE_TAGS + [t.strip() for t in tags.split(",") if t.strip()]))
if len(",".join(all_tags)) > 480:
    sys.exit("too many tags (480 characters at most)")
rel = f"clips/longform/{name}.mp4"
rel_t = f"clips/longform/{name}-thumbnail{os.path.splitext(thumb)[1].lower()}"
entry = {"id": eid, "video_url": RAW + rel, "thumbnail_url": RAW + rel_t, "title": title,
         "description": desc, "tags": all_tags, "made_for_kids": kids}
if not kids:
    entry["pin_comment"] = pin
if publish_at:
    entry["publish_at"] = publish_at
entry["ready"] = True
if dry:
    print(json.dumps(entry, ensure_ascii=False, indent=1))
    sys.exit("DRY RUN: nothing changed")

git("pull", "-q")
qp = os.path.join(REPO, "queue_long.json")
q = json.load(open(qp, encoding="utf-8"))
if not publish_at:
    # one long video a day at 18:30 (Matej, 25 Dec 2026): the first free day after all the planned ones
    taken = {v["publish_at"][:10] for v in q["videos"] if v.get("publish_at")}
    day = max(datetime.date.today() + datetime.timedelta(days=1), datetime.date(2026, 12, 26))
    while day.isoformat() in taken:
        day += datetime.timedelta(days=1)
    entry["publish_at"] = day.isoformat() + "T18:30"
elif any((v.get("publish_at") or "")[:10] == publish_at[:10] for v in q["videos"]):
    sys.exit(f"there is already a long video on {publish_at[:10]}: only one a day")
if any(v["id"] == eid for v in q["videos"]):
    sys.exit(f"{eid} is already in queue_long.json: use another name")
os.makedirs(os.path.join(REPO, "clips", "longform"), exist_ok=True)
shutil.copyfile(video, os.path.join(REPO, rel))
shutil.copyfile(thumb, os.path.join(REPO, rel_t))
q["videos"].insert(0 if first else len(q["videos"]), entry)
with open(qp, "w", encoding="utf-8", newline="\n") as f:
    f.write(json.dumps(q, ensure_ascii=False, indent=1) + "\n")
git("add", rel, rel_t, "queue_long.json")
git("commit", "-q", "-m", f"Queue {eid}: {title}\n\nOK'd by Matěj: \"{ok}\"\n\nCo-Authored-By: Claude <noreply@anthropic.com>")
git("push", "-q", "origin", "HEAD:main")
for url in (entry["video_url"], entry["thumbnail_url"]):
    code = 0
    for _ in range(10):
        try:
            code = urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30).status
            if code == 200:
                break
        except Exception:
            pass
        time.sleep(6)
    print(f"HTTP {code}  {url}")
print(f"QUEUED {eid}: goes out on YouTube on {entry['publish_at']} (Prague); the 20:17 task schedules it")
