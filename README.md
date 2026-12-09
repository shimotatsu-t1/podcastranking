# podcastranking

Apple Podcasts（日本）の「科学」「自然科学」ランキングを1日4回取得し、`data/rankings/年-月.csv` に蓄積します。

- 実行: GitHub Actions（毎日 0:07・6:07・12:07・18:07 JST ごろ。Actions タブの「Run workflow」で手動実行も可）
- 記録: 各チャートの上位50位。自分の番組は51〜200位でも記録し、200位以内にいない日は「圏外」
- 設定: `scripts/fetch_rankings.py` 冒頭の「設定」欄（ジャンル、件数、自分の番組ID）

## data/rankings/年-月.csv の列

| 列 | 内容 |
|---|---|
| date / slot | 日付（日本時間） / 記録回（00時・06時・12時・18時。実行時刻に最も近い回） |
| genre_id / chart | AppleのジャンルID / チャート名 |
| rank | 順位（自分の番組が200位以内にいない回は「圏外」） |
| podcast_id / name | 番組ID / 番組名 |
| fetched_at_jst | 実際に取得した時刻 |
| apple_updated | Apple側の配信データに書かれた更新時刻 |

## data/podcasts.csv

番組ID・番組名・配信者・アートワーク画像のURL・初めて／最後に記録された日。

## data/episodes.csv

自分の番組の配信回と配信日時（公開情報）。分析データの配信日は世界標準時で1日ずれることがあるため、日本時間の配信日時をここに記録する。

| 列 | 内容 |
|---|---|
| episode_id / title | Appleの配信回ID / タイトル |
| released_utc / released_jst | 配信日時（世界標準時 / 日本時間） |
