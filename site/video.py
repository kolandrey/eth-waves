# -*- coding: utf-8 -*-
"""The «Видео» tab: an animated scheme of how each strategy works (owner, 26 Dec 2026: every strategy page except the
lab gets a video illustration). A schematic LONG example drawn step by step on a canvas; no real prices."""
import json

RED, BLUE, GREEN, GRAY = '#f23645', '#2962ff', '#089981', '#8a94a6'
FIVE = [[0, 10], [8, 30], [12, 20], [24, 60], [29, 48], [38, 70]]
FIVE_L = [[8, 30, 'i', RED, 1], [12, 20, 'ii', RED, -1], [24, 60, 'iii', RED, 1], [29, 48, 'iv', RED, -1], [38, 70, 'v', RED, 1]]
# for № 1 and № 2 the five is drawn narrower, so that the inner waves of A and C have room
FIVE1 = [[0, 10], [6, 30], [9, 20], [18, 60], [22, 48], [28, 70]]
FIVE1_L = [[6, 30, 'i', RED, 1], [9, 20, 'ii', RED, -1], [18, 60, 'iii', RED, 1], [22, 48, 'iv', RED, -1], [28, 70, 'v', RED, 1]]
A5 = [[31, 60], [33, 65], [37, 50], [39, 55], [43, 46]]
C5 = [[52, 49], [54, 54], [59, 38], [62, 43], [67, 31]]
ABC_L = [[43, 46, 'A', BLUE, -1], [48, 58, 'B', BLUE, 1], [67, 31, 'C', BLUE, -1]]

# Claude № 1 and № 2 share one picture: five, A-B-C with inner waves, break of C's last bounce
P1 = FIVE1 + A5 + [[48, 58]] + C5 + [[69.5, 43], [72, 55], [75, 50], [85, 80], [88, 72], [97, 95]]
H1 = [{'y': 32.9, 'from': 28, 'x0': 28, 'to': 69.5, 'text': '0,618', 'color': GRAY, 'dash': 1},
      {'y': 43, 'from': 67, 'x0': 62, 'to': 69.5, 'text': 'уровень слома', 'color': GRAY, 'dash': 1},
      {'y': 43, 'from': 69.5, 'x0': 69.5, 'to': 81.7, 'text': 'вход', 'color': BLUE},
      {'y': 30, 'from': 69.5, 'x0': 67, 'to': 81.7, 'text': 'стоп', 'color': RED},
      {'y': 43, 'from': 81.7, 'x0': 69.5, 'text': 'стоп в безубытке', 'color': RED},
      {'y': 70, 'from': 69.5, 'x0': 28, 'text': 'конец пятёрки', 'color': GRAY, 'dash': 1},
      {'y': 91, 'from': 69.5, 'x0': 69.5, 'text': 'цель 100%', 'color': GREEN}]
TAIL1 = [[69.5, '<b>Вход.</b> Цена пробила последний отскок внутри волны C — это слом. Стоп ставим за конец волны C.'],
         [81.7, '<b>Безубыток.</b> Цена прошла конец пятёрки — стоп переносим на цену входа.'],
         [95.4, '<b>Цель.</b> Первая цель — длина пятёрки, отложенная от конца C. Дальше цели 161,8% и 261,8%.']]

P3 = FIVE + [[46, 50], [50, 58], [58, 32.9], [66, 50], [70, 44], [82, 75], [86, 68], [97, 96]]
H3 = [{'y': 32.9, 'from': 38, 'x0': 38, 'to': 58, 'text': 'лимит на 0,618', 'color': BLUE, 'dash': 1},
      {'y': 32.9, 'from': 58, 'x0': 38, 'to': 80, 'text': 'вход', 'color': BLUE},
      {'y': 9, 'from': 38, 'x0': 0, 'to': 80, 'text': 'стоп', 'color': RED},
      {'y': 32.9, 'from': 80, 'x0': 38, 'text': 'стоп в безубытке', 'color': RED},
      {'y': 70, 'from': 38, 'x0': 38, 'text': 'конец пятёрки', 'color': GRAY, 'dash': 1},
      {'y': 92.9, 'from': 58, 'x0': 58, 'text': 'цель 100%', 'color': GREEN}]
