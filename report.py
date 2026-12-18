"""Print a two-page Japanese report with real trajectories and evaluation metrics."""
import argparse
import json
from pathlib import Path
import numpy as np
from arm import links
from experiment import OUT

TEAL='#00796f'
INK='#163640'
ORANGE='#b95d2e'
GRAY='#668086'


def path(points, color, width):
    values=' '.join(f'{x:.2f},{y:.2f}' for x,y in points)
    return f'<polyline fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round" points="{values}"/>'


def circle(x,y,r,fill,stroke='none',w=1):
    return f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{w}"/>'


def trajectory(rows,k):
    def xy(p):
        return (16+455*p[0],116-455*p[1])
    g=xy(rows[0,5:7])
    pieces=[f'<svg viewBox="0 0 245 218">',circle(*g,16,'#d6ebdd',TEAL,1.6)]
    for section in (rows[:min(62,k+1)],rows[62:k+1]):
        if len(section)>1:
            pieces.append(path([xy(p) for p in section[:,3:5]],ORANGE,2))
    q=rows[k,1:3]
    pts=[xy([0,0])]+[xy(p) for p in links(q)]
    pieces.extend([path(pts,INK,8),*(circle(*p,5,GRAY,INK,1.5) for p in pts),
                   circle(*xy(rows[k,3:5]),12,'#eca16d',ORANGE,1.5),circle(*g,2.7,TEAL),'</svg>'])
    return ''.join(pieces)


def chart(rows_by_mode):
    x=lambda t: 48+590*t/19
    y=lambda mm: 169-149*mm/200
    parts=['<svg viewBox="0 0 663 201" style="display:block;width:100%;font:12px sans-serif" role="img">']
    for mm in (0,50,100,150,200):
        parts.append(path([(48,y(mm)),(638,y(mm))],'#d5e0dc',1))
        parts.append(f'<text x="36" y="{y(mm)+4}" text-anchor="end" fill="{GRAY}">{mm}</text>')
    for t in (0,5,10,15,19):
        parts.append(f'<text x="{x(t)}" y="192" text-anchor="middle" fill="{GRAY}">{t} s</text>')
    parts.append(path([(48,y(12)),(638,y(12))],'#87b88c',1.7))
    parts.append(f'<path d="M{x(6.2)} 13 V169" stroke="{GRAY}" stroke-dasharray="4 4"/>')
    parts.append(f'<text x="{x(6.2)+6}" y="27" fill="{GRAY}">6.2 s　横ずれ</text>')
    for mode,color in [('replay',ORANGE),('feedback',TEAL)]:
        data=rows_by_mode[mode]
        parts.append(path([(x(r[0]),y(1000*r[9])) for r in data],color,3))
    return ''.join(parts)+'</svg>'


