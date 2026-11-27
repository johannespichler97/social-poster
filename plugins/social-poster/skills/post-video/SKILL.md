---
name: post-video
description: Post a finished Market Analytics video to TikTok, YouTube Shorts, Instagram Reels and Facebook through the team's Postiz account. Writes the captions itself and schedules the video at the next free time slot. Use when the user says a video is finished and should be posted, published or uploaded ("poste das Video", "lad das hoch", "post this reel", "ab auf Social Media"), or asks to set up the social poster.
---

# Post a video via Postiz

Handing over a video means it is approved. Do not ask for approval and do not show the caption first. Write the
captions, schedule the video and report back. Talk to the user in their language. Captions are always English.

The script is `postiz.py` in this skill's folder. Call it as `python3 "<skill folder>/postiz.py" ...`.
The brand is always **Market Analytics**. The caption guide is `<skill folder>/brand.md`.

## Steps

1. **Find the video.** Use the file from this conversation, or the path the user gives. If it is unclear which file
   is meant, ask once. Allowed formats: .mp4 / .mov, vertical 9:16.

2. **Check the connection** with `postiz.py check`.
   - `NO_API_KEY`: run `postiz.py setup`. It opens the config file in TextEdit. Tell the user to paste the team's
     Postiz API key after `POSTIZ_API_KEY=`, save the file and tell you when it's done. Never ask for the key in
     chat. Never read the key out loud or print it.
   - If a platform is not connected, tell the user which one. Post to the other platforms anyway.

3. **Understand the video.** Use what you already know from this conversation, such as the script or ad.yaml.
   Otherwise run `postiz.py frames <video>` and look at the images it prints with the Read tool. If the story is
   still unclear, ask one short question: "Worum geht's im Video, in einem Satz?"

4. **Write the captions** following `brand.md` exactly, with its rules, CTA and hashtag style. Only claim
   what that file allows and what actually happens in the video. Save the result as a JSON file in a temp folder
   (not in the user's project):
   ```json
   {
     "caption": "TikTok + Instagram text with CTA and hashtags, max 2200 characters",
     "youtube_title": "short hook title, max 100 characters, ending in #Shorts",
     "youtube_description": "same text as caption, but replace 'Link in bio' with free.market-analytics.io (also used for Facebook)",
     "tiktok_title": "short hook, max 90 characters",
     "tags": ["forex", "eurusd"]
   }
   ```

5. **Post** with `postiz.py post <video> --meta <json>`. Postiz picks the time slot: the next free
   slot, at the same time on all platforms. Only add `--now` if the user explicitly says "jetzt sofort posten".

6. **Report back** in 2–3 lines: which video, when it goes out and on which channels, plus the caption
   that was used.

## Errors

- `DUPLICATE`: this exact video was already scheduled. Tell the user when. Only use `--force` if they explicitly
  want it posted again.
- `429`: the hourly Postiz limit was reached. Tell the user and try again in an hour.
- Any other error: show the error message briefly. Do not retry more than once. Do not change the script.

## Notes

- The posting times are not set here. They live in Postiz under Calendar → channel "…" → "Edit Time Slots". If
  someone wants different times, tell them to change the slots there; the change applies to the whole team.
- The script uses only Python 3 (built into macOS) and needs nothing else installed.