TAIL3 = [[58, '<b>Вход.</b> Цена откатила до 0,618 — ордер исполнился. Волны A-B-C и слом здесь не ждём.'],
         [80, '<b>Безубыток.</b> Цена прошла конец пятёрки — стоп переносим на цену входа.'],
         [95.8, '<b>Цель.</b> Первая цель — длина пятёрки от точки входа. Дальше цели 161,8% и 261,8%.']]

SPECS = {
    'claude': {'path': P1, 'cols': [[28, RED], [67, BLUE], [100, GREEN]], 'labels': FIVE1_L + ABC_L, 'hl': H1,
               'caps': [[0, '<b>Шаг 1.</b> Ждём пятёрку волн по тренду: i – ii – iii – iv – v.'],
                        [28, '<b>Шаг 2.</b> Пятёрка закончилась. Ждём откат A-B-C: он должен дойти до 0,618 пятёрки и не уйти ниже её начала.'],
                        [67, '<b>Шаг 3.</b> Волна C дошла до 0,618. Внутри неё видны свои мелкие волны; последний отскок — уровень слома.']] + TAIL1},
    'c2': {'path': P1, 'cols': [[28, RED], [67, BLUE], [100, GREEN]], 'hl': H1,
           'labels': FIVE1_L + ABC_L + [[31, 60, '1', BLUE, -1, 1], [33, 65, '2', BLUE, 1, 1], [37, 50, '3', BLUE, -1, 1], [39, 55, '4', BLUE, 1, 1],
                                        [52, 49, '1', BLUE, -1, 1], [54, 54, '2', BLUE, 1, 1], [59, 38, '3', BLUE, -1, 1], [62, 43, '4', BLUE, 1, 1]],
           'caps': [[0, '<b>Шаг 1.</b> Ждём пятёрку волн по тренду — как в «Claude № 1».'],
                    [28, '<b>Шаг 2.</b> Пятёрка закончилась, ждём откат A-B-C до 0,618. У этой стратегии к откату два дополнительных условия.'],
                    [43, '<b>Условие 2.</b> Волна A сама должна состоять из пяти волн. Можно смотреть на более мелком таймфрейме.'],
                    [67, '<b>Условие 2.</b> И волна C — тоже из пяти волн. Получается откат 5-3-5.'],
                    [67.3, '<b>Условие 1.</b> Размер волны C — от 0,6 до 1,618 размера волны A. Если C намного меньше или больше A — сетап пропускаем.']] + TAIL1},
    'c3': {'path': P3, 'cols': [[38, RED], [58, BLUE], [100, GREEN]], 'labels': FIVE_L, 'hl': H3,
           'caps': [[0, '<b>Шаг 1.</b> Ждём пятёрку волн по тренду: i – ii – iii – iv – v.'],
                    [38, '<b>Шаг 2.</b> Пятёрка закончилась. Сразу ставим лимитный ордер на откате 0,618. Стоп — за началом пятёрки.']] + TAIL3},
    'c5': {'path': P3, 'cols': [[38, RED], [58, BLUE], [100, GREEN]], 'labels': FIVE_L, 'hl': H3,
           'bands': [{'from': 29, 'x1': 0, 'x2': 38, 'y1': 10, 'y2': 30, 'text': 'зона волны 1', 'color': RED}],
           'caps': [[0, '<b>Шаг 1.</b> Ждём пятёрку волн по тренду. Берём только импульс.'],
                    [29, '<b>Проверка импульса.</b> Низ волны 4 выше верха волны 1 — волна 4 не зашла в зону волны 1. Берём. Если зашла — пятёрку пропускаем.'],
                    [38, '<b>Шаг 2.</b> Пятёрка закончилась. Ставим лимитный ордер на откате 0,618. Стоп — за началом пятёрки.']] + TAIL3},
    'c4': {'path': FIVE + [[46, 48], [52, 58], [62, 34], [65.6, 46.3], [69, 56], [73, 46.3], [80, 66], [83, 60], [90, 82], [98, 108]],
           'cols': [[38, RED], [62, BLUE], [100, GREEN]],
           'labels': FIVE_L + [[46, 48, 'A', BLUE, -1], [52, 58, 'B', BLUE, 1], [62, 34, 'C', BLUE, -1]],
           'lines': [{'from': 52, 'p': [38, 70, 79, 34.9], 'color': GREEN, 'text': 'наклонка'}],
           'hl': [{'y': 46.3, 'from': 67.5, 'x0': 65.6, 'to': 73, 'text': 'цена пробития', 'color': GRAY, 'dash': 1},
                  {'y': 46.3, 'from': 73, 'x0': 65.6, 'to': 86.2, 'text': 'вход', 'color': BLUE},
                  {'y': 33, 'from': 73, 'x0': 62, 'to': 86.2, 'text': 'стоп', 'color': RED},
                  {'y': 46.3, 'from': 86.2, 'x0': 65.6, 'text': 'стоп в безубытке', 'color': RED},
                  {'y': 70, 'from': 73, 'x0': 38, 'text': 'конец пятёрки', 'color': GRAY, 'dash': 1},
                  {'y': 106.3, 'from': 73, 'x0': 73, 'text': 'цель 100%', 'color': GREEN}],
           'caps': [[0, '<b>Шаг 1.</b> Ждём пятёрку волн по тренду: i – ii – iii – iv – v.'],
                    [38, '<b>Шаг 2.</b> Пятёрка закончилась. Ждём откат A-B-C.'],
                    [52, '<b>Шаг 3.</b> Проводим наклонку через конец пятёрки и вершину волны B и продлеваем её дальше.'],
                    [62, '<b>Шаг 4.</b> Волна C закончилась. Ждём, когда цена пробьёт наклонку.'],
                    [67.5, '<b>Шаг 5.</b> Наклонка пробита с закреплением: свеча закрылась за линией, а не просто проколола её. Запоминаем цену пробития.'],
                    [73, '<b>Вход.</b> Цена вернулась к цене пробития — это тест. Входим. Стоп — за концом волны C.'],
                    [86.2, '<b>Безубыток.</b> Цена прошла конец пятёрки — стоп переносим на цену входа.'],
                    [97.5, '<b>Цель.</b> Первая цель — длина пятёрки от точки входа. Дальше цели 161,8% и 261,8%.']]},
    'c6': {'path': FIVE + [[46, 48], [52, 58], [62, 34], [65.6, 46.3], [70, 60], [74, 53], [84, 82], [87, 75], [98, 108]],
           'cols': [[38, RED], [62, BLUE], [100, GREEN]],
           'labels': FIVE_L + [[46, 48, 'A', BLUE, -1], [52, 58, 'B', BLUE, 1], [62, 34, 'C', BLUE, -1]],
           'lines': [{'from': 52, 'p': [38, 70, 79, 34.9], 'color': GREEN, 'text': 'наклонка'}],
           'hl': [{'y': 46.3, 'from': 65.6, 'x0': 65.6, 'to': 77.4, 'text': 'вход', 'color': BLUE},
                  {'y': 33, 'from': 65.6, 'x0': 62, 'to': 77.4, 'text': 'стоп', 'color': RED},
                  {'y': 46.3, 'from': 77.4, 'x0': 65.6, 'text': 'стоп в безубытке', 'color': RED},
                  {'y': 70, 'from': 65.6, 'x0': 38, 'text': 'конец пятёрки', 'color': GRAY, 'dash': 1},
                  {'y': 106.3, 'from': 65.6, 'x0': 65.6, 'text': 'цель 100%', 'color': GREEN}],
           'caps': [[0, '<b>Шаг 1.</b> Ждём пятёрку волн по тренду: i – ii – iii – iv – v.'],
                    [38, '<b>Шаг 2.</b> Пятёрка закончилась. Ждём откат A-B-C.'],
                    [52, '<b>Шаг 3.</b> Проводим наклонку через конец пятёрки и вершину волны B и продлеваем её дальше.'],
                    [62, '<b>Шаг 4.</b> Волна C закончилась. Ждём, когда цена пересечёт наклонку.'],
                    [65.6, '<b>Вход.</b> Цена пересекла наклонку — входим сразу, не ждём ни закрепления, ни теста. Стоп — за концом волны C.'],
                    [77.4, '<b>Безубыток.</b> Цена прошла конец пятёрки — стоп переносим на цену входа.'],
                    [97.5, '<b>Цель.</b> Первая цель — длина пятёрки от точки входа. Дальше цели 161,8% и 261,8%.']]},
    'c7': {'path': FIVE + [[46, 50], [50, 57], [60, 30], [67, 46], [71, 40], [82, 74], [86, 67], [97, 92]],
           'cols': [[38, RED], [60, BLUE], [100, GREEN]], 'labels': FIVE_L,
           'bands': [{'from': 29, 'x1': 0, 'x2': 38, 'y1': 10, 'y2': 30, 'text': 'зона волны 1', 'color': RED}],
           'hl': [{'y': 30, 'from': 38, 'x0': 8, 'to': 60, 'text': 'лимит: волна 1', 'color': BLUE, 'dash': 1},
                  {'y': 30, 'from': 60, 'x0': 8, 'to': 80.7, 'text': 'вход', 'color': BLUE},
                  {'y': 19, 'from': 38, 'x0': 12, 'to': 80.7, 'text': 'стоп', 'color': RED},
                  {'y': 30, 'from': 80.7, 'x0': 8, 'text': 'стоп в безубытке', 'color': RED},
                  {'y': 70, 'from': 38, 'x0': 38, 'text': 'конец пятёрки', 'color': GRAY, 'dash': 1},
                  {'y': 90, 'from': 60, 'x0': 60, 'text': 'цель 100%', 'color': GREEN}],
           'caps': [[0, '<b>Шаг 1.</b> Ждём пятёрку волн по тренду. Берём только импульс.'],
                    [29, '<b>Проверка импульса.</b> Низ волны 4 выше верха волны 1 — волна 4 не зашла в зону волны 1. Берём. Если зашла — пятёрку пропускаем.'],
                    [38, '<b>Шаг 2.</b> Пятёрка закончилась, пошла коррекция. Ставим лимитный ордер на вершину волны 1. Стоп — за концом волны 2.'],
                    [60, '<b>Вход.</b> Коррекция дошла до вершины волны 1 — ордер исполнился.'],
                    [80.7, '<b>Безубыток.</b> Цена прошла конец пятёрки — стоп переносим на цену входа.'],
                    [96.1, '<b>Цель.</b> Первая цель — длина пятёрки от точки входа. Дальше цели 161,8% и 261,8%.']]},
    'c8': {'path': FIVE + [[46, 50], [50, 58], [58, 40], [66, 54], [70, 48], [82, 78], [86, 71], [97, 103]],
           'cols': [[38, RED], [58, BLUE], [100, GREEN]], 'labels': FIVE_L,
           'hl': [{'y': 40, 'from': 38, 'x0': 38, 'to': 58, 'text': 'лимит на 0,5', 'color': BLUE, 'dash': 1},
                  {'y': 40, 'from': 58, 'x0': 38, 'to': 78.8, 'text': 'вход', 'color': BLUE},
                  {'y': 9, 'from': 38, 'x0': 0, 'to': 78.8, 'text': 'стоп', 'color': RED},
                  {'y': 40, 'from': 78.8, 'x0': 38, 'text': 'стоп в безубытке', 'color': RED},
                  {'y': 70, 'from': 38, 'x0': 38, 'text': 'конец пятёрки', 'color': GRAY, 'dash': 1},
                  {'y': 100, 'from': 58, 'x0': 58, 'text': 'цель 100%', 'color': GREEN}],
           'caps': [[0, '<b>Шаг 1.</b> Ждём пятёрку волн по тренду: i – ii – iii – iv – v.'],
                    [38, '<b>Шаг 2.</b> Пятёрка закончилась. Сразу ставим лимитный ордер на откате 0,5 — на середине пятёрки. Стоп — за началом пятёрки.'],
                    [58, '<b>Вход.</b> Цена откатила до 0,5 — ордер исполнился. Волны A-B-C и слом здесь не ждём.'],
                    [78.8, '<b>Безубыток.</b> Цена прошла конец пятёрки — стоп переносим на цену входа.'],
                    [96, '<b>Цель.</b> Первая цель — длина пятёрки от точки входа. Дальше цели 161,8% и 261,8%.']]},
    'c9': {'path': FIVE + [[46, 50], [50, 58], [60, 22.8], [67, 42], [71, 35], [82, 72], [86, 64], [97, 86]],
           'cols': [[38, RED], [60, BLUE], [100, GREEN]], 'labels': FIVE_L,
           'hl': [{'y': 22.8, 'from': 38, 'x0': 38, 'to': 60, 'text': 'лимит на 0,786', 'color': BLUE, 'dash': 1},
                  {'y': 22.8, 'from': 60, 'x0': 38, 'to': 81.4, 'text': 'вход', 'color': BLUE},
                  {'y': 9, 'from': 38, 'x0': 0, 'to': 81.4, 'text': 'стоп', 'color': RED},
                  {'y': 22.8, 'from': 81.4, 'x0': 38, 'text': 'стоп в безубытке', 'color': RED},
                  {'y': 70, 'from': 38, 'x0': 38, 'text': 'конец пятёрки', 'color': GRAY, 'dash': 1},
                  {'y': 82.8, 'from': 60, 'x0': 60, 'text': 'цель 100%', 'color': GREEN}],
           'caps': [[0, '<b>Шаг 1.</b> Ждём пятёрку волн по тренду: i – ii – iii – iv – v.'],
                    [38, '<b>Шаг 2.</b> Пятёрка закончилась. Сразу ставим лимитный ордер на глубоком откате 0,786. Стоп — за началом пятёрки.'],
                    [60, '<b>Вход.</b> Цена откатила до 0,786 — ордер исполнился. Стоп совсем рядом, за началом пятёрки.'],
                    [81.4, '<b>Безубыток.</b> Цена прошла конец пятёрки — стоп переносим на цену входа.'],
                    [95.4, '<b>Цель.</b> Первая цель — длина пятёрки от точки входа. Дальше цели 161,8% и 261,8%.']]},
}

