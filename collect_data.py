#!/usr/bin/env python3
"""
collect_data.py — YouTube Data API v3 collector for Yamato Zen Relaxing strategy.

Collects metadata for:
  - Own channel videos
  - Competitor channels (top videos)
  - Benchmark channel

Outputs JSON to B_Competitor/ and C_OwnChannel/ directories.
"""

import json
import os
import time
import sys
from datetime import datetime, timezone
from urllib.request import urlopen, Request
from urllib.parse import urlencode
from urllib.error import HTTPError, URLError

# ── Load config ────────────────────────────────────────────────────────────────
CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")
with open(CONFIG_PATH) as f:
    CONFIG = json.load(f)

API_KEY     = CONFIG["api"]["youtube_api_key"]
BASE_URL    = CONFIG["api"]["base_url"]
MAX_VIDEOS  = CONFIG["collection"]["max_videos_per_channel"]
DIR_COMP    = CONFIG["output_dirs"]["competitor"]
DIR_OWN     = CONFIG["output_dirs"]["own_channel"]
DIR_MARKET  = CONFIG["output_dirs"]["market"]


# ── Helpers ────────────────────────────────────────────────────────────────────

def api_get(endpoint: str, params: dict) -> dict:
    """Make a YouTube Data API GET request and return parsed JSON."""
    params["key"] = API_KEY
    url = f"{BASE_URL}/{endpoint}?{urlencode(params)}"
    req = Request(url, headers={"Accept": "application/json"})
    try:
        with urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode())
    except HTTPError as e:
        body = e.read().decode()
        print(f"  [HTTP {e.code}] {endpoint}: {body[:200]}")
        return {}
    except URLError as e:
        print(f"  [URLError] {endpoint}: {e.reason}")
        return {}


def resolve_channel_id(handle: str) -> str | None:
    """Resolve a @handle or channel name to a channel ID."""
    # Strip leading @ for search
    query = handle.lstrip("@")
    data = api_get("search", {
        "part": "snippet",
        "q": query,
        "type": "channel",
        "maxResults": 1
    })
    items = data.get("items", [])
    if items:
        return items[0]["snippet"]["channelId"]
    return None


def get_channel_info(channel_id: str) -> dict:
    """Fetch channel statistics and snippet."""
    data = api_get("channels", {
        "part": "snippet,statistics,brandingSettings",
        "id": channel_id
    })
    items = data.get("items", [])
    if not items:
        return {}
    item = items[0]
    return {
        "channel_id": channel_id,
        "title": item["snippet"].get("title", ""),
        "description": item["snippet"].get("description", ""),
        "custom_url": item["snippet"].get("customUrl", ""),
        "country": item["snippet"].get("country", ""),
        "published_at": item["snippet"].get("publishedAt", ""),
        "subscriber_count": item["statistics"].get("subscriberCount", "hidden"),
        "view_count": int(item["statistics"].get("viewCount", 0)),
        "video_count": int(item["statistics"].get("videoCount", 0)),
    }


def get_channel_videos(channel_id: str, max_results: int = MAX_VIDEOS) -> list[dict]:
    """Fetch latest videos from a channel (up to max_results)."""
    # First get the uploads playlist ID
    data = api_get("channels", {
        "part": "contentDetails",
        "id": channel_id
    })
    items = data.get("items", [])
    if not items:
        return []
    uploads_id = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]

    # Fetch playlist items
    video_ids = []
    next_page = None
    while len(video_ids) < max_results:
        params = {
            "part": "contentDetails",
            "playlistId": uploads_id,
            "maxResults": min(50, max_results - len(video_ids))
        }
        if next_page:
            params["pageToken"] = next_page
        pl_data = api_get("playlistItems", params)
        for item in pl_data.get("items", []):
            video_ids.append(item["contentDetails"]["videoId"])
        next_page = pl_data.get("nextPageToken")
        if not next_page:
            break

    if not video_ids:
        return []

    return get_video_details(video_ids)


