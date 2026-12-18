"""Render the actual logged positions and measured errors to a silent, 1x MP4."""
import argparse
from functools import lru_cache
import json
from pathlib import Path
import subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from arm import DT, KICK_STEP, PUCK, TIP, links
from experiment import OUT

FPS=20
W,H=1280,720
INK='#17323C'
MUTED='#546D74'
TEAL='#007D77'
ORANGE='#CA632B'
GRID='#D7E2DF'
BONE='#F2F5F0'
PANEL='#FBFCF8'
JP=Path('/usr/share/fonts/opentype/noto')
RUNS=[(1000,'nominal','通常の位置決め','初期位置から部品に近づき、緑の目標へ押し込む。'),
      (1001,'replay','記録した指令を再生','部品を横にずらし、元の速度指令をそのまま再生する。'),
      (1001,'feedback','観測して押し直す','同じ初期位置・外乱で、学習済み方策が速度を選び直す。')]


@lru_cache(maxsize=50)
def font(size,bold):
    return ImageFont.truetype(str(JP/f'NotoSansCJK-{"Bold" if bold else "Regular"}.ttc'),size,index=0)


def label(d,pos,s,size=22,color=INK,bold=False,anchor='lt'):
    d.text(pos,s,font=font(size,bold),fill=color,anchor=anchor)


def circle(d,p,r,fill,outline=None,width=1):
    x,y=p
    d.ellipse((x-r,y-r,x+r,y+r),fill=fill,outline=outline,width=width)


def point(p):
    return (int(172+1080*p[0]),int(406-1080*p[1]))


def base():
    im=Image.new('RGB',(W,H),BONE)
    d=ImageDraw.Draw(im)
    label(d,(48,28),'PHYSICAL AI    /    ロボット模倣学習',19,TEAL,True)
    label(d,(1230,28),'平面シミュレーション   |   等速',18,MUTED,anchor='rt')
    return im


def scene_background(i,rows):
    im=base()
    d=ImageDraw.Draw(im)
    seed,mode,title,desc=RUNS[i]
    label(d,(48,65),f'{i+1:02d}   {title}',40,INK,True)
    d.rounded_rectangle((48,132,770,630),16,fill=PANEL)
    for x in np.arange(-0.1,0.55,0.05):
        px=point((x,0))[0]
        d.line((px,145,px,617),fill=GRID)
    for y in np.arange(-0.20,0.245,0.05):
        py=point((0,y))[1]
        d.line((62,py,755,py),fill=GRID)
    label(d,(67,151),'上面図   /   1マス  50 mm',17,MUTED)
    goal=point(rows[0,5:7])
    circle(d,goal,32,'#CBEEE0',TEAL,3)
    circle(d,goal,13,None,TEAL,2)
    d.line((goal[0]-7,goal[1],goal[0]+7,goal[1]),fill=TEAL,width=2)
    d.line((goal[0],goal[1]-7,goal[0],goal[1]+7),fill=TEAL,width=2)
    d.rounded_rectangle((791,132,1232,630),16,fill='#FFFFFF')
    label(d,(821,163),'評価試行',18,TEAL,True)
    label(d,(1200,163),f'SEED   {seed}',19,MUTED,True,'rt')
    label(d,(821,227),'部品中心から目標まで',20,MUTED)
    label(d,(821,373),'目標誤差の推移',19,INK,True)
    label(d,(1200,373),'0–200 mm',16,MUTED,anchor='rt')
    label(d,(821,564),'橙  部品',19,ORANGE,True)
    label(d,(954,564),'緑  目標',19,TEAL,True)
    label(d,(1085,564),'紺  アーム',19,INK,True)
    label(d,(48,659),desc,25,INK,True)
    return im


def graph_xy(t,error):
    return int(825+373*t/19),int(510-98*min(error,0.2)/0.2)


