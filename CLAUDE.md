# mlx-media-kit

Apple Silicon 向けの MLX ベースのメディア処理ツール群。yt-dlp が扱える媒体をダウンロードし、MLX のモデルで処理する。`faster-whisper-large-v3-turbo-ct2` から MLX の経路だけを移した後継。

## 範囲
- 今ある機能: yt-dlp によるダウンロード、mlx-whisper による文字起こし (STT)、重複ダウンロードを防ぐレジストリ
- 予定: TTS、VLM、プレイリストの定期監視
- 範囲外: Obsidian vault へのノート作成。このプロジェクトは vault の形式を知らない。出力は文字起こしファイルまで

## 構成
- `pipeline.py`: ダウンロード → 文字起こし → 後片付け → レジストリ更新の入口
- `downloader.py`: yt-dlp によるダウンロード
- `registry.py`: プロジェクト全体の動画レジストリ (`.registry.json`)。重複ダウンロードを防ぐ
- `mlx_whisper_cli.py`: mlx-whisper の CLI (単一ファイル / ディレクトリ)
- `common.py`: 拡張子の定義、タイムスタンプ整形、出力の書き込み
- `config.py`: ローカル設定 (gitignore 済み。`config.example.py` から作る)
- `tests/`: `registry.py` と `common.py` のテスト

## ルール
- パッケージ管理は `uv` のみ (`uv add`, `uv run`)。`pip` は使わない
- コードを変えたら `uv run pytest` を実行する
- モデルは MLX で動くものだけを使う。faster-whisper など MLX 以外のエンジンは入れない
- ダウンロードは Cookie なし (`COOKIES_FROM_BROWSER = None`) で動く。403 が出たら、まず `uv lock --upgrade-package yt-dlp` で yt-dlp を最新にする
- ダウンロード先と文字起こしの出力先ディレクトリは gitignore 済みのユーザーデータ。削除しない

## 既知の制約
- `registry.py` は YouTube の動画 ID (11 文字) を前提にしている。YouTube 以外の媒体は重複判定の対象にならない
- 設定名 (`YOUTUBE_URLS`) と文言に YouTube 前提が残っている
