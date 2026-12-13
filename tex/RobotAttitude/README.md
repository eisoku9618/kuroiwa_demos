# 6軸IMUの姿勢推定：6方式の性能と調整

リポジトリのルートから実行する。[共通の出版手順](../../tools/publishing/README.md)で依存ツールを用意する。

    python3 tools/publishing/publish.py tex/RobotAttitude/attitude.tex /tmp/robot-attitude-site

出力先は新規か空のディレクトリを指定する。PDFとHTMLはローカルで読める。HTMLを移す際は画像・数式フォントを含む出力一式をコピーする。

## 図と数値例の再現

確認環境はPython 3.12、NumPy 2.3.5、SciPy 1.17.0、Matplotlib 3.10.8。関節・接触・IMUの実測ログは含まない。

    python3 tex/RobotAttitude/code/generate_figures.py
    python3 tex/RobotAttitude/code/diagrams.py
    python3 tex/RobotAttitude/code/sequence.py

最初のスクリプトは一軸の解析図・数値積分と信号経路図を生成し、Riccati残差、定常ゲインと極、離散ゲイン、右誤差の重力ヤコビアンを検査する。二番目は座標図と判定フローを描く。三番目は10個の固定乱数種で同一の三次元合成IMU系列を二通りのPIに入力し、種ごとの傾斜RMSEと最大値を度で表示する。荷重は雑音付きの合成信号で、姿勢真値は評価にのみ使う。この比較は共通ゲートを検討するための補足実験である。

冒頭の6方式比較は次のコマンドで再現する。乱数種0の図と10系列の区間別RMSEを生成する。

    python3 -m pip install ahrs==0.4.0 imufusion==1.3.4 vqf==2.1.2
    python3 tex/RobotAttitude/code/comparison.py
