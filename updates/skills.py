#!/usr/bin/env python3
"""Названия пройденных этапов Ping2Offer. Запуск на сервере через sudo python3."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import tempfile
import time

ROOT = Path("/opt/ping2offer")

TITLES = [
    ["Модель OSI", "Коммутация и STP"],
    ["Маршрутизация и DHCP", "NAT и фильтрация трафика (ACL)"],
    ["Отказоустойчивость, GRE и IPsec", "Динамическая маршрутизация (OSPF и BGP)", "VRF и VPN"],
    ["Подготовка к собеседованиям"],
]

def prepare(root):
    config, bot = root / 'course.json', root / 'bot.mjs'
    course=json.loads(config.read_text(encoding='utf-8'))
    if [len(s['awards']) for s in course['sprints']] != [2,2,3,1]:
        raise SystemExit('Проверь количество этапов. Файлы не изменены.')
    changes={}
    if [s['awards'] for s in course['sprints']]!=TITLES:
        for s,names in zip(course['sprints'],TITLES):
            s['awards']=names
        changes[config]=json.dumps(course,ensure_ascii=False,indent=2)+'\n'
    edits=[
        ("p.step<N?'Следующая цель: '+stages[p.step].award:'Основная программа пройдена!',",
         "...(done?['','Зачтено']:[]),"),
        ("'',...stages.slice(0,done).map(s=>s.award)", "...stages.slice(0,done).map(s=>'✓ '+s.award)"),
        ("'Получено достижение «'+stages[q.step].award+'»!'", "'✓ Зачтено — '+stages[q.step].award"),
    ]
    text=bot.read_text(encoding='utf-8')
    for before,after in edits:
        if after in text:continue
        if text.count(before)!=1:raise SystemExit('Другая версия bot.mjs. Файлы не изменены.')
        text=text.replace(before,after,1)
        changes[bot]=text
    return changes

def compose(*args, capture=False):
    return subprocess.run(["docker","compose",*args], cwd=ROOT, check=True, text=True,
                          stdout=subprocess.PIPE if capture else None).stdout

def restart(rebuild):
    if rebuild:
        compose("build","bot")
    compose("up","-d","--no-build","--force-recreate","bot")
    for _ in range(25):
        if "Готов к работе" in compose("logs","--tail","30","bot",capture=True):
            return
        time.sleep(1)
    raise RuntimeError("Контейнер не подтвердил готовность. Проверь docker compose logs bot.")

def main():
    if os.geteuid()!=0 or not (ROOT/"compose.yaml").is_file():
        raise SystemExit("Запусти через sudo на сервере с проектом в /opt/ping2offer.")
    changes=prepare(ROOT)
    if not changes:
        print("Обновление уже установлено. Открой профиль через /start.")
        return
    rebuild = ROOT / "bot.mjs" in changes
    compose("exec","-T","bot","node","admin.mjs","backup")
    saved=Path(tempfile.mkdtemp(prefix="ping2offer-skills-",dir=ROOT.parent))
    print("Копия исходников:",saved,flush=True)
    for file in changes:
        shutil.copy2(file,saved/file.name)
    try:
        for file,text in changes.items():
            tmp=saved/("new-"+file.name)
            tmp.write_text(text,encoding="utf-8")
            shutil.copymode(file,tmp)
            os.replace(tmp,file)
        restart(rebuild)
    except (Exception,KeyboardInterrupt):
        print("Возвращаю исходные файлы.",flush=True)
        for file in changes:
            shutil.copy2(saved/file.name,file)
        restart(rebuild)
        raise
    print("Готово. Открой профиль ученика через /start.")

if __name__=="__main__":
    main()
