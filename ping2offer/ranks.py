#!/usr/bin/env python3
"""Ранги и должности выпускников Ping2Offer. Запуск на сервере через sudo python3."""
from pathlib import Path
from hashlib import sha256
import os
import shutil
import subprocess
import tempfile
import time

ROOT = Path("/opt/ping2offer")

SUPPORTED = {
  "db.mjs": [
    "5fe715f7885cf2bf5da7b5e2990b4de8ab270907b3e3adece25be8a097dc6b75",
    "af5148244f21aa3cb69e8ee46f64aa9b919afde9400d42a82b4988bd3b9d88c4"
  ],
  "bot.mjs": [
    "61c9692648b38c8ef9e89f56067e220ddfc166d7a5c34143da08307902b7a734",
    "a2be41454e56877622324770bf3829de6c14b2acac26c584aff8fbb1eaa21a5b",
    "cbc6b470f060d79a23012a2964a6fee92950ef231c357fce8d881889c9fa5e5e",
    "f5ce843367b41ddb5cd3e94cdf4fe7611fbe3c4eb49b4167bf2124655a478916"
  ],
  "test/bot.test.mjs": [
    "21a5e19deb39988fa960d2d4c99861c474d5a9ff6609c645b3a4c06a9b17e46f",
    "38b2a94323885c8d2ed34bef090d0162f5b6c75506cdf07273e465c19c96ba7c",
    "5c875621da9db0fe4a073736b65f0a6f5cfd2b834edecea83b047987d40a1c54",
    "d7616618e11dc51d4de9192c8c88f10f0f1c87e60dbf17fceaee4fb9570b25d3"
  ]
}
SOURCES = {
'db.mjs': r'''import {DatabaseSync} from 'node:sqlite'
import {readFileSync,mkdirSync} from 'node:fs'
import {resolve} from 'node:path'
export const dir=resolve(process.env.DATA_DIR || 'data')
export const cfg=JSON.parse(readFileSync(new URL(process.env.COURSE_FILE||'./course.json',import.meta.url),'utf8'))
if(cfg.sprints.length!==4||cfg.sprints.some(s=>!s.parts.length||s.parts.length!==s.awards.length))
  throw Error('Проверь четыре спринта и количество достижений для каждой части.')
export const stages=cfg.sprints.flatMap(({name,parts,awards},s)=>parts.map((topic,i)=>({
  sprint:s+1,name,topic,award:awards[i],code:parts.length===1?String(s+1):(s+1)+'.'+(i+1)
})))
export const N=stages.length
// Ranks are derived from course position, never from time in the group.
const rankNames={
  '1.1':'Trainee','1.2':'IT Support Intern',
  '2.1':'IT Support Engineer','2.2':'Network Support Engineer',
  '3.1':'Junior Network Engineer','3.2':'Routing Specialist','3.3':'Core Network Engineer',
  '4':'Network Engineer'
}
export function rank(s){
  if(s<0)return ''
  if(s===N+1)return '🎓 Alumni'
  if(s===N)return rankNames['4']
  return rankNames[stages[s]?.code]||stages[s]?.topic||''
}
export function groupNames(d,s){
  return d.all(`SELECT p.alias, j.title FROM people p
    LEFT JOIN jobs j ON j.person=p.id AND j.visible=1 WHERE p.step=?`,s)
    .sort((a,b)=>a.alias.localeCompare(b.alias,'ru'))
    .map(p=>p.alias+(s===N+1&&p.title?' — '+p.title:''))
}
export function open(file){
  if(!file){mkdirSync(dir,{recursive:true,mode:0o700});file=resolve(dir,'course.sqlite')}
  const db=new DatabaseSync(file)
  const run=(sql,...args)=>db.prepare(sql).run(...args)
  const get=(sql,...args)=>db.prepare(sql).get(...args)
  const all=(sql,...args)=>db.prepare(sql).all(...args)
  const val=k=>get('SELECT v FROM settings WHERE k=?',k)?.v
  const set=(k,v)=>run('INSERT OR REPLACE INTO settings VALUES(?,?)',k,String(v))
  function tx(fn){
    db.exec('BEGIN IMMEDIATE')
    try{const r=fn();db.exec('COMMIT');return r}catch(e){db.exec('ROLLBACK');throw e}
  }
  db.exec(`PRAGMA busy_timeout=5000;
  PRAGMA foreign_keys=ON;
  CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS people(id INTEGER PRIMARY KEY,alias TEXT NOT NULL,step INTEGER NOT NULL DEFAULT -1,
    revision INTEGER NOT NULL DEFAULT 0, joined INTEGER DEFAULT(unixepoch()));
  CREATE TABLE IF NOT EXISTS medals(id INTEGER PRIMARY KEY,topic TEXT NOT NULL UNIQUE,title TEXT NOT NULL,task TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS jobs(person INTEGER PRIMARY KEY REFERENCES people(id) ON DELETE CASCADE,
    title TEXT NOT NULL, visible INTEGER NOT NULL DEFAULT 0, token TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS earned(person INTEGER REFERENCES people ON DELETE CASCADE,medal INTEGER REFERENCES medals,
    at INTEGER DEFAULT(unixepoch()),PRIMARY KEY(person,medal));
  CREATE TABLE IF NOT EXISTS events(person INTEGER REFERENCES people ON DELETE CASCADE,
    kind TEXT,detail TEXT,at INTEGER DEFAULT(unixepoch()));
  CREATE TABLE IF NOT EXISTS badges(person INTEGER REFERENCES people ON DELETE CASCADE,
    title TEXT,PRIMARY KEY(person,title));
  CREATE TABLE IF NOT EXISTS shares(person INTEGER,medal INTEGER,
    PRIMARY KEY(person,medal),FOREIGN KEY(person,medal) REFERENCES earned(person,medal) ON DELETE CASCADE);`)
  tx(()=>{
    const codes=stages.map(x=>x.code).join(',')
    if(val('codes') && val('codes')!==codes && get('SELECT 1 FROM people WHERE step>=0'))
      throw Error('Для смены структуры спринтов после зачисления нужен перенос этапов.')
    set('codes',codes)
    for(const m of cfg.medals)run('INSERT OR IGNORE INTO medals(topic,title,task) VALUES(?,?,?)',...m)
  })
  return {db,get,run,all,set,val,tx}
}
export const label=s=>s===N+1?'🏆 Трудоустроен':s===N?'💼 Собеседования':s<0?'Заявка':stages[s].code+' · '+stages[s].topic
export const badges=[[3,'🥉 Коллекционер'],[5,'🥈 Энтузиаст'],[10,'🥇 Эксперт']]
export function award(d,id,m){
  return d.tx(()=>{
    const n=d.get('SELECT COUNT(*) AS n FROM medals').n
    const action=d.run('INSERT OR IGNORE INTO earned(person,medal) SELECT id,? FROM people WHERE id=? AND step>=0 AND EXISTS(SELECT 1 FROM medals WHERE id=?)',m,id,m)
    if(!action.changes)return false
    const c=d.get('SELECT COUNT(*) AS n FROM earned WHERE person=?',id).n
    for(const [limit,title] of [...badges,[n,'💎 Полная коллекция']])
      if(c>=limit)d.run('INSERT OR IGNORE INTO badges VALUES(?,?)',id,title)
    d.run("INSERT INTO events(person,kind,detail) VALUES(?,'medal',?)",id,String(m))
    return true
  })
}
export function move(d,id,rev,s){
  if(!Number.isInteger(s)||s<0||s>N+1)return false
  return d.tx(()=>{
    const r=d.run('UPDATE people SET step=?, revision=revision+1 WHERE id=? AND revision=? AND step<>?',s,id,rev,s)
    if(!r.changes)return false
    if(s!==N+1)d.run('DELETE FROM jobs WHERE person=?',id)
    d.run("INSERT INTO events(person,kind,detail) VALUES(?,'stage',?)",id,String(s))
    d.set('dirty',1)
    return true
  })
}
export function board(d){
  const people=d.all('SELECT alias,step FROM people WHERE step>=0 ORDER BY step DESC,alias')
  const rows=['🌐 Путь сетевого инженера','']
  const group=(s)=>people.filter(p=>p.step===s).map(p=>p.alias).sort((a,b)=>a.localeCompare(b,'ru'))
  for(const [s,t] of [[N+1,'🎓 Alumni · Трудоустроены'],[N,'💼 Собеседования']]){
    const names=s===N+1?groupNames(d,s):group(s)
    if(names.length)rows.push(t,names.join(s===N+1?'\n':', '),'')
  }
  cfg.sprints.forEach(({name,parts},index)=>{
    rows.push(['🟢','🔵','🟣','🟠'][index]+' '+(index+1)+'. '+name)
    stages.forEach((stage,i)=>{
      if(stage.sprint!==index+1)return
      const names=group(i)
      if(parts.length>1)rows.push(stage.code+' · '+stage.topic)
      if(names.length)rows.push('  ↳ '+names.join(', '))
    })
    rows.push('')
  })
  rows.push('🎖 Спринт 5 · Дополнительные медали в профиле')
  const full=rows.join('\n')
  if(full.length<=4000)return full
  return ['🌐 Путь сетевого инженера','',...Array.from({length:N+2},(_,s)=>label(s)+' — '+group(s).length),'','Список по этапам доступен ученикам в личном чате с ботом.'].join('\n')
}
''',
'bot.mjs': r'''import {stages,N,board,label,award,move,rank,groupNames} from './db.mjs'
import {randomUUID} from 'node:crypto'
const btn=(text,callback_data)=>({text,callback_data})
const back=[btn('Главное меню','home')]
const rankLine=s=>s<0?'':s===N+1?rank(s):'Ранг · '+rank(s)
function career(s){
  if(s<0)return []
  if(s===N+1)return [rank(s)]
  return [rankLine(s),'Сейчас — '+label(s),
    s<N-1?'Следующий ранг — '+rank(s+1):s===N-1?'Дальше — собеседования':'После трудоустройства — 🎓 Alumni']
}
const visibilityButton=j=>[btn(j.visible?'Скрыть должность':'Показать должность на карте','visibility:'+j.token)]
const menu=(...items)=>items.map(b=>[b])
const clean=s=>s.trim().replace(/[\p{C}]/gu,'').replace(/\s+/gu,' ').trim()
function telegramAlias(d,from){
  const taken=new Set(d.all('SELECT alias FROM people WHERE id<>?',from.id)
    .map(q=>q.alias.normalize('NFKC').toLowerCase()))
  const free=name=>!taken.has(name.normalize('NFKC').toLowerCase())
  if(/^[a-zA-Z0-9_]{1,32}$/.test(from.username||'')&&free('@'+from.username))return '@'+from.username
  // Only use the first name, never the surname, phone or numeric Telegram ID.
  const raw=clean(from.first_name||'').normalize('NFKC')
  const sensitive=/[@:/]|\w\.\w/u.test(raw)||raw.replace(/\D/g,'').length>=7
  const name=sensitive?'':raw.replace(/[^\p{L}\p{M}\p{N} '’–-]/gu,'').trim()
  const base=/\p{L}/u.test(name)?Array.from(name).slice(0,24).join('').trim():'Ученик'
  if(free(base))return base
  for(let i=2;;i++){
    const alias=base+' ('+i+')'
    if(free(alias))return alias
  }
}
const kb=inline_keyboard=>({inline_keyboard})
const split=(xs,n)=>Array.from({length:Math.ceil(xs.length/n)},(_,i)=>xs.slice(i*n,i*n+n))
function page(rows,i,prefix){
  const pages=split(rows,8)
  const p=Math.max(0,Math.min(pages.length-1,Number(i)||0))
  const nav=[]
  if(p>0)nav.push(btn('Назад',prefix+(p-1)))
  if(p+1<pages.length)nav.push(btn('Ещё',prefix+(p+1)))
  return [...(pages[p]||[]),...(nav.length?[nav]:[]),back]
}
export function createBot(d,api,username){
  const {val,set,get,run,all,tx}=d
  const flow=new Map()
  const person=id=>get('SELECT * FROM people WHERE id=?',id)
  const job=id=>get('SELECT * FROM jobs WHERE person=?',id)
  const med=id=>get('SELECT * FROM medals WHERE id=?',id)
  const send=(chat_id,text,keys=[])=>api('sendMessage',{chat_id,text,link_preview_options:{is_disabled:true},...(keys.length?{reply_markup:kb(keys)}:{})})
  const publicKeys=[[{text:'Мой профиль и медали',url:'https://t.me/'+username+'?start=profile'}]]
  async function sync(){
    if(!val('group')||val('dirty')!=='1')return
    try{
      await api('editMessageText',{chat_id:+val('group'),message_id:+val('post'),text:board(d),reply_markup:kb(publicKeys)})
    }catch(e){if(!e.unchanged)throw e}
    set('dirty',0)
  }
  async function notify(id,text,keys=[back]){
    try{await send(id,text,keys);return true}catch{return false}
  }
  async function handle(u){
    const cb=u.callback_query,m=cb?.message||u.message
    const from=cb?.from||m?.from
    if(!m?.chat||!from||from.is_bot)return
    const id=from.id,owner=+val('owner'),admin=id===owner
    const chat=m.chat.id,txt=m.text?.trim()||''
    const say=(t,k)=>send(id,t,k)
    const cmd=txt.split(/\s+/)[0].toLowerCase()
    const command=name=>cmd==='/'+name||cmd==='/'+name+'@'+username.toLowerCase()
    if(cb)await api('answerCallbackQuery',{callback_query_id:cb.id}).catch(()=>{})
    if(m.chat.type!=='private'){
      if(!admin||cb||!['supergroup','group'].includes(m.chat.type)||!command('connect'))return
      if(val('group')&&+val('group')!==chat)return say('Уже подключена другая группа. Сначала отключи её в настройках.')
      const thread=m.is_topic_message?m.message_thread_id:0
      flow.set(id,{type:'link',chat,thread,expires:Date.now()+300000,mid:m.message_id})
      return say('Группа «'+(m.chat.title||chat)+'» ('+chat+'). Отправить карту с никами или именами учеников и текущими этапами? Если карта уже есть, будет создана новая копия.',[[btn('Опубликовать карту','link:'+chat+':'+m.message_id)],back])
    }
    if(id!==chat)return
    if(!owner){
      const code=txt.split(/\s+/)[1]
      if(!cb&&command('start')&&code&&code===val('pair')&&Date.now()<+val('until')){
        tx(()=>{set('owner',id);set('pair','');set('until',0)})
        return say('Готово. Это профиль преподавателя. Открой меню для настройки группы.',[back])
      }
      return say('Преподаватель ещё не завершил настройку бота.')
    }
    const a=cb?.data||'', [op,x,y,z]=a.split(':')
    const p=person(id)
    const current=flow.get(id)
    if(cb||txt.startsWith('/'))flow.delete(id)
    const held=current&&current.expires>Date.now()
    const stale=()=>say('Данные изменились или действие устарело. Открой меню заново.',[back])
    const form=type=>flow.set(id,{type,expires:Date.now()+600000})
    function identityPreview(){
      const alias=telegramAlias(d,from)
      const nonce=randomUUID()
      flow.set(id,{type:'identity',nonce,alias,previous:p?.alias,expires:Date.now()+600000})
      const intro=p?'Обновить подпись на карте?':'Привет! 👋 Это Ping2Offer.'
      const visibility='👤 Подпись на карте — '+alias+'\nГруппа увидит эту подпись и твой текущий этап, включая трудоустройство.'
      const note=p?'Твой прогресс и медали сохранятся.':'Бот сохранит твой Telegram ID, подпись и прогресс. Профиль появится на карте после одобрения преподавателя.'
      return say([intro,visibility,note].join('\n\n'),[
        [btn(p?'Обновить подпись':'Подать заявку','identity:'+nonce)],...(p?[back]:[])])
    }
    const settings=()=>say((val('group')?'Подключена группа '+val('group')+'. Закрепи сообщение бота вручную.':'Добавь бота в группу и отправь там от своего имени /connect@'+username+'. Затем подтверди публикацию здесь.')+'\n\nЕсли сообщение удалено, повтори команду в группе. Старый пост перестанет обновляться.',val('group')?[[btn('Обновить карту','refresh')],[btn('Отключить группу','detach')],back]:[back])
    const home=()=>{
      if(admin){
        const n=get('SELECT COUNT(*) AS n FROM people WHERE step=-1').n
        return say('⚙️ Преподаватель\n'+(val('group')?'Группа подключена':'Группа пока не подключена')+'\nЗаявок на вход: '+n,[
          [btn('Заявки · '+n,'pending:0'),btn('Ученики','list:0')],
          [btn('Карта группы','map'),btn('Настройка группы','settings')],
          [btn('Спринт 5 · Медали','shelf:0:0'),btn('Новая медаль','new')]])
      }
      if(!p)return identityPreview()
      const rename=p.alias!==telegramAlias(d,from)?[[btn('Использовать имя из Telegram','rename')]]:[]
      if(p.step<0)return say('Заявка на имя «'+p.alias+'» ждёт подтверждения преподавателя.',[[btn('Проверить статус','home')],...rename,[btn('Отозвать заявку','withdraw')]])
      const done=Math.min(p.step,N)
      const medals=all('SELECT m.title FROM earned e JOIN medals m ON m.id=e.medal WHERE person=?',id)
      const extra=all('SELECT title FROM badges WHERE person=?',id)
      const j=p.step===N+1?job(id):null
      return say(['👤 '+p.alias,...career(p.step),...(j?['💼 '+j.title,j.visible?'Должность видна группе':'Должность скрыта от группы']:[]),'','🟩'.repeat(done)+'⬜'.repeat(N-done),'Пройдено этапов: '+done+' из '+N,
        ...(done?['','Зачтено']:[]),
        ...stages.slice(0,done).map(s=>'✓ '+s.award),'','🎖 Спринт 5 · Медалей: '+medals.length,...extra.map(b=>b.title)].join('\n'),[
          [btn('Мой путь','path'),btn('Мои медали','shelf:'+id+':0')],
          [btn('Карта группы','map'),btn('Кто со мной?','peers:'+p.step+':0')],
          ...(j?[visibilityButton(j)]:[]),...rename])
    }
    if(!cb){
      if(!txt||txt.startsWith('/')||!held)return home()
      if(admin&&current.type==='job'){
        const q=person(current.target)
        if(!q||q.revision!==current.revision||q.step!==N+1)return stale()
        const title=clean(txt)
        if(title.length>64||!/[\p{L}]/u.test(title)||/[@<>]|https?:|[\r\n]/iu.test(txt))
          return say('Введи только должность одной строкой до 64 знаков, без ссылок и названия компании.',[back])
        const nonce=randomUUID()
        flow.set(id,{...current,type:'savejob',title,nonce})
        return say(q.alias+' · '+title+'\n\nУченик получит должность в личном профиле и сам решит, показывать ли её группе.',[[btn('Сохранить должность','savejob:'+q.id+':'+nonce)],back])
      }
      if(admin&&current.type==='new'){
        const data=txt.split('|').map(clean)
        if(data.length!==3||!data.every((v,i)=>v&&v.length<=[26,35,360][i])||!run('INSERT OR IGNORE INTO medals(topic,title,task) VALUES(?,?,?)',...data).changes)
          return say('Нужны три поля через | . Тема должна быть новой. Лимиты — 26, 35 и 360 знаков. Попробуй ещё раз.',[back])
        flow.delete(id)
        return say('Добавлена медаль «'+data[1]+'». Она появилась у всех в коллекции.',[back])
      }
      return home()
    }
    if(op==='home')return home()
    if(!admin&&op==='apply')return home()
    if(!admin&&op==='rename'&&p)return identityPreview()
    if(!admin&&op==='identity'){
      if(!held||current.type!=='identity'||current.nonce!==x||current.previous!==p?.alias)return home()
      const alias=telegramAlias(d,from)
      if(alias!==current.alias)return identityPreview()
      if(!p){
        run('INSERT INTO people(id,alias) VALUES(?,?)',id,alias)
        await notify(owner,'Новая заявка: '+alias+'\nTelegram ID: '+id,[[btn('Проверить заявку','person:'+id)],back])
        return say('Заявка отправлена. После подтверждения здесь появится профиль.',[back])
      }
      if(alias===p.alias)return home()
      tx(()=>{
        run('UPDATE people SET alias=?, revision=revision+1 WHERE id=?',alias,id)
        if(p.step>=0)set('dirty',1)
      })
      if(p.step>=0){
        try{await sync()}catch{return say('Подпись сохранена. Бот повторит обновление карты позже.',[back])}
      }
      return say('Подпись обновлена — '+alias+'.',[back])
    }
    if(!admin&&op==='withdraw'&&p?.step===-1){
      run('DELETE FROM people WHERE id=? AND step=-1',id)
      return say('Заявка отозвана.',[back])
    }
    if(!admin&&(!p||p.step<0))return home()
    if(!admin&&op==='path'){
      const items=stages.map((s,i)=>(p.step>i?'✓ ':p.step===i?'▶ ':'')+s.code+' · '+rank(i))
      items.push((p.step>N?'✓ ':p.step===N?'▶ ':'')+'Собеседования · '+rank(N),
        (p.step===N+1?'▶ ':'')+rank(N+1)+' · Трудоустройство')
      return say(['Мой путь','',...items,'','▶ Текущий этап   ✓ Пройдено','Ранг зависит только от твоего этапа. Срок обучения и медали на него не влияют.'].join('\n'),[back])
    }
    if(!admin&&op==='visibility'){
      const j=job(id)
      if(p.step!==N+1||!j||x!==j.token)return stale()
      tx(()=>{
        run('UPDATE jobs SET visible=?,token=? WHERE person=?',j.visible?0:1,randomUUID(),id)
        set('dirty',1)
      })
      try{await sync()}catch{return say('Настройка сохранена. Закреп пока не обновился. Бот повторит попытку.',[back])}
      return say(j.visible?'Должность скрыта от группы.':'Должность добавлена на карту группы.',[back])
    }
    if(op==='map'){
      const rows=Array.from({length:N+2},(_,s)=>btn(stages[s]?.code||['Собеседования','Работа'][s-N],'peers:'+s+':0'))
      return say(board(d),[...split(rows,4),back])
    }
    if(op==='peers'){
      if(!Number.isInteger(+x)||+x<0||+x>N+1)return stale()
      const names=groupNames(d,+x)
      const pages=split(names,30),i=+y||0,nav=[]
      if(i)nav.push(btn('Назад','peers:'+x+':'+(i-1)))
      if(i+1<pages.length)nav.push(btn('Ещё','peers:'+x+':'+(i+1)))
      return say(label(+x)+'\n'+rankLine(+x)+'\n\n'+(pages[i]?.join(+x===N+1?'\n':', ')||'Пока никого.'),[...(nav.length?[nav]:[]),[btn('Карта группы','map')],back])
    }
    if(op==='share'||op==='post'){
      const t=med(+x)
      const gid=val('group')
      if(admin||!gid||!t||!get('SELECT 1 FROM earned WHERE person=? AND medal=?',id,+x)||get('SELECT 1 FROM shares WHERE person=? AND medal=?',id,+x))return stale()
      const text='🏅 '+p.alias+' получает медаль «'+t.title+'»!\nПройдена тема '+t.topic+'.'
      if(op==='share')return say('Опубликовать в учебной группе?\n\n'+text,[[btn('Поделиться с группой','post:'+x+':'+gid)],back])
      if(gid!==y)return stale()
      const thread=+val('thread')
      const payload={chat_id:+gid,text,...(thread?{message_thread_id:thread}:{})}
      await api('sendMessage',payload)
      run('INSERT OR IGNORE INTO shares VALUES(?,?)',id,+x)
      return say('Достижение опубликовано.',[back])
    }
    if(op==='shelf'||op==='item'){
      const uid=+x
      if(!admin&&uid!==id)return home()
      const student=person(uid)
      if(uid!==0&&(!student||student.step<0))return stale()
      const medals=all('SELECT m.*,e.at FROM medals m LEFT JOIN earned e ON m.id=e.medal AND e.person=? ORDER BY m.id',uid)
      if(op==='shelf'){
        const items=medals.map(t=>[btn((uid?(t.at?'✅ ':'🔒 '):'')+t.topic+' · '+t.title,'item:'+uid+':'+t.id)])
        return say('🎖 Спринт 5 · '+(student?.alias||'Каталог')+'\nТемы можно проходить в любом порядке. Они не влияют на основной прогресс.'+(uid?'\nСобрано '+medals.filter(t=>t.at).length+' из '+medals.length:''),page(items,+y,'shelf:'+uid+':'))
      }
      const t=medals.find(t=>t.id===+y)
      if(!t)return stale()
      const rows=[[btn('К коллекции','shelf:'+uid+':0')],back]
      if(!admin&&t.at&&val('group')&&!get('SELECT 1 FROM shares WHERE person=? AND medal=?',id,t.id))rows.unshift([btn('Поделиться медалью','share:'+t.id)])
      if(admin&&uid&&!t.at)rows.unshift([btn('Выдать медаль ученику '+student.alias,'give:'+uid+':'+t.id)])
      return say(t.topic+' · '+t.title+'\n\n'+t.task+(t.at?'\n\n✅ Получена '+new Date(t.at*1000).toISOString().slice(0,10):''),rows)
    }
    if(!admin)return home()
    if(op==='settings')return settings()
    if(op==='link'){
      if(!held||current.type!=='link'||current.chat!==+x||current.mid!==+y||(val('group')&&+val('group')!==+x))return stale()
      const post=await api('sendMessage',{chat_id:+x,text:board(d),reply_markup:kb(publicKeys),...(current.thread?{message_thread_id:current.thread}:{})})
      tx(()=>{set('group',x);set('post',post.message_id);set('thread',current.thread);set('dirty',0)})
      return say('Карта отправлена. Закрепи её в группе вручную. В дальнейшем я буду редактировать этот пост.',[back])
    }
    if(op==='detach')return say('Прекратить обновления? Старое сообщение останется в группе. Удали его вручную при необходимости.',[[btn('Отключить','unlink:'+val('group')+':'+val('post'))],back])
    if(op==='unlink'&&x===val('group')&&y===val('post')){tx(()=>{set('group','');set('post','');run("UPDATE jobs SET visible=0,token=hex(randomblob(16))")});return settings()}
    if(op==='refresh'){set('dirty',1);await sync();return settings()}
    if(op==='new'){
      form('new')
      return say('Отправь одним сообщением три поля через вертикальную черту.\n\nТема | Название медали | Условие получения\n\nПример\nDNS | Именной сервер | Настроить локальную зону и проверить ответ.',[back])
    }
    if(op==='list'||op==='pending'){
      const pending=op==='pending'
      const rows=all('SELECT * FROM people WHERE step '+(pending?'= -1':'>= 0')+' ORDER BY alias').map(t=>[btn(t.alias+(pending?'':' · '+(stages[t.step]?.code||label(t.step))),'person:'+t.id)])
      return say((pending?'Заявки':'Ученики')+' · '+rows.length,page(rows,+x,op+':'))
    }
    const q=person(+x)
    if(!q)return stale()
    const target=q.id
    const card=[btn('Карточка ученика','person:'+target)]
    if(q.step===N+1&&op==='job'){
      flow.set(id,{type:'job',target,revision:q.revision,expires:Date.now()+600000})
      return say('Укажи должность выпускника '+q.alias+' без названия компании. Например, Network Operations Engineer.',[card,back])
    }
    if(q.step===N+1&&op==='clearjob'){
      if(!job(target))return stale()
      return say('Удалить должность из профиля '+q.alias+' и с карты группы?',[[btn('Удалить должность','dropjob:'+target+':'+job(target).token)],card])
    }
    if(q.step===N+1&&(op==='savejob'||op==='dropjob')){
      const prev=job(target)
      const remove=op==='dropjob'
      if(remove?(!prev||prev.token!==y):(!held||current.type!=='savejob'||current.target!==target||current.nonce!==y||current.revision!==q.revision))return stale()
      tx(()=>{
        if(remove)run('DELETE FROM jobs WHERE person=?',target)
        else run('INSERT OR REPLACE INTO jobs(person,title,token) VALUES(?,?,?)',target,current.title,randomUUID())
        run('UPDATE people SET revision=revision+1 WHERE id=?',target)
        if(prev?.visible)set('dirty',1)
      })
      let note=''
      if(prev?.visible)try{await sync()}catch{note=' Закреп обновится позже.'}
      const next=job(target)
      const delivered=await notify(target,remove?'Должность удалена из твоего профиля.':
        '🎓 Alumni\n💼 '+next.title+'\n\nДолжность скрыта от группы. Ты можешь показать её на карте и позже снова скрыть.',remove?[back]:[visibilityButton(next),back])
      return say((remove?'Должность удалена.':'Должность сохранена в личном профиле.')+note+(delivered?'':' Уведомление не доставлено.'),[card,back])
    }
    if(op==='person'){
      const choices=[]
      if(q.step>=0&&q.step<=N){
        const action=q.step===N?'Отметить трудоустройство':q.step===N-1?'Завершить спринт 4':'Зачесть защиту '+stages[q.step].code
        choices.push([btn(action,'set:'+target+':'+q.revision+':'+(q.step+1))])
      }
      choices.push([btn(q.step<0?'Зачислить на текущий этап':'Изменить этап','pick:'+target)])
      if(q.step>=0)choices.push([btn('Выдать медаль','shelf:'+target+':0')])
      const j=q.step===N+1?job(target):null
      if(q.step===N+1)choices.push([btn(j?'Изменить должность':'Указать должность','job:'+target)])
      if(j)choices.push([btn('Удалить должность','clearjob:'+target)])
      choices.push([btn(q.step<0?'Отклонить заявку':'Удалить ученика','delete:'+target)],back)
      return say(q.alias+' · '+label(q.step)+(q.step>=0?'\n'+rankLine(q.step):'')+(j?'\n💼 '+j.title+(j.visible?' · на карте':' · скрыто от группы'):'')+'\nTelegram ID: '+target+(q.step<0?'\nСверь ID с учеником перед зачислением.':''),choices)
    }
    if(op==='pick'){
      return say(q.alias+' · Выбери текущий этап. Все предыдущие будут считаться пройденными.',[...menu(...Array.from({length:N+2},(_,s)=>btn(label(s),'set:'+target+':'+q.revision+':'+s))),card])
    }
    if(op==='set'){
      if(!Number.isInteger(+z)||+z<0||+z>N+1||+y!==q.revision||q.step===+z)return stale()
      const notice=q.step===N+1&&job(target)?'\nПри смене этапа должность будет удалена.':''
      return say(q.alias+'\nСейчас: '+label(q.step)+'\nПосле изменения: '+label(+z)+'\n'+rankLine(+z)+'\n\nЭтап будет виден в группе.'+notice,[[btn('Подтвердить','move:'+x+':'+y+':'+z)],card])
    }
    if(op==='move'){
      if(!move(d,target,+y,+z))return stale()
      let ok=true
      try{await sync()}catch{ok=false}
      const earned=q.step>=0&&+z===q.step+1&&q.step<N
      const head=q.step<0?'Заявка принята!':+z===N+1?'Поздравляем с трудоустройством!':earned?'✓ Зачтено — '+stages[q.step].award:'Этап обновлён.'
      const title=earned&&rank(+z)!==rank(q.step)?'Новый ранг — '+rank(+z):rankLine(+z)
      const sent=await notify(target,[head,title,...(+z===N+1?[]:[label(+z)])].join('\n'))
      return say(q.alias+' · '+label(+z)+'\n'+rankLine(+z)+(ok?'':'\nИзменение сохранено, но карта не обновилась. Проверь настройки группы.')+(sent?'':'\nЛичное уведомление не доставлено.'),[...(+z===N+1?[[btn('Указать должность','job:'+target)]]:[]),card,back])
    }
    if(op==='give'||op==='grant'){
      const t=med(+y)
      if(!t||q.step<0)return stale()
      if(op==='give')return say('Выдать «'+t.title+'»? Получатель: '+q.alias+'.',[[btn('Подтвердить выдачу','grant:'+x+':'+y)],card])
      if(!award(d,target,+y))return say('Эта медаль уже выдана.',[card,back])
      const sent=await notify(target,'🏅 Новая медаль «'+t.title+'» за тему '+t.topic+'!\nПосмотри коллекцию в профиле.',[[btn('Мои медали','shelf:'+target+':0')],back])
      return say('Медаль «'+t.title+'» выдана. '+(sent?'Ученик получил личное сообщение.':'Уведомление не доставлено.'),[card,back])
    }
    if(op==='delete')return say('Удалить запись «'+q.alias+'», прогресс и медали без возможности отмены?',[[btn('Подтвердить удаление','remove:'+target+':'+q.revision+':'+q.joined)],card])
    if(op==='remove'&&q.revision===+y&&q.joined===+z){
      tx(()=>{run('DELETE FROM people WHERE id=?',target);set('dirty',1)})
      await sync()
      return say('Запись удалена.',[back])
    }
    return home()
  }
  return {handle,sync}
}
''',
'test/bot.test.mjs': r'''import {test} from 'node:test'
import assert from 'node:assert/strict'
process.env.COURSE_FILE='./test/original.json'
const {open,N,board,move,award,stages}=await import('../db.mjs')
const {createBot}=await import('../bot.mjs')

const tId=9876543210,sId=202
function mock(t){
  const d=open(':memory:')
  t.after(()=>d.db.close())
  let seq=0
  const calls=[]
  const api=async(method,body)=>{
    if(body.text)assert.ok(body.text.length<=4096)
    for(const row of body.reply_markup?.inline_keyboard||[])for(const b of row)
      if(!b.url)assert.ok(Buffer.byteLength(b.callback_data)<=64)
    calls.push({method,...body})
    return {message_id:++seq}
  }
  const bot=createBot(d,api,'CourseBot')
  const users=new Map()
  const from=id=>({id,first_name:'Илья',...users.get(id)})
  const msg=(id,text,g=id)=>bot.handle({message:{chat:{type:g===id?'private':'supergroup',id:g,title:'Группа'},message_id:73,from:from(id),text}})
  const tap=(id,data)=>bot.handle({callback_query:{data,id:'cb',from:from(id),message:{message_id:59,chat:{type:'private',id}}}})
  const button=(part)=>calls.at(-1).reply_markup.inline_keyboard.flat().find(b=>b.text.includes(part)).callback_data
  const click=(id,part)=>tap(id,button(part))
  return {d,calls,msg,tap,click,bot,users,button}
}
test('Only a valid one-time command in private chat can bind teacher',async t=>{
  const {d,msg}=mock(t)
  d.set('pair','abc');d.set('until',Date.now()-1)
  await msg(sId,'/start abc')
  assert.equal(d.val('owner'),undefined)
  d.set('until',Date.now()+5000)
  await msg(sId,'/start abc',-123)
  await msg(sId,'/start bogus')
  assert.equal(d.val('owner'),undefined)
  await msg(tId,'/start abc')
  await msg(sId,'/start abc')
  assert.equal(+d.val('owner'),tId)
  assert.equal(d.val('pair'),'')
})
test('Group connection needs private confirmation. Approval and progress edit one message',async t=>{
  const {d,calls,msg,tap,click}=mock(t)
  d.set('owner',tId)
  await msg(sId,'/connect@CourseBot',-500)
  assert.equal(calls.length,0)
  await msg(tId,'/connect@CourseBot',-500)
  assert.equal(calls.at(-1).chat_id,tId)
  assert.equal(d.val('group'),undefined)
  await click(tId,'Опубликовать')
  const post=+d.val('post')
  assert.equal(+d.val('group'),-500)
  await msg(sId,'/start profile')
  await click(sId,'Подать заявку')
  assert.ok(!board(d).includes('Илья'))
  await tap(sId,'move:202:0:2')
  assert.ok(!board(d).includes('Илья'))
  await msg(tId,'/start')
  await click(tId,'Заявки')
  await click(tId,'Илья')
  await click(tId,'Зачислить')
  await click(tId,'3.1')
  await click(tId,'Подтвердить')
  assert.ok(board(d).includes(labelForTest(4)+'\n  ↳ Илья'))
  await click(tId,'Карточка')
  await click(tId,'Зачесть')
  await click(tId,'Подтвердить')
  await tap(tId,'move:202:1:5')
  assert.ok(board(d).includes(labelForTest(5)+'\n  ↳ Илья'))
  const edits=calls.filter(c=>c.method==='editMessageText')
  assert.equal(edits.length,2)
  assert.ok(edits.every(c=>c.message_id===post&&c.chat_id===-500))
  await msg(sId,'/start')
  assert.match(calls.at(-1).text,/Пройдено этапов: 5 из 8/)
})
test('Medal grant, duplicate tap, private by default, voluntary public announcement',async t=>{
  const {d,calls,msg,tap,click}=mock(t)
  d.set('owner',tId);d.set('group',-777)
  d.run("INSERT INTO people(id,alias,step) VALUES(202,'Глеб',0)")
  await tap(sId,'grant:202:1')
  assert.equal(d.all('SELECT * FROM earned').length,0)
  await msg(tId,'/start')
  await click(tId,'Ученики')
  await click(tId,'Глеб')
  await click(tId,'Выдать медаль')
  await click(tId,'Wi-Fi')
  await click(tId,'Выдать медаль')
  await click(tId,'Подтвердить')
  await tap(tId,'grant:202:1')
  assert.equal(d.all('SELECT * FROM earned').length,1)
  assert.ok(!calls.some(c=>c.chat_id===-777))
  await msg(sId,'/start')
  await click(sId,'Мои медали')
  await click(sId,'Wi-Fi')
  await click(sId,'Поделиться медалью')
  await click(sId,'Поделиться с группой')
  await tap(sId,'post:1:-777')
  assert.equal(calls.filter(c=>c.chat_id===-777).length,1)
  assert.equal(d.get('SELECT step FROM people WHERE id=202').step,0)
})
test('All eight stages, interviews and employment; no step beyond employment',t=>{
  const {d}=mock(t)
  assert.deepEqual(stages.map(s=>s.code),['1.1','1.2','2.1','2.2','3.1','3.2','3.3','4'])
  d.run("INSERT INTO people(id,alias) VALUES(202,'Тест')")
  for(let i=0;i<=N+1;i++)assert.equal(move(d,202,i,i),true)
  assert.match(board(d),/Трудоустроены\nТест/)
  assert.equal(move(d,202,10,10),false)
})
test('Collection achievements preserved for new topics and third party cannot view profile',async t=>{
  const {d,msg,tap,calls,click}=mock(t)
  d.set('owner',tId)
  d.run("INSERT INTO people(id,alias,step) VALUES(202,'Тест',3),(203,'Кирилл',2)")
  for(let i=1;i<=4;i++)assert.ok(award(d,sId,i))
  assert.equal(d.all('SELECT title FROM badges').length,2)
  await msg(tId,'/start')
  await click(tId,'Новая медаль')
  await msg(tId,'DNS | Мастер имён | Проверить ответ')
  assert.equal(d.all('SELECT * FROM medals').length,5)
  assert.equal(d.all('SELECT title FROM badges').length,2)
  await tap(203,'shelf:202:0')
  assert.ok(!calls.at(-1).text.includes('Тест'))
  await tap(203,'remove:202:0:0')
  assert.ok(d.get('SELECT 1 FROM people WHERE id=202'))
  await tap(tId,'delete:202')
  await click(tId,'Подтвердить')
  assert.equal(d.all('SELECT * FROM earned').length,0)
})
test('Large class fallback',t=>{
  const {d}=mock(t)
  for(let i=0;i<350;i++)d.run('INSERT INTO people(id,alias,step) VALUES(?,?,0)',i+1,'Тестовый пользователь '+i)
  assert.ok(board(d).length<4000)
  assert.match(board(d),/350/)
})

test('Telegram handle is previewed before one-click sign-up, old buttons and duplicate clicks are safe',async t=>{
  const {d,calls,msg,tap,users,button}=mock(t)
  d.set('owner',tId)
  users.set(sId,{first_name:'Сергей',last_name:'Фамилия',username:'Net_Student'})
  await tap(sId,'apply')
  await msg(sId,'Хочу другое имя')
  assert.match(calls.at(-1).text,/@Net_Student/)
  assert.doesNotMatch(calls.at(-1).text,/Сергей|Фамилия/)
  assert.equal(d.all('SELECT * FROM people').length,0)
  const code=button('Подать заявку')
  await tap(sId,code)
  await tap(sId,code)
  assert.equal(d.get('SELECT alias FROM people').alias,'@Net_Student')
  assert.equal(calls.filter(c=>c.chat_id===tId).length,1)
  assert.ok(!board(d).includes('@Net_Student'))
  assert.ok(move(d,sId,0,2))
  assert.ok(board(d).includes('@Net_Student'))
})
test('Same first names are disambiguated even when both previews were sent before approval',async t=>{
  const {d,msg,calls,click,button,tap}=mock(t)
  d.set('owner',tId)
  await msg(203,'/start')
  const before=button('Подать заявку')
  await msg(204,'/start')
  await click(204,'Подать заявку')
  await tap(203,before)
  assert.equal(d.all('SELECT * FROM people').length,1)
  assert.ok(calls.at(-1).text.includes('Илья (2)'))
  await click(203,'Подать заявку')
  assert.equal(d.get('SELECT alias FROM people WHERE id=203').alias,'Илья (2)')
})
test('Legacy profile can adopt current handle without losing medals or changing the pinned post ID',async t=>{
  const {d,msg,tap,click,calls,users}=mock(t)
  d.set('owner',tId);d.set('group',-100);d.set('post',18)
  d.run("INSERT INTO people(id,alias,step) VALUES(202,'Старое имя',4)")
  award(d,202,1)
  users.set(202,{username:'NetworkFox'})
  await msg(202,'/start')
  assert.ok(board(d).includes('Старое имя'))
  await click(202,'Использовать имя')
  users.set(202,{username:'NetworkFoxNew'})
  await click(202,'Обновить подпись')
  assert.ok(board(d).includes('Старое имя'))
  await click(202,'Обновить подпись')
  assert.ok(board(d).includes('@NetworkFoxNew'))
  assert.equal(d.get('SELECT step FROM people WHERE id=202').step,4)
  assert.equal(d.get('SELECT medal FROM earned WHERE person=202').medal,1)
  assert.equal(calls.find(c=>c.method==='editMessageText').message_id,18)
})
test('No disclosure of phone, email, fake handle or surname via first name fallback',async t=>{
  const {d,msg,calls,users}=mock(t);d.set('owner',tId)
  for(const first_name of ['+7 888 123-45-67','info@example.org','@FakeAccount','🙂']){
    users.set(202,{first_name,last_name:'Фамилия'})
    await msg(202,'/start')
    assert.ok(calls.at(-1).text.includes('Ученик'))
    assert.ok(!calls.at(-1).text.includes('Фамилия'))
  }
})

function labelForTest(i){return stages[i].code+' · '+stages[i].topic}

test('Board shows every part and only contains names on occupied stages',t=>{
  const {d}=mock(t)
  const empty=board(d)
  for(const s of stages.slice(0,-1))assert.ok(empty.includes(s.code+' · '+s.topic))
  assert.equal(empty.split(stages[N-1].name).length,2)
  assert.ok(!empty.includes('↳')&&!empty.includes('—'))
  d.run("INSERT INTO people(id,alias,step) VALUES(30,'Никита',1),(31,'Анна',1),(32,'Вера',7)")
  assert.ok(board(d).includes(stages[1].topic+'\n  ↳ Анна, Никита'))
  assert.ok(board(d).includes(stages[7].name+'\n  ↳ Вера'))
})

test('Career path uses the current step, including interviews, with no change from medals',async t=>{
  const {d,msg,click,calls}=mock(t)
  d.set('owner',tId)
  const ranks=['Trainee','IT Support Intern','IT Support Engineer','Network Support Engineer','Junior Network Engineer','Routing Specialist','Core Network Engineer','Network Engineer','Network Engineer','🎓 Alumni']
  d.run("INSERT INTO people(id,alias,step) VALUES(202,'Илья',0)")
  award(d,202,1)
  for(const [i,title] of ranks.entries()){
    if(i>0)assert.ok(move(d,202,i-1,i))
    await msg(202,'/start')
    const lines=calls.at(-1).text.split('\n')
    assert.equal(lines[1],i===9?title:'Ранг · '+title)
    if(i<7)assert.ok(lines.includes('Следующий ранг — '+ranks[i+1]))
    assert.ok(lines.includes('🎖 Спринт 5 · Медалей: 1'))
    await click(202,'Мой путь')
    const current=calls.at(-1).text.split('\n').filter(l=>l.startsWith('▶ ')&&!l.includes('Текущий этап'))
    assert.equal(current.length,1)
    assert.ok(current[0].includes(title))
  }
})
test('Defense sends rank upgrade and job search retains Network Engineer',async t=>{
  const {d,tap,calls}=mock(t)
  d.set('owner',tId)
  d.run("INSERT INTO people(id,alias,step) VALUES(202,'Илья',4)")
  const last=()=>calls.filter(c=>c.chat_id===202).at(-1).text
  await tap(tId,'move:202:0:5')
  assert.match(last(),/Новый ранг — Routing Specialist/)
  await tap(tId,'move:202:1:7')
  await tap(tId,'move:202:2:8')
  assert.match(last(),/Ранг · Network Engineer/)
  assert.doesNotMatch(last(),/Новый ранг|Alumni/)
  await tap(tId,'move:202:3:9')
  assert.match(last(),/🎓 Alumni/)
})
test('Job is private until alumni opts in, can be hidden and is cleared by stage correction',async t=>{
  const {d,tap,msg,click,calls,button}=mock(t)
  d.set('owner',tId);d.set('group',-100);d.set('post',47)
  d.run("INSERT INTO people(id,alias,step) VALUES(202,'Илья',9),(203,'Олег',9)")
  await tap(203,'job:202')
  await msg(203,'Wrong Title')
  assert.equal(d.all('SELECT * FROM jobs').length,0)
  async function assign(title){
    await tap(tId,'person:202')
    await click(tId,'должность')
    await msg(tId,title)
    await click(tId,'Сохранить должность')
  }
  await assign('NOC Engineer')
  assert.ok(!board(d).includes('NOC Engineer'))
  await tap(203,'peers:9:0')
  assert.doesNotMatch(calls.at(-1).text,/NOC Engineer/)
  await msg(202,'/start')
  assert.match(calls.at(-1).text,/NOC Engineer/)
  const old=button('Показать должность')
  await tap(203,old)
  assert.ok(!board(d).includes('NOC Engineer'))
  await tap(202,old)
  assert.ok(board(d).includes('Илья — NOC Engineer'))
  assert.ok(calls.some(c=>c.method==='editMessageText'&&c.message_id===47&&c.text.includes('NOC Engineer')))
  await msg(202,'/start')
  await click(202,'Скрыть должность')
  assert.ok(!board(d).includes('NOC Engineer'))
  await tap(202,old)
  assert.ok(!board(d).includes('NOC Engineer'))
  await msg(202,'/start')
  await click(202,'Показать должность')
  await assign('Network Engineer')
  assert.doesNotMatch(board(d),/Илья —/)
  await tap(tId,'person:202')
  await click(tId,'Удалить должность')
  await click(tId,'Удалить должность')
  assert.equal(d.all('SELECT * FROM jobs').length,0)
  await assign('Network Engineer')
  assert.ok(move(d,202,d.get('SELECT revision FROM people WHERE id=202').revision,7))
  assert.equal(d.all('SELECT * FROM jobs').length,0)
})
''',
}

def prepare(root):
    changes={}
    for name,new in SOURCES.items():
        path=root/name
        text=path.read_text(encoding="utf-8")
        if text.strip()==new.strip():continue
        if sha256(text.strip().encode("utf-8")).hexdigest() not in SUPPORTED[name]:
            raise SystemExit("В файле "+name+" найдены отличия от опубликованных версий. Ничего не изменено.")
        changes[path]=new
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
    rebuild = True
    compose("exec","-T","bot","node","admin.mjs","backup")
    saved=Path(tempfile.mkdtemp(prefix="ping2offer-ranks-",dir=ROOT.parent))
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
    print("Готово. Открой профиль через /start и обнови карту в меню преподавателя.")

if __name__=="__main__":
    main()