JS = r"""
(function(){var S=%s,c=document.getElementById('vid'),cap=document.getElementById('vcap'),re=document.getElementById('vre'),pa=document.getElementById('vpa');
if(!c||!c.getContext)return;var g=c.getContext('2d'),x=0,hold=0,last=0,ci=-1,run=false,started=false,W=0,H=0;
function v(n){return getComputedStyle(document.documentElement).getPropertyValue(n).trim()}
function size(){var w=c.clientWidth;if(!w)return false;var d=window.devicePixelRatio||1;W=w;H=Math.round(w*(w<560?0.72:0.56));c.style.height=H+'px';c.width=W*d;c.height=H*d;g.setTransform(d,0,0,d,0,0);return true}
function yAt(t){var p=S.path;for(var i=1;i<p.length;i++)if(t<=p[i][0]){var a=p[i-1],b=p[i];return a[1]+(b[1]-a[1])*(t-a[0])/(b[0]-a[0])}return p[p.length-1][1]}
function draw(){if(!W&&!size())return;var sm=W<560,PL=10,PR=sm?92:132,PT=16,PB=14,f=sm?11:13,ink=v('--ink'),line=v('--line');
 function X(t){return PL+t/100*(W-PL-PR)}function Y(y){return H-PB-y/116*(H-PT-PB)}
 g.clearRect(0,0,W,H);g.fillStyle=v('--card');g.fillRect(0,0,W,H);g.lineWidth=1;g.strokeStyle=line;g.setLineDash([]);
 for(var i=1;i<6;i++){g.beginPath();g.moveTo(PL,Y(i*20));g.lineTo(W-PR,Y(i*20));g.stroke()}
 (S.bands||[]).forEach(function(b){if(x<b.from)return;g.globalAlpha=.13;g.fillStyle=b.color;g.fillRect(X(b.x1),Y(b.y2),X(b.x2)-X(b.x1),Y(b.y1)-Y(b.y2));g.globalAlpha=1;
  g.fillStyle=b.color;g.font='600 '+f+'px system-ui,sans-serif';g.textAlign='right';g.fillText(b.text,X(b.x2)-5,Y(b.y2)+f+4)});
 (S.hl||[]).forEach(function(h){if(x<h.from||(h.to!=null&&x>=h.to))return;g.strokeStyle=h.color;g.lineWidth=h.dash?1.2:2;g.setLineDash(h.dash?[5,4]:[]);
  g.beginPath();g.moveTo(X(h.x0),Y(h.y));g.lineTo(W-PR+4,Y(h.y));g.stroke();g.setLineDash([]);g.fillStyle=h.color;g.font='600 '+f+'px system-ui,sans-serif';g.textAlign='left';g.fillText(h.text,W-PR+8,Y(h.y)+4)});
 (S.lines||[]).forEach(function(l){if(x<l.from)return;var p=l.p;g.strokeStyle=l.color;g.lineWidth=2;g.beginPath();g.moveTo(X(p[0]),Y(p[1]));g.lineTo(X(p[2]),Y(p[3]));g.stroke();
  g.fillStyle=l.color;g.font='600 '+f+'px system-ui,sans-serif';g.textAlign='left';g.fillText(l.text,X(p[2])+4,Y(p[3])+4)});
 var p=S.path;g.lineWidth=sm?2.2:2.8;g.lineJoin='round';g.lineCap='round';
 for(var i=1;i<p.length;i++){var a=p[i-1],b=p[i];if(x<=a[0])break;var e=x<b[0]?[x,yAt(x)]:b,col=ink;for(var k=0;k<S.cols.length;k++)if(b[0]<=S.cols[k][0]){col=S.cols[k][1];break}
  g.strokeStyle=col;g.beginPath();g.moveTo(X(a[0]),Y(a[1]));g.lineTo(X(e[0]),Y(e[1]));g.stroke()}
 (S.labels||[]).forEach(function(l){if(x<l[0])return;var s=l[5]?f-1:f+3;g.font=(l[5]?'600 ':'700 ')+s+'px system-ui,sans-serif';g.fillStyle=l[3];g.textAlign='center';g.fillText(l[2],X(l[0]),Y(l[1])+(l[4]>0?-8:s+6))});
 g.fillStyle=ink;g.beginPath();g.arc(X(x),Y(yAt(x)),sm?4:5,0,7);g.fill()}
function step(t){if(!run)return;var dt=last?Math.min(.25,(t-last)/1000):0;last=t;
 if(hold>0)hold-=dt;else{x+=dt*8;var n=S.caps[ci+1];if(n&&x>=n[0]){ci++;x=Math.max(n[0],0);cap.innerHTML=n[1];hold=ci?3.4:1.4}}
 if(x>=100){x=100;run=false;pa.style.display='none';re.textContent='▶ Смотреть ещё раз'}
 draw();if(run)requestAnimationFrame(step)}
function play(){if(!size())return;started=true;x=0;ci=-1;hold=0;last=0;run=true;pa.style.display='';pa.textContent='Пауза';re.textContent='⟲ Сначала';requestAnimationFrame(step)}
re.onclick=play;pa.onclick=function(){if(x>=100)return;run=!run;pa.textContent=run?'Пауза':'Дальше';if(run){last=0;requestAnimationFrame(step)}};
window.addEventListener('resize',function(){if(size())draw()});
if('IntersectionObserver' in window)new IntersectionObserver(function(e){if(e[0].isIntersecting&&!started)play()},{threshold:.3}).observe(c);else play();
})();
"""


