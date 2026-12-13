# IMU姿勢推定の設計と性能比較

リポジトリのルートから実行する。[共通の出版手順](../../tools/publishing/README.md)で依存ツールを用意する。

    python3 tools/publishing/publish.py tex/RobotAttitude/attitude.tex /tmp/robot-attitude-site

出力先は新規か空のディレクトリを指定する。PDFとHTMLはローカルで読める。HTMLを移す際は画像・数式フォントを含む出力一式をコピーする。

## 図と数値例の再現

確認環境はPython 3.12、NumPy 2.3.5、SciPy 1.17.0、Matplotlib 3.10.8。関節・接触・IMUの実測ログは含まない。

    python3 tex/RobotAttitude/code/generate_figures.py
    python3 tex/RobotAttitude/code/diagrams.py
    python3 tex/RobotAttitude/code/sequence.py

最初のスクリプトは一軸の解析図・数値積分と信号経路図を生成し、Riccati残差、定常ゲインと極、離散ゲイン、右誤差の重力ヤコビアンを検査する。二番目は座標図と判定フローを描く。三番目は10個の固定乱数種で同一の三次元合成IMU系列を二通りのPIに入力し、種ごとの傾斜RMSEと最大値を度で表示する。荷重は雑音付きの合成信号で、姿勢真値は評価にのみ使う。この比較は共通ゲートを検討するための補足実験である。

本文の図1と表1は次のコマンドで再現する。図は乱数種0の適応版のロール・ピッチ・傾斜誤差・水平加速度と、比力ノルムの変化・重みの時系列。表の元となる端末出力は、標準設定（baseline）とノルム適応版（weighted）各7方式の傾斜RMSE（度）。各行は回転のみ、並進ありの順に、全区間（2〜12秒）、加速に対応する4〜8秒、その後の8〜12秒の3値ずつを示す。乱数種0〜9の二乗誤差をプールする。

    python3 -m pip install ahrs==0.4.0 imufusion==1.3.4 vqf==2.1.2
    python3 tex/RobotAttitude/code/comparison.py

paired_motion.py は各200 Hz標本での回転・比力の真値から、固定バイアス、バイアスのランダムウォーク、白色計測雑音を含むIMUを生成する。両条件は真の初期姿勢、静止窓のバイアス推定、回転運動、雑音標本を共有する。全方式に加速度を連続供給する。大和らのPLLに基づく試作だけは磁気観測も使い、原著の外乱分類を二値判定に簡略化した。

## 四元数での追加比較

    python3 tex/RobotAttitude/code/quaternion_audit.py --output /tmp/robot-quaternion-audit

通常軌道とピッチ90度で機体長手軸を360度回す軌道について、全方式の四元数成分、傾斜誤差、SO(3)測地距離の図と scores.csv を生成する。MEKF calibrated は生成器の白色雑音と初期バイアス平均の不確かさからQ/R/P0を構成する。並進加速度のモデル化は含まない。従来の図表は再現性のため保持する。9軸PLLは別枠の参考値である。

追加の `MEKF gated` は物理単位で校正した共分散からNISを計算し、自由度2のカイ二乗分布の99%点で棄却する。CIは `--seeds 10 --seed-start 10` を用い、`quaternion-audit` アーティファクトに図とCSVを保存する。初期方位が既知の合成試験であり、実機での再捕捉性能を保証するものではない。

追加条件 `residual10` は並進加速度の10%を残す簡易補償誤差、`norm_preserving` は見掛けの鉛直を6秒間で5度傾ける持続外乱。`MEKF soft` はNISに応じて観測分散を拡大する試作であり、硬い棄却とは異なる。`recovery` 区間は後者では外乱持続中なので回復を意味しない。

## 外乱判定を揃えた比較

    python tex/RobotAttitude/code/fair_benchmark.py --output /tmp/fair-benchmark --seeds 3 --seed-start 20

全6軸方式の個別機能ありと共通観測マスク（ジャイロ単独予測に対し1/3/10度）を比較する。共通条件ではFusion固有の角度棄却とMEKFのNISを併用しない。VQFのバイアス推定あり（0.5秒と3秒）、Fusionのバイアス補償、Madgwickの既定ゲイン、ジャイロのみを別方式として記録する。60秒のドリフトと初期姿勢誤差あり/なしの試験も加える。独立した乱数種20～22を使用する予備試験で、閾値は調整せず全条件を表示する。出力はfair_scores.csvと四元数測地距離のRMSE比較図、CIのfair-benchmarkアーティファクト。nativeは個別の棄却・設定を許す条件であって全方式の公式既定値を意味しない。共通マスクの採用率は外部判定のみの値である。

### ノミナル加速度の差し引きと重力ノルム判定

公平比較の旧native条件は補償後の残差に対してもノルム重みを与えていなかった。追加のnorm条件では、未正規化の補償後比力から既存の因果的なノルム重みを計算し、全方式へ渡す。MEKF NISはこの重みとNISを併用する。perfect_compensationは生比力から理想ノミナル信号を引く対照、residual10はその90%のみを引く条件、unexpectedはノミナルを除去した上で未モデル化の斜め加速度（0.08g水平、0.12g鉛直）と小さな水平加速度（0.02g）を残す条件。ノミナル信号は合成真値から作った理想化した代用品で、関節エンコーダ・接触による実際の運動学補償ではない。norm条件のmean_external_weightは棄却率ではなく重みの平均。ノルムがgに一致しても方向が正しいとは限らないため、ノルム一定外乱も維持する。旧CIの結果は追加条件の実行結果ではない。