def run_frame(bg,rows,k,i):
    im=bg.copy()
    d=ImageDraw.Draw(im)
    row=rows[k]
    # Show trajectory but leave the instantaneous external displacement visually distinct.
    split=KICK_STEP if i else len(rows)
    for section in [rows[:min(k+1,split)], rows[split:k+1]]:
        pts=[point(p) for p in section[:,3:5]]
        if len(pts)>1:
            d.line(pts,fill=ORANGE,width=3)
    if i and k>=KICK_STEP:
        d.line([point(rows[KICK_STEP-1,3:5]),point(rows[KICK_STEP,3:5])],fill='#B4434B',width=4)
    elbow,tip=map(point,links(row[1:3]))
    shoulder=point((0,0))
    for a,b in [(shoulder,elbow),(elbow,tip)]:
        d.line([a,b],fill=INK,width=22)
        d.line([a,b],fill='#527783',width=10)
    for p in [shoulder,elbow]:
        circle(d,p,15,INK)
        circle(d,p,6,BONE)
    circle(d,tip,int(1080*TIP),'#94ABB0',INK,3)
    puck=point(row[3:5])
    circle(d,puck,int(1080*PUCK),'#EFA46C',ORANGE,3)
    circle(d,puck,4,ORANGE)
    circle(d,point(row[5:7]),4,TEAL)
    label(d,(821,267),f'{row[9]*1000:5.1f}',57,INK,True)
    label(d,(1033,302),'mm',24,MUTED)
    label(d,(1200,207),f'{row[0]:04.1f} s',18,MUTED,anchor='rt')
    for e in [0.,.1,.2]:
        y=graph_xy(0,e)[1]
        d.line((825,y,1198,y),fill=GRID,width=1)
    y=graph_xy(0,.012)[1]
    d.line((825,y,1198,y),fill='#8CC5AA',width=2)
    series=[graph_xy(r[0],r[9]) for r in rows[:k+1]]
    if len(series)>1:
        d.line(series,fill=TEAL,width=3)
    label(d,(823,517),'0 s',14,MUTED)
    label(d,(1198,517),'19 s',14,MUTED,anchor='rt')
    if i and KICK_STEP<=k<KICK_STEP+28:
        d.rounded_rectangle((65,571,331,612),8,fill='#983D31')
        label(d,(80,579),'外乱   /   横に 30 mm',19,'#FFFFFF',True)
    return im


def card(end,summary):
    im=base()
    d=ImageDraw.Draw(im)
    if not end:
        label(d,(77,138),'卓上アームは、',55,INK,True)
        label(d,(77,213),'ずれた部品を押し直せるか',62,INK,True)
        label(d,(80,348),'2関節アームの接触操作を、教師の操作例から学習する。',29,MUTED)
        d.line((80,418,1200,418),fill=GRID,width=2)
        for j,(a,b) in enumerate([('01','通常の位置決め'),('02','指令の再生'),('03','観測から再推論')]):
            x=80+395*j
            label(d,(x,468),a,26,TEAL,True)
            label(d,(x,523),b,31,INK,True)
    else:
        label(d,(76,113),'未学習の初期配置 60 通りで比較',46,INK,True)
        for j,(mode,name) in enumerate([('nominal','外乱なし'),('replay','外乱あり・指令再生'),('feedback','外乱あり・再推論')]):
            x=76+399*j
            label(d,(x,244),name,26,MUTED,True)
            label(d,(x,314),f"{summary[mode]['success']} / 60",54,TEAL if mode=='feedback' else INK,True)
            label(d,(x,401),'成功試行',21,MUTED)
        d.line((76,479,1200,479),fill=GRID,width=2)
        label(d,(76,516),'成功条件   終了時を含む最後の10観測すべてで、目標誤差が12 mm以内。',24,INK)
        label(d,(76,573),'横ずれ後に観測を更新すると、多くの配置で押し直せた。',28,INK,True)
    return im


def render(path):
    summary=json.loads((OUT/'summary.json').read_text())['conditions']
    cmd=['ffmpeg','-hide_banner','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24',
         '-s',f'{W}x{H}','-r',str(FPS),'-i','-','-an','-c:v','libx264','-threads','2',
         '-preset','veryfast','-crf','21','-pix_fmt','yuv420p','-movflags','+faststart',str(path)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        def hold(img,frames):
            raw=img.tobytes()
            for _ in range(frames):
                proc.stdin.write(raw)
        hold(card(False,summary),4*FPS)
        for i,(seed,mode,_,_) in enumerate(RUNS):
            rows=np.loadtxt(OUT/f'{seed}_{mode}.csv',delimiter=',',skiprows=1)
            bg=scene_background(i,rows)
            for k in range(len(rows)-1):
                hold(run_frame(bg,rows,k,i),round(DT*FPS))
            hold(run_frame(bg,rows,len(rows)-1,i),FPS)
        hold(card(True,summary),7*FPS)
        proc.stdin.close()
        if proc.wait()!=0:
            raise RuntimeError('FFmpeg failed')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    render(parser.parse_args().output)
