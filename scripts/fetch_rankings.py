"""Apple Podcasts のカテゴリ別ランキングを取得し、data/rankings/年-月.csv に蓄積する。
標準ライブラリだけで動く。GitHub Actions から1日4回（0・6・12・18時ごろ）実行する想定。"""
import csv
import datetime as dt
import json
import os
import sys
import time
import urllib.request

# ===== 設定 =====
COUNTRY = "jp"
CHARTS = {"1533": "科学", "1534": "自然科学"}   # AppleのジャンルID: 表示名
KEEP_TOP = 50            # 記録する順位（上位いくつまで）
FETCH_LIMIT = 200        # 取得する件数（Appleの上限は200）
OWN_PODCAST_ID = "6836811709"   # 自分の番組のID。圏外(51位以下)でも記録する
SLOT_HOURS = [0, 6, 12, 18]     # 1日の記録回（日本時間）。実行時刻に最も近い回として記録する
# ================

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RANK_DIR = os.path.join(ROOT, "data", "rankings")
PODCASTS_PATH = os.path.join(ROOT, "data", "podcasts.csv")
HEADER = ["date", "slot", "genre_id", "chart", "rank", "podcast_id", "name", "fetched_at_jst", "apple_updated"]
P_HEADER = ["podcast_id", "name", "artist", "artwork_url", "first_seen", "last_seen"]
EPISODES_PATH = os.path.join(ROOT, "data", "episodes.csv")
E_HEADER = ["episode_id", "title", "released_utc", "released_jst", "guid"]
JST = dt.timezone(dt.timedelta(hours=9))


