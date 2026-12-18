# 卓上アームは、ずれた部品を押し直せるか

Physical AI 応用2 最終課題。卓上の円形部品を2関節アームで目標へ押す。学習した方策に現在の部品位置を与え直すことが、外乱後の回復にどう影響するかを調べた。

## 実測結果

学習はseed 0–95、評価はseed 1000–1059。各条件60試行、1試行19秒。18.1秒から19.0秒までの10観測すべてで中心間誤差12 mm以内を成功とする。

| 条件 | 成功 | 最終誤差中央値 |
|---|---:|---:|
| 外乱なし・学習方策 | 60/60 | 4.99 mm |
| 外乱あり・通常試行の速度を再生 | 0/60 | 62.76 mm |
| 外乱あり・学習方策を毎ステップ実行 | 59/60 | 4.99 mm |

seed 1050は最後の1時点だけ12 mm以内に入り、連続条件を満たさなかった。外乱の大きさと時刻は学習時と同じ。未知の外乱分布での評価は今後の課題。

## 再現（Linux、Python 3.12）

リポジトリ直下で実行する。再学習なしでも同梱済みモデル・ログを読める。図と動画の再生成にはOSパッケージのFFmpegとNoto Sans CJK（Debian/Ubuntuでは ffmpeg、fonts-noto-cjk）が必要。

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -c "from experiment import evaluate; print(evaluate())"
```

学習からやり直す場合、次のコマンドで教師データの収集、rosbag2形式への書き出し・読み戻し、学習、全条件評価を行う。既存の results 内の該当結果を再生成する。

```sh
OPENBLAS_NUM_THREADS=1 python experiment.py
python movie.py PAI_Push_Demo.mp4
python report.py report.pdf
```

動画は1280×720、20 fps、71秒、等速。0:04に通常条件、0:24に外乱と指令再生、0:44に同じ外乱での再推論、1:04に集計が始まる。動画は実行ログの時刻・関節角・物体位置から描画する。

## 講義との対応・独自部分

第5回「ROS 2入門（2/2）」のデータ収集 → 模倣学習 → シミュレーションでの実行を基に、接触押し操作と対照実験を設計した。教師は手動操作を模した幾何学制御器。部品から目標方向を見た局所座標系で学習する。推論に教師の出力・外乱時刻・seedは使わない。学習時の96試行のうち奇数seedの48試行に外乱を加えた。

- arm.py — 2リンクの順・逆運動学、減衰付き最小二乗による速度制御、準静的な円と円の接触、教師方策、評価試行。
- recording.py — geometry_msgs/msg/Vector3 のCDRペイロードをSQLite3に保存し、観測と行動を同じシミュレーション時刻で取り出す。
- experiment.py / policy.py — 観測を標準化し、3→32→32→2のtanhネットワークを教師あり学習。NumPyで重みを読み、毎ステップ速度を推論する。指令再生には、同一seedの外乱なし試行のワールド座標速度を使う。
- movie.py / report.py / pdf_layout.py — CSV・集計ファイルから動画とPDFを作る。
- ros2_live.py — ROS 2環境向けの任意の実行入口。

ROS 2 / Gazebo / LeRobotによる実行は今回の検証範囲外。実測値は同梱のPythonシミュレータによる。物体と目標の位置は真値を使用し、把持、接触力、滑り摩擦、回転、画像認識はモデル化していない。

## ログと学習済み重み

| パス | 内容 |
|---|---|
| results/demonstrations/ | rosbag2 SQLite3 + metadata.yaml。各トピック18,240件。1試行は190時刻、seed昇順 |
| results/policy.npz | 標準化定数、3層分の重み・バイアス |
| results/summary.json / evaluation.csv | 全条件集計と180試行の個別結果 |
| results/1000_nominal.csv | 動画の外乱なし試行 |
| results/1001_replay.csv / 1001_feedback.csv | 動画の対照試行。開始位置と外乱が共通 |
| results/1050_feedback.csv | 連続条件を満たさなかった試行 |

教師bagの /push/observation は (先端の前後オフセット m, 左右オフセット m, 残り距離 m)。/push/command は (前後速度 m/s, 左右速度 m/s, 0)。各組のタイムスタンプは一致し、周期は100 ms。評価CSVは先頭行に単位付きの列名を持つ。contact_next=1は直後の積分で先端が部品を押したことを示す。最終行の速度・接触フラグは終端を表すゼロ。

## ROS 2 Humble 環境で確認する場合

講義のHumble環境でsqlite3ストレージプラグイン、geometry_msgs、rclpy、NumPyを利用する。ROSのPython環境で実行するため、上記の3.12仮想環境とは別の端末で行う。オフラインのデータ読み戻しと学習・評価は動作確認済み。以下のROS CLIとネイティブノードはこの制作環境では未実行。

```sh
source /opt/ros/humble/setup.bash
ros2 bag info results/demonstrations
ros2 bag play results/demonstrations
```

再生中に別のHumble端末で `ros2 topic echo /push/observation --once` を実行すると観測を確認できる。学習済みモデルを使ってライブ試行を実行する場合はbag再生を終了し、リポジトリ直下で次を実行する。

```sh
python3 ros2_live.py --seed 1001 --kick
```

ライブ試行は観測と行動のほか /push/puck、/push/goal（Point）、/push/joint_angles（Vector3、x・yは関節角rad）を配信し、約19秒で終了する。ライブ試行を記録するには別のHumble端末で先に次を実行し、ノード終了後にCtrl+Cで保存する。出力先には新しいディレクトリ名を使う。

```sh
ros2 bag record -o push_run /push/observation /push/command /push/puck /push/goal /push/joint_angles
```

## 参照

[知能ロボットシステムエンジニアリング 第5回 ROS 2入門（2/2）](https://skinny-chord-c58.notion.site/5-ROS-2-2-2-2049a7a1061380fc8928e500eafc57d0)
