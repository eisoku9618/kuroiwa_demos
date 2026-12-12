# カルマンフィルタの出版手順

日本語の原稿は `kf.tex` とそこから読み込むファイルで管理する。PDF、HTML、翻訳、図の SVG、レビュー結果は Git に加えない。

## Actions の出力

- `kalman-filter` を展開し、`index.html` を開く。日本語 PDF は従来どおり `kf.pdf`。数式は KaTeX、図は原稿の TikZ を XeLaTeX で組版した SVG。フォントも同梱する。
- `kalman-review` にはファイル名と行番号を含む `review.txt` が入る。指摘は Actions の警告にも表示する。PR では原稿を読み込み順にたどり、見出し直後に説明なく置かれた式や、添字付き記号が初めて等号の右辺に現れる箇所を探す。添字や式のすべてを解釈するものではない。意図した導入を含むため、警告の採否は執筆者が判断する。
- 公開先はこのリポジトリの GitHub Pages のルート。Settings → Pages → Source を GitHub Actions に設定する。既定ブランチへの対象ファイルの push、または既定ブランチでの手動実行時にのみ公開する。PR と作業ブランチは成果物の生成までとする。

## 任意の AI 機能

既定ブランチの公開時に限り、Actions Secret `KALMAN_OPENAI_API_KEY` があれば OpenAI Responses API に原稿を送る。利用料が発生する。既定は `gpt-5-mini`。Actions Variable `KALMAN_MODEL` で構造化出力と reasoning effort の low に対応したモデルを指定できる。

- [Google Technical Writing](https://developers.google.com/tech-writing/two/large-docs) の段階的な説明の考え方に沿って、目的、用語の初出、仮定の変更、章のつながり、式変形の飛躍を通読して点検する。AI が実行されなかった場合もレポートに明記する。
- 英語と簡体字中国語の HTML と PDF を同じ成果物と Pages に加える。翻訳版の PDF は HTML から印刷するため、原稿と改ページが異なる。図は原図に翻訳した凡例を添える。数式・参照の位置を表すマーカーを照合し、訳文はテキストとして挿入する。モデルに TeX や HTML を生成・実行させない。
- キーがない場合は日本語版と規則による点検だけを実行する。翻訳に失敗した場合は警告を出して日本語版のみを生成する。Pages には毎回、その実行で生成した版だけが残る。

## 検証

リポジトリのルートで次を実行する。依存パッケージは `.github/workflows/kalman-filter.yml` を参照。出力には空の一時ディレクトリを使う。

```sh
make -C tex KalmanFilter/kf.tex
python3 tex/KalmanFilter/codes/check_derivation.py
python3 -m unittest discover -s tex/KalmanFilter/ci
out=$(mktemp -d)
python3 tex/KalmanFilter/ci/review.py "$out/review.txt"
python3 tex/KalmanFilter/ci/publish.py "$out/site"
```