def slot_of(now):
    """実行時刻に最も近い記録回を (日付, "12時") の形で返す。"""
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    cands = [day + dt.timedelta(hours=h) for h in SLOT_HOURS] + [day + dt.timedelta(days=1, hours=SLOT_HOURS[0])]
    best = min(cands, key=lambda c: abs((now - c).total_seconds()))
    return best.strftime("%Y-%m-%d"), "%02d時" % best.hour


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, header, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=header, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def fetch(genre_id):
    test_dir = os.environ.get("RANKING_TEST_DIR")
    if test_dir:
        with open(os.path.join(test_dir, genre_id + ".json"), encoding="utf-8") as f:
            return json.load(f)
    url = "https://itunes.apple.com/%s/rss/toppodcasts/limit=%d/genre=%s/json" % (COUNTRY, FETCH_LIMIT, genre_id)
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "podcast-ranking-tracker/1.0"})
            with urllib.request.urlopen(req, timeout=30) as res:
                return json.loads(res.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(10 * (attempt + 1))
    raise RuntimeError("取得に失敗しました: %s (%s)" % (url, last))


def label(obj):
    return (obj or {}).get("label", "") if isinstance(obj, dict) else ""


def parse(feed):
    entries = feed.get("feed", {}).get("entry", [])
    if isinstance(entries, dict):      # 1件だけのときは配列にならない
        entries = [entries]
    rows = []
    updated = label(feed.get("feed", {}).get("updated"))
    for i, e in enumerate(entries, start=1):
        images = e.get("im:image") or []
        rows.append({
            "rank": i,
            "podcast_id": ((e.get("id") or {}).get("attributes") or {}).get("im:id", ""),
            "name": label(e.get("im:name")),
            "artist": label(e.get("im:artist")),
            "artwork_url": label(images[-1]) if images else "",
        })
    return rows, updated


def fetch_episodes():
    """自分の番組の配信回と、正確な配信日時（公開情報）を data/episodes.csv に記録する。
    分析データの配信日は世界標準時で1日ずれることがあるため、日本時間の配信日を別に持っておく。"""
    test_dir = os.environ.get("RANKING_TEST_DIR")
    if test_dir:
        with open(os.path.join(test_dir, "episodes.json"), encoding="utf-8") as f:
            data = json.load(f)
    else:
        url = ("https://itunes.apple.com/lookup?id=%s&country=%s&media=podcast&entity=podcastEpisode&limit=200"
               % (OWN_PODCAST_ID, COUNTRY))
        req = urllib.request.Request(url, headers={"User-Agent": "podcast-ranking-tracker/1.0"})
        with urllib.request.urlopen(req, timeout=30) as res:
            data = json.loads(res.read().decode("utf-8"))
    rows = {r["episode_id"]: r for r in read_csv(EPISODES_PATH)}
    n = 0
    for e in data.get("results", []):
        if e.get("wrapperType") != "podcastEpisode" or not e.get("releaseDate"):
            continue
        utc = dt.datetime.strptime(e["releaseDate"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.timezone.utc)
        rows[str(e.get("trackId", ""))] = {
            "episode_id": str(e.get("trackId", "")), "title": e.get("trackName", ""),
            "released_utc": utc.strftime("%Y-%m-%d %H:%M"), "released_jst": utc.astimezone(JST).strftime("%Y-%m-%d %H:%M"),
            "guid": e.get("episodeGuid", "")}
        n += 1
    if n:
        write_csv(EPISODES_PATH, E_HEADER, sorted(rows.values(), key=lambda r: r["released_utc"], reverse=True))
    print("OK 配信回 %d件を取得（記録の合計 %d件）" % (n, len(rows)))


def main():
    now = dt.datetime.now(JST)
    if os.environ.get("RANKING_TEST_NOW"):
        now = dt.datetime.strptime(os.environ["RANKING_TEST_NOW"], "%Y-%m-%d %H:%M").replace(tzinfo=JST)
    date, slot = slot_of(now)
    stamp = now.strftime("%Y-%m-%d %H:%M")
    month_path = os.path.join(RANK_DIR, date[:7] + ".csv")

    old = read_csv(month_path)
    podcasts = {r["podcast_id"]: r for r in read_csv(PODCASTS_PATH)}

    new, failed = [], []
    for genre_id, chart in CHARTS.items():
        try:
            rows, updated = parse(fetch(genre_id))
        except Exception as e:  # noqa: BLE001
            print("NG", chart, e)
            failed.append(genre_id)
            continue
        if not rows:
            print("NG", chart, "ランキングが0件でした")
            failed.append(genre_id)
            continue
        own_seen = False
        base = {"date": date, "slot": slot, "genre_id": genre_id, "chart": chart, "fetched_at_jst": stamp, "apple_updated": updated}
        for r in rows:
            is_own = r["podcast_id"] == OWN_PODCAST_ID
            own_seen = own_seen or is_own
            if r["rank"] <= KEEP_TOP or is_own:
                new.append(dict(base, rank=r["rank"], podcast_id=r["podcast_id"], name=r["name"]))
                p = podcasts.setdefault(r["podcast_id"], {"podcast_id": r["podcast_id"], "first_seen": date})
                p.update(name=r["name"], artist=r["artist"], artwork_url=r["artwork_url"], last_seen=date)
        if not own_seen:   # 200位以内にいない回も「圏外」として1行残す
            new.append(dict(base, rank="圏外", podcast_id=OWN_PODCAST_ID, name=""))
        print("OK", chart, slot, "%d件を取得、自番組: %s、Apple側の更新時刻: %s" % (len(rows), "あり" if own_seen else "圏外", updated))

    done = {g for g in CHARTS if g not in failed}
    # 同じ回に再実行したら、その回・そのチャートの分は置き換える
    kept = [r for r in old if not (r.get("date") == date and r.get("slot") == slot and r.get("genre_id") in done)]
    write_csv(month_path, HEADER, kept + new)
    write_csv(PODCASTS_PATH, P_HEADER, sorted(podcasts.values(), key=lambda r: r["podcast_id"]))
    try:
        fetch_episodes()
    except Exception as e:  # noqa: BLE001  配信回の取得に失敗してもランキングの記録は生かす
        print("NG 配信回", e)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