def make_report(filename):
    s=json.loads((OUT/'summary.json').read_text())
    runs={m:np.loadtxt(OUT/f'1001_{m}.csv',delimiter=',',skiprows=1) for m in ('feedback','replay')}
    bad=np.loadtxt(OUT/'1050_feedback.csv',delimiter=',',skiprows=1)
    snapshots=''.join(f'<div>{trajectory(runs["feedback"],k)}<strong>{caption}</strong><small>{detail}</small></div>'
                      for k,caption,detail in [(0,'開始　0.0 秒','部品の後方から接近'),(62,'横ずれ　6.2 秒','部品だけが横に30 mm移動'),(190,'終了　19.0 秒','再接触して目標の中へ')])
    bodyrows=''
    for m,title in [('nominal','外乱なし・学習方策'),('replay','外乱あり・指令再生'),('feedback','外乱あり・学習方策')]:
        a=s['conditions'][m]
        bodyrows+=f'<tr><td>{title}</td><td><b>{a["success"]} / {a["n"]}</b></td><td>{a["median_mm"]:.2f} mm</td><td>{a["max_mm"]:.2f} mm</td></tr>'
    def footer(n):return f'<footer><span>Physical AI 応用2　最終課題　｜　卓上部品の位置決め</span><span>{n} / 2</span></footer>'
    link='https://skinny-chord-c58.notion.site/5-ROS-2-2-2-2049a7a1061380fc8928e500eafc57d0'
    html=f"""<!doctype html><html lang="ja"><meta charset="utf-8"><title>卓上アームは、ずれた部品を押し直せるか</title>
    <section><header><span>PHYSICAL AI　/　応用2 最終課題</span><span>設計と実装</span></header>
    <h1>卓上アームは、<br>ずれた部品を押し直せるか</h1>
    <p class="lead">卓上で円形の部品を治具の中心にそろえる作業を想定し、2関節アームに「押して位置を合わせる」操作を模倣学習させた。</p>
    <p class="strip"><b>結果</b>　途中で部品を30 mmずらしても、学習済み方策は未学習の初期配置60通りのうち59通りで、終了時に必要な位置精度を保った。</p>
    <h2>アームと部品が接触する様子</h2><div class="frames">{snapshots}</div>
    <p class="caption">同一試行（seed 1001）の上面図。紺がアーム、橙が部品、緑の点が目標中心。橙の線は部品中心の軌跡。</p>
    <h2>操作例から速度を学ぶ</h2>
    <div class="row"><b>収集</b><span>ルールベースの教師が、部品の後方に回り込み、横のずれを整えてから押す。96配置で各190ステップを記録し、うち48配置に横ずれを加えた。</span></div>
    <div class="row"><b>学習</b><span>各時刻の観測3値（部品から見た先端の前後・左右位置、部品と目標の距離）と教師の先端速度2値を時刻で対応づけた。18,240組を使い、隠れ層32・32のニューラルネットで速度を回帰した。</span></div>
    <div class="row"><b>実行</b><span>0.1秒ごとに現在の部品と目標を基準とする座標系を作り直し、推定した速度を減衰付き逆ヤコビ行列で関節速度に変換する。外乱の時刻や向きは方策へ入力しない。</span></div>
    <p class="caption">第5回で扱った記録・模倣学習・再実行を、自作の平面シミュレータとNumPy推論で実装。教師データは rosbag2 形式（SQLite3・CDR）に保存して読み戻した。ROS 2で状態と指令を配信するノードもコードに含む。今回の測定はPython環境で行った。</p>{footer(1)}</section>
    <section><header><span>PHYSICAL AI　/　応用2 最終課題</span><span>比較実験と考察</span></header>
    <h1 style="font-size:21pt;margin-top:6mm">押し直すには、何を観測する必要があるか</h1>
    <p>学習と分離した60配置（seed 1000–1059）を各条件で使用した。外乱ありの2条件では6.2秒に同じ向きへ部品を30 mm移動させた。「指令再生」には、同じ配置で外乱がなかった試行のワールド座標系の速度列を使用した。</p>
    <h2>終了時の位置精度</h2><table><thead><tr><th>実験条件</th><th>成功 / 試行</th><th>最終誤差の中央値</th><th>最終誤差の最大値</th></tr></thead><tbody>{bodyrows}</tbody></table>
    <p class="caption">1試行は19秒。18.1秒から19.0秒までの10観測すべてで、部品中心と目標中心の距離が12 mm以内なら成功とした。</p>
    <h2>同じ横ずれから分かれた軌跡</h2><div class="fig"><div class="key"><b style="color:#00796f">● 学習方策</b><b style="color:#b95d2e">● 指令再生</b><span>横軸：時間　縦軸：目標誤差（mm）</span></div>{chart(runs)}</div>
    <p class="caption">動画と同じseed 1001。指令再生では先端が部品を押し続けられず、最終誤差は{runs['replay'][-1,9]*1000:.1f} mm。学習方策は部品の現在位置に合わせて押す方向を変え、{runs['feedback'][-1,9]*1000:.1f} mmまで近づいた。</p>
    <h2>失敗した1試行と適用範囲</h2>
    <p>seed 1050では、残り0.9秒時点で誤差が{bad[-10,9]*1000:.1f} mmあり、終了時に{bad[-1,9]*1000:.1f} mmまで縮まった。最後の1点だけなら合格に見えるため、連続した観測で判定する意味がある。</p>
    <p>各リンク長は320 mm。先端と円盤が重なった分だけ円盤を法線方向へ移す準静的モデルで、接触力・滑り・回転は扱わない。平面位置は正確に観測できると仮定した。次の検証では横ずれの時刻・大きさを振り、カメラ推定誤差を加えたときの回復時間を測りたい。</p>
    <p class="refs">参照資料　Physical AI応用2講座「最終課題ガイドライン（12/10版）」／ <a href="{link}">指定教材「知能ロボットシステムエンジニアリング 第5回 ROS 2入門（2/2）」</a>。図・数値は本課題のシミュレーションログから作成。</p>{footer(2)}</section></html>"""
    from pdf_layout import render
    render(html, filename)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    make_report(parser.parse_args().output)
