#!/usr/bin/env python3
"""Регистрация в Ping2Offer по нику Telegram. Запуск на сервере через sudo python3."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import tempfile
import time

ROOT = Path("/opt/ping2offer")
EDITS = {
  "bot.mjs": [
    [
      "import {stages,N,board,label,award,move} from './db.mjs'\n",
      "import {stages,N,board,label,award,move} from './db.mjs'\nimport {randomUUID} from 'node:crypto'\n"
    ],
    [
      "const safeAlias=s=>/^[\\p{L}\\p{N}][\\p{L}\\p{N} ._–-]{0,30}$/u.test(s)\n",
      "function telegramAlias(d,from){\n  const taken=new Set(d.all('SELECT alias FROM people WHERE id<>?',from.id)\n    .map(q=>q.alias.normalize('NFKC').toLowerCase()))\n  const free=name=>!taken.has(name.normalize('NFKC').toLowerCase())\n  if(/^[a-zA-Z0-9_]{1,32}$/.test(from.username||'')&&free('@'+from.username))return '@'+from.username\n  // Only use the first name, never the surname, phone or numeric Telegram ID.\n  const raw=clean(from.first_name||'').normalize('NFKC')\n  const sensitive=/[@:/]|\\w\\.\\w/u.test(raw)||raw.replace(/\\D/g,'').length>=7\n  const name=sensitive?'':raw.replace(/[^\\p{L}\\p{M}\\p{N} '’–-]/gu,'').trim()\n  const base=/\\p{L}/u.test(name)?Array.from(name).slice(0,24).join('').trim():'Ученик'\n  if(free(base))return base\n  for(let i=2;;i++){\n    const alias=base+' ('+i+')'\n    if(free(alias))return alias\n  }\n}\n"
    ],
    [
      "      return say('Группа «'+(m.chat.title||chat)+'» ('+chat+'). Отправить карту с псевдонимами и текущими этапами? Если карта уже есть, будет создана новая копия.',[[btn('Опубликовать карту','link:'+chat+':'+m.message_id)],back])\n",
      "      return say('Группа «'+(m.chat.title||chat)+'» ('+chat+'). Отправить карту с никами или именами учеников и текущими этапами? Если карта уже есть, будет создана новая копия.',[[btn('Опубликовать карту','link:'+chat+':'+m.message_id)],back])\n"
    ],
    [
      "    const form=type=>flow.set(id,{type,expires:Date.now()+600000})\n",
      "    const form=type=>flow.set(id,{type,expires:Date.now()+600000})\n    function identityPreview(){\n      const alias=telegramAlias(d,from)\n      const nonce=randomUUID()\n      flow.set(id,{type:'identity',nonce,alias,previous:p?.alias,expires:Date.now()+600000})\n      const intro=p?'Обновить подпись на карте?':'Привет! 👋 Это Ping2Offer.'\n      const visibility='👤 Подпись на карте — '+alias+'\\nГруппа увидит эту подпись и твой текущий этап, включая трудоустройство.'\n      const note=p?'Твой прогресс и медали сохранятся.':'Бот сохранит твой Telegram ID, подпись и прогресс. Профиль появится на карте после одобрения преподавателя.'\n      return say([intro,visibility,note].join('\\n\\n'),[\n        [btn(p?'Обновить подпись':'Подать заявку','identity:'+nonce)],...(p?[back]:[])])\n    }\n"
    ],
    [
      "      if(!p)return say('Привет! В группе будет виден твой псевдоним и текущий этап, включая трудоустройство. Бот сохранит твой Telegram ID, псевдоним и учебный прогресс. Для участия подай заявку преподавателю.',[[btn('Выбрать псевдоним','apply')]])\n      if(p.step<0)return say('Заявка на имя «'+p.alias+'» ждёт подтверждения преподавателя.',[[btn('Проверить статус','home')],[btn('Отозвать заявку','withdraw')]])\n",
      "      if(!p)return identityPreview()\n      const rename=p.alias!==telegramAlias(d,from)?[[btn('Использовать имя из Telegram','rename')]]:[]\n      if(p.step<0)return say('Заявка на имя «'+p.alias+'» ждёт подтверждения преподавателя.',[[btn('Проверить статус','home')],...rename,[btn('Отозвать заявку','withdraw')]])\n"
    ],
    [
      "        '',...stages.slice(0,done).map(s=>s.award),'','🎖 Спринт 5 · Медалей: '+medals.length,...extra.map(b=>b.title)].join('\\n'),[[btn('Мои медали','shelf:'+id+':0')],[btn('Карта группы','map'),btn('Кто со мной?','peers:'+p.step+':0')]])\n",
      "        '',...stages.slice(0,done).map(s=>s.award),'','🎖 Спринт 5 · Медалей: '+medals.length,...extra.map(b=>b.title)].join('\\n'),[[btn('Мои медали','shelf:'+id+':0')],[btn('Карта группы','map'),btn('Кто со мной?','peers:'+p.step+':0')],...rename])\n"
    ],
    [
      "      if(current.type==='alias'&&!p&&!admin){\n        const alias=clean(txt)\n        if(!safeAlias(alias)||all('SELECT alias FROM people').some(q=>q.alias.toLowerCase()===alias.toLowerCase()))\n          return say('Выбери другой псевдоним до 31 знака. Начни с буквы или цифры. Можно добавить пробел, точку, дефис или подчёркивание.',[back])\n        flow.delete(id)\n        run('INSERT INTO people(id,alias) VALUES(?,?)',id,alias)\n        await notify(owner,'Новая заявка: '+alias+'\\nTelegram ID: '+id+(from.username?'\\n@'+from.username:''),[[btn('Проверить заявку','person:'+id)],back])\n        return say('Заявка отправлена. После подтверждения здесь появится профиль.',[back])\n      }\n",
      ""
    ],
    [
      "    if(!admin&&op==='apply'&&!p){\n      form('alias')\n      return say('Отправь псевдоним для общей карты. Не указывай телефон или почту. Подавая заявку, ты соглашаешься на отображение псевдонима и этапа в группе.',[back])\n",
      "    if(!admin&&op==='apply')return home()\n    if(!admin&&op==='rename'&&p)return identityPreview()\n    if(!admin&&op==='identity'){\n      if(!held||current.type!=='identity'||current.nonce!==x||current.previous!==p?.alias)return home()\n      const alias=telegramAlias(d,from)\n      if(alias!==current.alias)return identityPreview()\n      if(!p){\n        run('INSERT INTO people(id,alias) VALUES(?,?)',id,alias)\n        await notify(owner,'Новая заявка: '+alias+'\\nTelegram ID: '+id,[[btn('Проверить заявку','person:'+id)],back])\n        return say('Заявка отправлена. После подтверждения здесь появится профиль.',[back])\n      }\n      if(alias===p.alias)return home()\n      tx(()=>{\n        run('UPDATE people SET alias=?, revision=revision+1 WHERE id=?',alias,id)\n        if(p.step>=0)set('dirty',1)\n      })\n      if(p.step>=0){\n        try{await sync()}catch{return say('Подпись сохранена. Бот повторит обновление карты позже.',[back])}\n      }\n      return say('Подпись обновлена — '+alias+'.',[back])\n"
    ]
  ],
  "test/bot.test.mjs": [
    [
      "  const msg=(id,text,g=id)=>bot.handle({message:{chat:{type:g===id?'private':'supergroup',id:g,title:'Группа'},message_id:73,from:{id},text}})\n  const tap=(id,data)=>bot.handle({callback_query:{data,id:'cb',from:{id},message:{message_id:59,chat:{type:'private',id}}}})\n",
      "  const users=new Map()\n  const from=id=>({id,first_name:'Илья',...users.get(id)})\n  const msg=(id,text,g=id)=>bot.handle({message:{chat:{type:g===id?'private':'supergroup',id:g,title:'Группа'},message_id:73,from:from(id),text}})\n  const tap=(id,data)=>bot.handle({callback_query:{data,id:'cb',from:from(id),message:{message_id:59,chat:{type:'private',id}}}})\n"
    ],
    [
      "  return {d,calls,msg,tap,click,bot}\n",
      "  return {d,calls,msg,tap,click,bot,users,button}\n"
    ],
    [
      "  await click(sId,'псевдоним')\n  await msg(sId,'Илья')\n",
      "  await click(sId,'Подать заявку')\n"
    ],
    [
      "  assert.match(board(d),/350/)\n})\n",
      "  assert.match(board(d),/350/)\n})\n\ntest('Telegram handle is previewed before one-click sign-up, old buttons and duplicate clicks are safe',async t=>{\n  const {d,calls,msg,tap,users,button}=mock(t)\n  d.set('owner',tId)\n  users.set(sId,{first_name:'Сергей',last_name:'Фамилия',username:'Net_Student'})\n  await tap(sId,'apply')\n  await msg(sId,'Хочу другое имя')\n  assert.match(calls.at(-1).text,/@Net_Student/)\n  assert.doesNotMatch(calls.at(-1).text,/Сергей|Фамилия/)\n  assert.equal(d.all('SELECT * FROM people').length,0)\n  const code=button('Подать заявку')\n  await tap(sId,code)\n  await tap(sId,code)\n  assert.equal(d.get('SELECT alias FROM people').alias,'@Net_Student')\n  assert.equal(calls.filter(c=>c.chat_id===tId).length,1)\n  assert.ok(!board(d).includes('@Net_Student'))\n  assert.ok(move(d,sId,0,2))\n  assert.ok(board(d).includes('@Net_Student'))\n})\ntest('Same first names are disambiguated even when both previews were sent before approval',async t=>{\n  const {d,msg,calls,click,button,tap}=mock(t)\n  d.set('owner',tId)\n  await msg(203,'/start')\n  const before=button('Подать заявку')\n  await msg(204,'/start')\n  await click(204,'Подать заявку')\n  await tap(203,before)\n  assert.equal(d.all('SELECT * FROM people').length,1)\n  assert.ok(calls.at(-1).text.includes('Илья (2)'))\n  await click(203,'Подать заявку')\n  assert.equal(d.get('SELECT alias FROM people WHERE id=203').alias,'Илья (2)')\n})\ntest('Legacy profile can adopt current handle without losing medals or changing the pinned post ID',async t=>{\n  const {d,msg,tap,click,calls,users}=mock(t)\n  d.set('owner',tId);d.set('group',-100);d.set('post',18)\n  d.run(\"INSERT INTO people(id,alias,step) VALUES(202,'Старое имя',4)\")\n  award(d,202,1)\n  users.set(202,{username:'NetworkFox'})\n  await msg(202,'/start')\n  assert.ok(board(d).includes('Старое имя'))\n  await click(202,'Использовать имя')\n  users.set(202,{username:'NetworkFoxNew'})\n  await click(202,'Обновить подпись')\n  assert.ok(board(d).includes('Старое имя'))\n  await click(202,'Обновить подпись')\n  assert.ok(board(d).includes('@NetworkFoxNew'))\n  assert.equal(d.get('SELECT step FROM people WHERE id=202').step,4)\n  assert.equal(d.get('SELECT medal FROM earned WHERE person=202').medal,1)\n  assert.equal(calls.find(c=>c.method==='editMessageText').message_id,18)\n})\ntest('No disclosure of phone, email, fake handle or surname via first name fallback',async t=>{\n  const {d,msg,calls,users}=mock(t);d.set('owner',tId)\n  for(const first_name of ['+7 888 123-45-67','info@example.org','@FakeAccount','🙂']){\n    users.set(202,{first_name,last_name:'Фамилия'})\n    await msg(202,'/start')\n    assert.ok(calls.at(-1).text.includes('Ученик'))\n    assert.ok(!calls.at(-1).text.includes('Фамилия'))\n  }\n})\n"
    ]
  ]
}

def prepare(root):
    changes={}
    for path,edits in EDITS.items():
        file=root/path
        text=file.read_text(encoding='utf-8')
        if all(new and new in text for old,new in edits if new):
            continue
        for old,new in edits:
            if not old or text.count(old)!=1:
                raise SystemExit('Обнаружена другая версия '+path+'. Обновление не применялось.')
            text=text.replace(old,new,1)
        changes[file]=text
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
        print("Обновление уже установлено. Открой /start с аккаунта ученика.")
        return
    rebuild = True
    compose("exec","-T","bot","node","admin.mjs","backup")
    saved=Path(tempfile.mkdtemp(prefix="ping2offer-nick-",dir=ROOT.parent))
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
    print("Готово. Проверь /start с аккаунта ученика.")

if __name__=="__main__":
    main()