def get_video_details(video_ids: list[str]) -> list[dict]:
    """Fetch detailed metadata for a list of video IDs (batched by 50)."""
    results = []
    for i in range(0, len(video_ids), 50):
        batch = video_ids[i:i+50]
        data = api_get("videos", {
            "part": "snippet,statistics,contentDetails",
            "id": ",".join(batch)
        })
        for item in data.get("items", []):
            snip  = item.get("snippet", {})
            stats = item.get("statistics", {})
            cd    = item.get("contentDetails", {})
            results.append({
                "video_id":       item["id"],
                "title":          snip.get("title", ""),
                "description":    snip.get("description", "")[:1000],
                "published_at":   snip.get("publishedAt", ""),
                "channel_id":     snip.get("channelId", ""),
                "channel_title":  snip.get("channelTitle", ""),
                "tags":           snip.get("tags", []),
                "category_id":    snip.get("categoryId", ""),
                "duration":       cd.get("duration", ""),
                "view_count":     int(stats.get("viewCount", 0)),
                "like_count":     int(stats.get("likeCount", 0)),
                "comment_count":  int(stats.get("commentCount", 0)),
                "thumbnail_url":  (snip.get("thumbnails", {})
                                   .get("maxres", snip.get("thumbnails", {}).get("high", {}))
                                   .get("url", "")),
                "url":            f"https://youtu.be/{item['id']}"
            })
        time.sleep(0.2)  # Polite rate limiting
    return results


def save_json(path: str, data: dict | list, label: str = "") -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    size = os.path.getsize(path)
    print(f"  Saved {label or path} ({size:,} bytes)")


# ── Collection routines ────────────────────────────────────────────────────────

def collect_own_videos() -> None:
    """Collect metadata for explicitly listed own channel videos."""
    print("\n[C] Collecting own channel videos...")
    video_ids = CONFIG["channels"]["own"]["videos"]
    videos = get_video_details(video_ids)
    if not videos:
        print("  No data returned for own videos.")
        return
    out = {
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "video_count": len(videos),
        "videos": videos
    }
    save_json(f"{DIR_OWN}/own_videos.json", out, "own_videos.json")
    print(f"  Collected {len(videos)} own videos.")


def collect_competitor(handle: str) -> dict | None:
    """Collect channel info + top videos for one competitor."""
    print(f"\n[B] Competitor: {handle}")
    channel_id = resolve_channel_id(handle)
    if not channel_id:
        print(f"  Could not resolve channel ID for {handle}")
        return None

    info   = get_channel_info(channel_id)
    videos = get_channel_videos(channel_id)
    print(f"  {info.get('title', handle)} — {len(videos)} videos collected")

    result = {
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "handle": handle,
        "channel_info": info,
        "video_count": len(videos),
        "videos": videos
    }
    slug = handle.lstrip("@").replace("/", "_").replace(" ", "_")
    save_json(f"{DIR_COMP}/{slug}.json", result, f"{slug}.json")
    time.sleep(0.5)
    return result


def collect_all_competitors() -> None:
    handles = CONFIG["channels"]["competitors"] + CONFIG["channels"]["benchmarks"]
    all_summaries = []
    for handle in handles:
        result = collect_competitor(handle)
        if result:
            info = result["channel_info"]
            all_summaries.append({
                "handle":           handle,
                "channel_id":       info.get("channel_id", ""),
                "title":            info.get("title", ""),
                "subscriber_count": info.get("subscriber_count", "hidden"),
                "view_count":       info.get("view_count", 0),
                "video_count":      info.get("video_count", 0),
                "videos_collected": result["video_count"],
                "is_benchmark":     handle in CONFIG["channels"]["benchmarks"]
            })

    save_json(
        f"{DIR_COMP}/competitor_summary.json",
        {
            "collected_at": datetime.now(timezone.utc).isoformat(),
            "total_channels": len(all_summaries),
            "channels": all_summaries
        },
        "competitor_summary.json"
    )


# ── Entry point ────────────────────────────────────────────────────────────────

def main() -> None:
    print("=" * 60)
    print("  Yamato Zen Relaxing — YouTube Data Collector")
    print(f"  {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    print("=" * 60)

    # Ensure output directories exist
    for d in [DIR_MARKET, DIR_COMP, DIR_OWN]:
        os.makedirs(d, exist_ok=True)

    collect_own_videos()
    collect_all_competitors()

    print("\n✓ Data collection complete.")
    print(f"  Own channel data  → {DIR_OWN}/")
    print(f"  Competitor data   → {DIR_COMP}/")


if __name__ == "__main__":
    main()
