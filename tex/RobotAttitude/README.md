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

本文の図1と表1は次のコマンドで再現する。出力は乱数種0のロール・ピッチ・傾斜誤差・水平加速度の図と、種0〜9を集計した傾斜RMSE（度）。各行の4値は回転のみの全区間と4〜8秒、並進ありの全区間と4〜8秒の順。

    python3 -m pip install ahrs==0.4.0 imufusion==1.3.4 vqf==2.1.2
    python3 tex/RobotAttitude/code/comparison.py

paired_motion.py は各200 Hz標本での回転・比力の真値から、固定バイアス、バイアスのランダムウォーク、白色計測雑音を含むIMUを生成する。両条件は真の初期姿勢、静止窓のバイアス推定、回転運動、雑音標本を共有する。全方式に加速度を連続供給する。大和らのPLLに基づく試作だけは磁気観測も使い、原著の外乱分類を二値判定に簡略化した。