COMMON = 'Безубыток — когда цена прошла конец пятёрки. Цели — 100%, 161,8% и 261,8% длины пятёрки. Сделки, где до стопа меньше 0,3% от цены входа, не берём.'
# owner, 26 Dec 2026: a short text description of the strategy under the video. Keep it short.
DESC = {
    'claude': 'Пятёрка волн, затем откат A-B-C до 0,618. Вход — на сломе последнего отскока внутри волны C. Стоп — за концом C.',
    'c2': 'Как № 1, плюс два условия к откату: волна C размером от 0,6 до 1,618 волны A, а волны A и C сами состоят из пяти волн (5-3-5).',
    'c3': 'Пятёрка волн — и сразу лимитный ордер на откате 0,618. Стоп — за началом пятёрки. Волны A-B-C и слом не ждём.',
    'c4': 'Пятёрка, откат A-B-C, наклонка через конец пятёрки и вершину B. Ждём пробитие наклонки с закреплением, затем возврат к цене пробития — там вход. Стоп — за концом C.',
    'c5': 'Как № 3, но берём только импульсы: волна 4 не заходит в зону волны 1.',
    'c6': 'Как № 4, но без ожидания: вход сразу, как только цена пересекла наклонку. Стоп — за концом C.',
    'c9': 'Как № 3, но лимитный ордер стоит на глубоком откате 0,786 пятёрки вместо 0,618. Стоп — за началом пятёрки.',
    'c8': 'Как № 3, но лимитный ордер стоит на откате 0,5 пятёрки вместо 0,618. Стоп — за началом пятёрки.',
    'c7': 'Пятёрка-импульс (волна 4 не заходит в зону волны 1), затем коррекция. Лимитный ордер на экстремуме волны 1 этой пятёрки (в пятёрке вверх — её вершина). Стоп — за концом волны 2.',
}


def video_tab(who):
    if who not in SPECS:
        return None
    b = 'font:inherit;font-weight:600;padding:8px 16px;border-radius:999px;border:1px solid var(--line);background:var(--card);color:var(--ink);cursor:pointer'
    return ('<article class="card plain"><h3>Как работает стратегия</h3><p class="lead">Схема на примере лонга, для шорта всё зеркально. Цены условные.</p>'
            '<canvas id="vid" style="width:100%;max-width:920px;display:block;border-radius:10px;border:1px solid var(--line)"></canvas>'
            '<p id="vcap" style="min-height:4.4em;font-size:17px;line-height:1.4;margin:14px 0 10px;max-width:920px"></p>'
            '<p><button id="vre" style="' + b + '">⟲ Сначала</button> <button id="vpa" style="' + b + '">Пауза</button></p></article>'
            '<article class="card plain"><h3>Кратко</h3><p class="lead" style="max-width:920px">' + DESC[who] + '</p><p class="note" style="max-width:920px">' + COMMON + '</p></article>'
            '<script>' + JS % json.dumps(SPECS[who], ensure_ascii=False) + '</script>')
