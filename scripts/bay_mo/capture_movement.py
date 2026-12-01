"""Render the real motion state machine into an offline animated preview; no desktop capture."""
import base64
import json
import os
from pathlib import Path
import random
import sys

os.environ.setdefault("QT_QPA_PLATFORM","windows")
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from PySide6.QtCore import QBuffer,QIODevice,QPoint,QRect,Qt
from PySide6.QtGui import QColor,QFont,QImage,QPainter,QPen
from PySide6.QtWidgets import QApplication
from apps.bay_mo.art import Art
from apps.bay_mo.model import DEFAULTS
from apps.bay_mo.motion import Bounds,Motion

LABELS={"walk":"Đi dưới đáy","bump":"Cụng cạnh","climb":"Bám leo","slip":"Trượt chân","fall":"Rơi xuống","land":"Tiếp đất","recover":"Quay đầu"}


def main():
    app=QApplication.instance()or QApplication([])
    out=ROOT/"docs/bay-mo";out.mkdir(parents=True,exist_ok=True)
    area=Bounds(14,24,512,300);m=Motion(random.Random(9));m.reset(area,70,50,direction=1)
    art=Art();frames=[];poses={};landed=set();was_recover=False
    for index in range(1400):
        x,y=m.step(.025,area,70,180)
        if m.phase=="land":landed.add(m.direction)
        if was_recover and m.phase=="walk"and landed=={-1,1}:break
        was_recover=m.phase=="recover"
        image=art.render(110,m,DEFAULTS)
        if m.phase not in poses and (m.phase_progress>(.85 if m.phase=="recover"else.35)or m.phase=="walk"):poses[m.phase]=image.copy()
        if index%6:continue
        stage=QImage(540,354,QImage.Format.Format_RGB32);stage.fill(QColor("#f7f4f5"))
        painter=QPainter(stage);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#dacdd2"),1));painter.setBrush(QColor("#fffdfd"));painter.drawRoundedRect(12,22,516,304,10,10)
        painter.setPen(QPen(QColor("#d3b8c3"),1,Qt.PenStyle.DashLine));painter.drawLine(16,124,524,124);painter.drawLine(16,174,524,174)
        painter.drawImage(round(x),round(y),art.render(70,m,DEFAULTS))
        painter.setPen(QColor("#69535c"));painter.setFont(QFont("Segoe UI",10));painter.drawText(QRect(18,328,504,23),Qt.AlignmentFlag.AlignCenter,LABELS[m.phase]);painter.end()
        data=QBuffer();data.open(QIODevice.OpenModeFlag.WriteOnly);stage.save(data,"PNG")
        frames.append({"image":"data:image/png;base64,"+base64.b64encode(bytes(data.data())).decode(),"phase":LABELS[m.phase]})
    assert set(poses)==set(LABELS)and landed=={-1,1}
    sheet=QImage(7*170,210,QImage.Format.Format_RGB32);sheet.fill(QColor("#fff8f6"))
    painter=QPainter(sheet);painter.setFont(QFont("Segoe UI",11));painter.setPen(QColor("#69535c"))
    for index,(key,label)in enumerate(LABELS.items()):
        painter.drawImage(index*170+30,25,poses[key]);painter.drawText(QRect(index*170,157,170,36),Qt.AlignmentFlag.AlignCenter,label)
    painter.end();sheet.save(str(out/"movement-v4-poses.png"))
    html='''<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Bầy Mo — di chuyển V4</title><style>body{margin:0;background:#f7f4f5;color:#58454e;font:16px system-ui;display:grid;place-items:center;min-height:100vh}main{width:min(94vw,600px)}h1{font-size:22px;font-weight:600}p{color:#8d7580;font-size:14px}img{width:100%;border-radius:18px}nav{display:flex;gap:14px;align-items:center;padding:15px 0}button{border:0;border-radius:20px;background:#b76380;color:white;padding:10px 18px;cursor:pointer}input{flex:1;accent-color:#b76380}small{color:#8d7580}</style><main><h1>Mo đi chơi rồi… rơi xuống</h1><p>Đi dưới đáy · cụng cạnh · leo · trượt · rơi · tiếp đất · quay đầu</p><img id="view" alt="Chuyển động thật được mô phỏng từ Bầy Mo"><nav><button id="toggle">Tạm dừng</button><input id="seek" type="range" min="0" value="0"><span id="phase"></span></nav><small>Mô phỏng từ bộ chuyển động của app; không chụp màn hình hay mở camera.</small></main><script>const frames=__FRAMES__;const view=document.querySelector('#view'),seek=document.querySelector('#seek'),phase=document.querySelector('#phase'),button=document.querySelector('#toggle');let index=0,playing=true;seek.max=frames.length-1;const images=frames.map(f=>{const i=new Image();i.src=f.image;return i});function draw(){view.src=images[index].src;seek.value=index;phase.textContent=frames[index].phase}button.onclick=()=>{playing=!playing;button.textContent=playing?'Tạm dừng':'Tiếp tục'};seek.oninput=()=>{index=Number(seek.value);draw()};setInterval(()=>{if(playing){index=(index+1)%frames.length;draw()}},120);draw();</script></html>'''
    (out/"movement-v4.html").write_text(html.replace("__FRAMES__",json.dumps(frames,ensure_ascii=False)),encoding="utf-8")
    print(json.dumps({"frames":len(frames),"phases":len(poses),"both_sides":True}))


if __name__=="__main__":main()
