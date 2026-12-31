#!/usr/bin/env python3
"""Ежедневные вопросы, блиц и рейтинги Ping2Offer. Запуск на сервере через sudo python3."""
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
    "a5b7a71bccb5c82e2af3c6e6ebde115eb4320e250cacdbd4c903579aee030cd4",
    "af5148244f21aa3cb69e8ee46f64aa9b919afde9400d42a82b4988bd3b9d88c4"
  ],
  "bot.mjs": [
    "48859bb460378db4f134937b1fc12d54e0a94925fbd769a145c515beab117a10",
    "61c9692648b38c8ef9e89f56067e220ddfc166d7a5c34143da08307902b7a734",
    "a2be41454e56877622324770bf3829de6c14b2acac26c584aff8fbb1eaa21a5b",
    "cbc6b470f060d79a23012a2964a6fee92950ef231c357fce8d881889c9fa5e5e",
    "f5ce843367b41ddb5cd3e94cdf4fe7611fbe3c4eb49b4167bf2124655a478916"
  ],
  "test/bot.test.mjs": [
    "21a5e19deb39988fa960d2d4c99861c474d5a9ff6609c645b3a4c06a9b17e46f",
    "38b2a94323885c8d2ed34bef090d0162f5b6c75506cdf07273e465c19c96ba7c",
    "5c875621da9db0fe4a073736b65f0a6f5cfd2b834edecea83b047987d40a1c54",
    "6fce66c2a1796f842eebd6a9a8908186c9274c4974d1be51ca036599d5dfda88",
    "d7616618e11dc51d4de9192c8c88f10f0f1c87e60dbf17fceaee4fb9570b25d3"
  ],
  "main.mjs": [
    "81965626228f57da106a702a4c962d6f23a2331ce31ca80f46e6de10c700a500"
  ],
  "Dockerfile": [
    "564aa7988701d69e24d0bd0c94dea29b888a88679625995263d503a752e50bde"
  ],
  ".dockerignore": [
    "446a7ab3c09805d47fb99c43e3485eabe50494dacf80e83959280c7d070b12e6"
  ],
  "quiz.mjs": [],
  "questions.json": [],
  "test/daily.test.mjs": []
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
import {quizzes} from './quiz.mjs'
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
export function createBot(d,api,username,now=Date.now){
  const {val,set,get,run,all,tx}=d
  const flow=new Map()
  const person=id=>get('SELECT * FROM people WHERE id=?',id)
  const job=id=>get('SELECT * FROM jobs WHERE person=?',id)
  const med=id=>get('SELECT * FROM medals WHERE id=?',id)
  const send=(chat_id,text,keys=[])=>api('sendMessage',{chat_id,text,link_preview_options:{is_disabled:true},...(keys.length?{reply_markup:kb(keys)}:{})})
  const quiz=quizzes(d,send,username,now)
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
      if(!cb&&command('thanks')&&chat===+val('group')&&!m.sender_chat&&person(id)?.step>=0){
        const ok=quiz.thanks(id,m)
        return notify(id,ok?'🤝 Спасибо учтено в номинации «Вклад в сообщество».':'Ответь командой /thanks@'+username+' на сообщение другого ученика. Каждого можно поблагодарить один раз в месяц.')
      }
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
      const note=p?'Твой прогресс и медали сохранятся.':'Бот сохранит твой Telegram ID, подпись и прогресс. После одобрения группа увидит этап и набранные XP. Вопрос дня приходит в личку в 10:00. В профиле можно выбрать часовой пояс или отключить рассылку.'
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
          [btn('Спринт 5 · Медали','shelf:0:0'),btn('Новая медаль','new')],
          [btn('Банк вопросов','preview'),btn('🏆 Рейтинги','leaders')]])
      }
      if(!p)return identityPreview()
      const rename=p.alias!==telegramAlias(d,from)?[[btn('Использовать имя из Telegram','rename')]]:[]
      if(p.step<0)return say('Заявка на имя «'+p.alias+'» ждёт подтверждения преподавателя.',[[btn('Проверить статус','home')],...rename,[btn('Отозвать заявку','withdraw')]])
      const done=Math.min(p.step,N)
      const medals=all('SELECT m.title FROM earned e JOIN medals m ON m.id=e.medal WHERE person=?',id)
      const extra=all('SELECT title FROM badges WHERE person=?',id)
      const j=p.step===N+1?job(id):null
      return say(['👤 '+p.alias,...career(p.step),...(j?['💼 '+j.title,j.visible?'Должность видна группе':'Должность скрыта от группы']:[]),'','🟩'.repeat(done)+'⬜'.repeat(N-done),'Пройдено этапов: '+done+' из '+N,
        ...quiz.summary(id),...(done?['','Зачтено']:[]),
        ...stages.slice(0,done).map(s=>'✓ '+s.award),'','🎖 Спринт 5 · Медалей: '+medals.length,...extra.map(b=>b.title)].join('\n'),[
          [btn('Вопрос дня','daily'),btn('⚡ Блиц недели','blitz')],
          [btn('📊 Моя активность','stats'),btn('🏆 Рейтинги','leaders')],
          [btn('Мой путь','path'),btn('Мои медали','shelf:'+id+':0')],
          [btn('Карта группы','map'),btn('Кто со мной?','peers:'+p.step+':0')],
          [btn('🕙 Часовой пояс','zone')],...(j?[visibilityButton(j)]:[]),...rename])
    }
    if(!cb){
      if(!admin&&p?.step>=0&&command('tz'))return quiz.changeZone(id,txt.split(/\s+/)[1])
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
    if(['daily','blitz','stats','errors','leaders','honors','preview','zone','city','utc','offset','on','off','answer'].includes(op)){
      return quiz.handle(id,admin,a)||home()
    }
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
        choices.push([btn(action,'set:'+target+':'+q.revision+':'+(q.step+1)+':pass')])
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
      return say(q.alias+'\nСейчас: '+label(q.step)+'\nПосле изменения: '+label(+z)+'\n'+rankLine(+z)+'\n\nЭтап будет виден в группе.'+notice,[[btn('Подтвердить','move:'+x+':'+y+':'+z+(a.endsWith(':pass')?':pass':''))],card])
    }
    if(op==='move'){
      if(!move(d,target,+y,+z))return stale()
      quiz.record(target,q.step,+z,a.endsWith(':pass'))
      let ok=true
      try{await sync()}catch{ok=false}
      const earned=q.step>=0&&+z===q.step+1&&q.step<N
      const head=q.step<0?'Заявка принята!':+z===N+1?'Поздравляем с трудоустройством!':earned?'✓ Зачтено — '+stages[q.step].award:'Этап обновлён.'
      const title=earned&&rank(+z)!==rank(q.step)?'Новый ранг — '+rank(+z):rankLine(+z)
      const sent=await notify(target,[head,title,...(+z===N+1?[]:[label(+z)]),...(q.step<0?['','Вопрос дня приходит в 10:00. По умолчанию используется Москва. Выбери свой пояс.']:[])].join('\n'),q.step<0?[[btn('🕙 Часовой пояс','zone')],back]:[back])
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
  return {handle,sync,tick:quiz.tick}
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
'main.mjs': r'''import {readFileSync} from 'node:fs'
import {setTimeout as delay} from 'node:timers/promises'
import {open} from './db.mjs'
import {createBot} from './bot.mjs'

process.umask(0o077)
const token=readFileSync(process.env.TOKEN_FILE||'private/token','utf8').trim()
if(!/^\d+:[A-Za-z0-9_-]{20,}$/.test(token))throw Error('Проверь формат токена')
let stop=false
let polling
for(const s of ['SIGINT','SIGTERM'])process.on(s,()=>{stop=true;polling?.abort()})
async function api(method,body={}){
  const long=method==='getUpdates'
  const ctrl=new AbortController()
  if(long)polling=ctrl
  const timer=setTimeout(()=>ctrl.abort(),long?42000:15000)
  try{
    const r=await fetch('https://api.telegram.org/bot'+token+'/'+method,{
      method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal:ctrl.signal,redirect:'error'
    })
    const data=await r.json()
    if(!data.ok){
      const error=Object.assign(new Error('Ошибка Telegram'),{
        status:data.error_code,unchanged:/message is not modified/i.test(data.description),
        wait:data.parameters?.retry_after
      })
      throw error
    }
    return data.result
  }finally{clearTimeout(timer);if(long)polling=null}
}
function report(e){
  const msgs={401:'Токен отклонён',409:'Проверь второй экземпляр бота и webhook',403:'Нет прав для сообщения',429:'Лимит Telegram',400:'Проверь параметры или наличие сообщения'}
  console.error(new Date().toISOString(),msgs[e.status]||e.code||'Не удалось выполнить запрос. Проверь сеть и доступ к API.')
}
async function main(){
  const d=open()
  let timer,task
  try{
    const me=await api('getMe')
    if(d.val('bot')&&+d.val('bot')!==me.id)throw Object.assign(new Error(),{code:'Эта база принадлежит другому боту. Нужен прежний бот или отдельный каталог.'})
    if((await api('getWebhookInfo')).url)throw Object.assign(new Error(),{code:'Этот бот уже использует webhook. Создай отдельного бота.'})
    if(!me.can_join_groups)throw Object.assign(new Error(),{code:'Разреши добавление в группы через BotFather.'})
    d.set('bot',me.id);d.set('username',me.username)
    const bot=createBot(d,api,me.username)
    const tick=()=>{if(!stop&&!task)task=bot.tick().catch(report).finally(()=>{task=null})}
    timer=setInterval(tick,20000)
    tick()
    console.log('Готов к работе: @'+me.username)
    let retry=0
    while(!stop){
      try{
        if(d.val('dirty')==='1'&&Date.now()>retry){
          try{await bot.sync()}catch(e){report(e);retry=Date.now()+Math.max(e.wait||0,120)*1000}
        }
        const offset=Number(d.val('offset')||0)
        const updates=await api('getUpdates',{offset,timeout:25,limit:30,allowed_updates:['message','callback_query']})
        for(const u of updates){
          if(stop)break
          try{await bot.handle(u)}catch(e){
            report(e)
            if(e.wait)await delay(e.wait*1000)
            const c=(u.callback_query?.message||u.message)?.chat
            const id=c?.type==='private'?c.id:+d.val('owner')
            if(id)await api('sendMessage',{chat_id:id,text:'Не удалось завершить действие. Проверь результат в /start. Если это карта, проверь права бота и настройки группы.'}).catch(()=>{})
          }
          d.set('offset',u.update_id+1)
        }
      }catch(e){if(!stop){report(e);await delay(Math.max(5,e.wait||0)*1000)}}
    }
  }finally{clearInterval(timer);await task;d.db.close()}
}
main().catch(e=>{report(e);process.exitCode=1})

''',
'Dockerfile': r'''FROM node:24-bookworm-slim
WORKDIR /app
COPY --chmod=644 course.json questions.json db.mjs bot.mjs quiz.mjs admin.mjs main.mjs ./
COPY test/ ./test/
RUN node --test test/bot.test.mjs test/daily.test.mjs && node -e "import('./db.mjs').then(m=>m.open(':memory:').db.close())"
USER node
CMD ["node","main.mjs"]
''',
'.dockerignore': r'''*
!Dockerfile
!course.json
!questions.json
!quiz.mjs
!db.mjs
!bot.mjs
!main.mjs
!admin.mjs
!test
!test/bot.test.mjs
!test/daily.test.mjs
!test/original.json
''',
'quiz.mjs': r'''import {readFileSync} from 'node:fs'
import {randomUUID,randomInt} from 'node:crypto'
import {setTimeout as delay} from 'node:timers/promises'
import {stages,N} from './db.mjs'

export const bank=JSON.parse(readFileSync(new URL('./questions.json',import.meta.url),'utf8'))
for(const section of ['1.1','1.2','2.1','2.2','3.1','3.2','3.3','4','common']){
  const rows=bank[section]
  if(rows.length<5||rows.some(r=>r.length!==5||r.some(v=>!v.trim())||new Set(r.slice(1,4)).size!==3))throw Error('Проверь вопросы '+section)
}
const moscow='Europe/Moscow'
const cities=[
 ['Москва',moscow],['Калининград','Europe/Kaliningrad'],['Самара','Europe/Samara'],['Екатеринбург','Asia/Yekaterinburg'],['Омск','Asia/Omsk'],['Новосибирск','Asia/Novosibirsk'],['Красноярск','Asia/Krasnoyarsk'],['Иркутск','Asia/Irkutsk'],['Якутск','Asia/Yakutsk'],['Владивосток','Asia/Vladivostok'],['Магадан','Asia/Magadan'],['Камчатка','Asia/Kamchatka'],
 ['Минск','Europe/Minsk'],['Алматы','Asia/Almaty'],['Ташкент','Asia/Tashkent'],['Бишкек','Asia/Bishkek'],['Тбилиси','Asia/Tbilisi'],['Ереван','Asia/Yerevan'],['Рига','Europe/Riga'],['Киев','Europe/Kyiv'],['Берлин','Europe/Berlin'],['Лондон','Europe/London'],['Нью-Йорк','America/New_York'],['Лос-Анджелес','America/Los_Angeles']]
const tzName=z=>cities.find(c=>c[1]===z)?.[0]||(z.startsWith('+')||z.startsWith('-')?'UTC'+z:z)
const formats=new Map()
const dateAt=(day,n)=>new Date(Date.parse(day)+n*86400000).toISOString().slice(0,10)
export function calendar(ms,zone=moscow){
  if(!formats.has(zone))formats.set(zone,new Intl.DateTimeFormat('sv-SE',{timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}))
  const [day,time]=formats.get(zone).format(ms).split(' ')
  const week=dateAt(day,-((new Date(day).getUTCDay()+6)%7))
  return {day,time,month:day.slice(0,7),week,zone}
}
export function bonus(n){
  if(n<=0)return 0
  const x=1+(n-1)%30
  return x<=2?0:x<=10?5:x<=20?10:15
}
const btn=(text,callback_data)=>({text,callback_data})
const home=[btn('Главное меню','home')]
const pair=(a,b)=>[btn(...a),btn(...b)]
const links=()=>[pair(['📊 Моя активность','stats'],['🏆 Рейтинги','leaders']),[btn('Разобрать ошибки','errors')],home]
const zoneButton=[btn('🕙 Часовой пояс','zone')]
const mix=arr=>{
  arr=arr.slice()
  for(let i=arr.length-1;i>0;i--){const j=randomInt(i+1);[arr[i],arr[j]]=[arr[j],arr[i]]}
  return arr
}
const fields=['А','Б','В']
const titleMonth=m=>new Intl.DateTimeFormat('ru',{month:'long',year:'numeric',timeZone:'UTC'}).format(new Date(m+'-01'))
const monthBefore=m=>dateAt(m+'-01',-1).slice(0,7)
const schema=String.raw`
CREATE TABLE IF NOT EXISTS prefs(
 person INTEGER PRIMARY KEY REFERENCES people ON DELETE CASCADE,
 zone TEXT NOT NULL DEFAULT 'Europe/Moscow', pending TEXT, until_day TEXT, joined_day TEXT,
 muted INTEGER NOT NULL DEFAULT 0, last_send TEXT, attempt INTEGER DEFAULT 0, tries INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS quiz(
 person INTEGER REFERENCES people ON DELETE CASCADE,
 kind TEXT, period TEXT, slot INTEGER, section TEXT, question INTEGER, token TEXT UNIQUE, body TEXT,
 choice INTEGER, correct INTEGER, xp INTEGER, streak INTEGER, answered TEXT,
 PRIMARY KEY(person,kind,period,slot));
CREATE INDEX IF NOT EXISTS quiz_days ON quiz(answered,person);
CREATE TABLE IF NOT EXISTS blitz_sets(week TEXT PRIMARY KEY,items TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS gratitude(
 actor INTEGER REFERENCES people ON DELETE CASCADE, helper INTEGER REFERENCES people ON DELETE CASCADE,
 month TEXT, PRIMARY KEY(actor,helper,month));
CREATE TABLE IF NOT EXISTS milestones(
 person INTEGER REFERENCES people ON DELETE CASCADE, event TEXT, day TEXT, PRIMARY KEY(person,event));
`
export function quizzes(d,send,username,now=Date.now){
  const {db,run,get,all,tx}=d
  db.exec(schema)
  // Avoid a late mass mailing on first installation. Subsequent restarts use catch-up delivery.
  if(!d.val('quiz_started'))d.set('quiz_started',now())
  const pref=id=>get('SELECT * FROM prefs WHERE person=?',id)||{zone:moscow,muted:0}
  const ensure=id=>run('INSERT OR IGNORE INTO prefs(person) VALUES(?)',id)
  function local(id){
    const p=pref(id),ms=now()
    if(!p.person)return calendar(ms,moscow)
    const c=calendar(ms,p.zone)
    if(!p.pending||c.day<=p.until_day)return c
    const effective=calendar(ms,p.pending)
    // At the date line it is possible to skip a calendar date, not an available question.
    let bridge=null
    if(effective.day>dateAt(p.until_day,1)&&last(id)?.period===p.until_day){
      let a=Date.parse(p.until_day),b=a+2*86400000
      while(b-a>1){
        const mid=Math.floor((a+b)/2)
        if(calendar(mid,p.zone).day<=p.until_day)a=mid
        else b=mid
      }
      if(calendar(b,p.pending).day===effective.day)bridge=effective.day
    }
    run('UPDATE prefs SET zone=pending,pending=NULL,until_day=NULL,attempt=0,tries=0,joined_day=? WHERE person=?',bridge,id)
    return calendar(ms,p.pending)
  }
  const last=id=>get("SELECT * FROM quiz WHERE person=? AND kind='day' AND answered IS NOT NULL ORDER BY period DESC LIMIT 1",id)
  const live=(id,c)=>{
    const row=last(id)
    return row&&(row.period>=dateAt(c.day,-1)||pref(id).joined_day===c.day)?row.streak:0
  }
  const points=(id,c)=>get('SELECT coalesce(sum(xp),0) AS total,coalesce(sum(CASE WHEN substr(answered,1,7)=? THEN xp ELSE 0 END),0) AS monthly FROM quiz WHERE person=?',c.month,id)
  function summary(id){
    const c=local(id),s=points(id,c),n=live(id,c)
    return ['','🔥 Серия · '+n+' дн.','XP за месяц · '+s.monthly+'   |   Всего · '+s.total]
  }
  function selectDaily(id,section){
    const list=bank[section]
    const prev=new Map(all("SELECT question,max(period) AS recent FROM quiz WHERE person=? AND kind='day' AND section=? GROUP BY question",id,section).map(r=>[r.question,r.recent]))
    // Choose unseen questions first, then sample among the oldest third.
    const pool=list.map((_,i)=>i),fresh=pool.filter(i=>!prev.has(i))
    if(fresh.length)return fresh[randomInt(fresh.length)]
    return pool.sort((a,b)=>prev.get(a).localeCompare(prev.get(b)))[randomInt(Math.max(1,Math.floor(pool.length/3)))]
  }
  function common(week){
    const saved=get('SELECT items FROM blitz_sets WHERE week=?',week)
    if(saved)return JSON.parse(saved.items)
    const recent=new Set(all('SELECT items FROM blitz_sets WHERE week<? ORDER BY week DESC LIMIT 5',week).flatMap(r=>JSON.parse(r.items).map(q=>q.index)))
    const ids=bank.common.map((_,i)=>i)
    const chosen=[...mix(ids.filter(i=>!recent.has(i))),...mix(ids.filter(i=>recent.has(i)))].slice(0,5)
    const out=chosen.map(index=>({index,q:bank.common[index]}))
    run('INSERT INTO blitz_sets VALUES(?,?)',week,JSON.stringify(out))
    return out
  }
  const rows=(id,kind,period)=>all('SELECT * FROM quiz WHERE person=? AND kind=? AND period=? ORDER BY slot',id,kind,period)
  function issue(id,kind,c=local(id)){
    const weekly=kind==='week',period=weekly?c.week:c.day
    return tx(()=>{
      const pupil=get('SELECT step FROM people WHERE id=? AND step>=0',id)
      if(!pupil)return []
      if(get('SELECT 1 FROM quiz WHERE person=? AND kind=? AND period>?',id,kind,period))return []
      let existing=rows(id,kind,period)
      if(existing.length)return existing
      let section=stages[pupil.step]?.code
      if(!bank[section]){
        const codes=Object.keys(bank).filter(k=>k!=='common'&&k!=='4')
        section=codes[Math.floor(Date.parse(c.day)/86400000)%codes.length]
      }
      const index=weekly?0:selectDaily(id,section)
      const list=weekly?common(period):[{index,q:bank[section][index]}]
      for(const [slot,item] of list.entries()){
        const [prompt,correct,b,c2,note]=item.q
        const options=mix([correct,b,c2])
        const body=JSON.stringify({prompt,options,key:options.indexOf(correct),note})
        run('INSERT INTO quiz(person,kind,period,slot,section,question,token,body) VALUES(?,?,?,?,?,?,?,?)',
          id,kind,period,slot,weekly?'common':section,item.index,randomUUID(),body)
      }
      return rows(id,kind,period)
    })
  }
  const progress=(id,c)=>get("SELECT count(*) AS n,coalesce(sum(correct),0) AS ok,coalesce(sum(xp),0) AS xp FROM quiz WHERE person=? AND kind='week' AND period=? AND answered IS NOT NULL",id,c.week)
  function check(id,token,index){
    const c=local(id)
    return tx(()=>{
      const r=get('SELECT * FROM quiz WHERE person=? AND token=?',id,token)
      if(!r||!Number.isInteger(index)||index<0||index>2)return null
      const daily=r.kind==='day'
      if(r.period!==(daily?c.day:c.week))return null
      if(r.answered)return {row:r,again:true}
      if(!daily&&r.slot!==progress(id,c).n)return null
      const right=Number(JSON.parse(r.body).key===index)
      const streak=daily?live(id,c)+1:0
      const xp=right?(daily?10+bonus(streak):5):0
      const changed=run('UPDATE quiz SET choice=?,correct=?,xp=?,streak=?,answered=? WHERE person=? AND token=? AND answered IS NULL',index,right,xp,streak,c.day,id,token)
      if(!changed.changes)return null
      return {row:{...r,choice:index,correct:right,xp,streak,answered:c.day},again:false}
    })
  }
  function result(id,r,again){
    const c=local(id),q=JSON.parse(r.body),w=progress(id,c)
    const text=[again?'Ответ уже учтён.':r.correct?'✅ Верно!':'Ответ неверный.',q.prompt,
      'Твой ответ — '+q.options[r.choice],...(!r.correct?['Верный ответ — '+q.options[q.key]]:[]),q.note,'']
    const keys=[]
    if(r.kind==='day'){
      text.push((r.correct?'+'+r.xp+' XP'+(bonus(r.streak)?' (10 + '+bonus(r.streak)+' за серию)':''):'0 XP · Ответ засчитан в серию.'),'🔥 Серия · '+r.streak+' дн.   |   Цикл · '+((r.streak-1)%30+1)+'/30')
      if(w.n<5)keys.push([btn('⚡ Блиц недели · '+w.n+'/5','blitz')])
    }else{
      text.push('+'+r.xp+' XP · Блиц '+w.n+'/5 · Верно '+w.ok)
      if(w.n<5)keys.push([btn('Дальше · '+(w.n+1)+'/5','blitz')])
      else text.push('Блиц завершён. За неделю набрано '+w.xp+' из 25 XP.')
    }
    return send(id,text.join('\n'),[...keys,...links()])
  }
  function present(id,kind,auto=false){
    const c=local(id),list=issue(id,kind,c),daily=kind==='day'
    if(!list.length)return auto?undefined:send(id,'После смены пояса дождись начала следующего периода.',[zoneButton,home])
    const r=list.find(q=>q.answered===null)
    if(!r){
      if(auto)return
      if(daily)return result(id,list[0],true)
      const w=progress(id,c)
      return send(id,'⚡ Блиц пройден · '+w.ok+'/5 верно · '+w.xp+' XP\nСледующий блиц откроется '+dateAt(c.week,7)+'.',links())
    }
    const q=JSON.parse(r.body)
    const title=daily?'Вопрос дня · '+r.section+' · '+c.day:'⚡ Блиц · '+(r.slot+1)+'/5 · до конца '+dateAt(c.week,6)
    const text=[title,'',q.prompt,'',...q.options.map((s,i)=>fields[i]+'. '+s),'',daily?'Одна попытка до полуночи · '+tzName(c.zone):'Одна попытка · 5 XP за верный ответ']
    const keys=[fields.map((f,i)=>btn(f,'answer:'+r.token+':'+i))]
    if(daily){
      const w=progress(id,c)
      if(w.n<5)keys.push([btn('⚡ Блиц недели · '+w.n+'/5','blitz')])
      if(auto||!pref(id).person)keys.push(zoneButton)
    }
    return send(id,text.join('\n'),[...keys,home])
  }

  function settings(id,offsets=false){
    const c=local(id),p=pref(id)
    const keys=[]
    if(!offsets){
      for(let i=0;i<cities.length;i+=2)keys.push(cities.slice(i,i+2).map(([name],j)=>btn(name,'city:'+(i+j))))
      keys.push([btn('Другой пояс UTC','offset')])
    }else{
      const list=Array.from({length:27},(_,i)=>(i<12?'-':'+')+String(Math.abs(i-12)).padStart(2,'0')+':00')
      for(let i=0;i<list.length;i+=3)keys.push(list.slice(i,i+3).map(v=>btn('UTC'+v,'utc:'+v.slice(0,3))))
      keys.push([btn('Список городов','zone')])
    }
    const note=p.pending?'\nПосле полуночи — '+tzName(p.pending):''
    return send(id,'🕙 '+tzName(c.zone)+' · '+c.time+note+'\nВопрос приходит в 10:00 по местному времени. Смена города учитывает сезонный перевод часов. Можно выбрать город с тем же поясом или ввести /tz Europe/Paris или /tz +05:30.',[...keys,[btn(p.muted?'Включить рассылку':'Отключить рассылку',p.muted?'on':'off')],home])
  }
  function changeZone(id,zone){
    if(!zone||zone.length>60||!/^([+-]\d\d:\d\d|[a-zA-Z_+-]+(?:\/[a-zA-Z_0-9+-]+)*)$/.test(zone))return settings(id)
    if(/^[+-]/.test(zone)){
      const mins=Number(zone.slice(1,3))*60+Number(zone.slice(-2))
      if(Number(zone.slice(-2))>59||mins>(zone.startsWith('-')?720:840))return settings(id)
    }
    let next
    try{next=calendar(now(),zone)}catch{return send(id,'Не узнал часовой пояс. Пример команды — /tz Asia/Dubai.',[zoneButton,home])}
    const c=local(id)
    ensure(id)
    const used=get('SELECT 1 FROM quiz WHERE person=? AND (answered=? OR (kind=? AND period=?))',id,c.day,'day',c.day)
    const later=zone!==c.zone&&(used||c.day!==next.day)
    if(later)run('UPDATE prefs SET pending=?,until_day=? WHERE person=?',zone,c.day,id)
    else run('UPDATE prefs SET zone=?,pending=NULL,until_day=NULL,attempt=0,tries=0 WHERE person=?',zone,id)
    return send(id,'Выбран пояс '+tzName(zone)+' · сейчас '+next.time+'. '+(later?'Изменение вступит в силу после полуночи по прежнему времени.':'Настройка сохранена.')+' Рассылка — в 10:00 по выбранному времени.'+(pref(id).muted?' Сейчас рассылка отключена.':''),[zoneButton,home])
  }
  function stats(id){
    const c=local(id),n=live(id,c),s=points(id,c),w=progress(id,c),done=last(id)?.period===c.day
    const a=get("SELECT COUNT(*) AS n,coalesce(sum(correct),0) AS good,coalesce(max(streak),0) AS best FROM quiz WHERE person=? AND kind='day' AND answered IS NOT NULL",id)
    const next=n+1
    const line=['📊 Моя активность · '+tzName(c.zone),'Сегодня · '+(done?'ответ принят':'вопрос открыт'),
      'Вопросы дня · '+a.good+' верных из '+a.n,
      '🔥 Серия · '+n+' дн.   |   Рекорд · '+a.best,
      'Следующий верный ответ · '+(10+bonus(next))+' XP (день цикла '+((next-1)%30+1)+')',
      'Блиц · '+w.n+'/5 · '+w.xp+' XP','','За месяц · '+s.monthly+' XP','За всё время · '+s.total+' XP','',
      'Вопрос дня даёт 10 XP за верный ответ. Бонус за серию — с 3-го дня +5, с 11-го +10, с 21-го +15. На 31-й день цикл бонусов начинается заново. Ошибка сохраняет серию и приносит 0 XP. Пропущенный день обнуляет серию.',
      'Блиц открывается каждый понедельник. За верный ответ +5 XP, на серию он не влияет.']
    return send(id,line.join('\n'),[pair(['Вопрос дня','daily'],['⚡ Блиц','blitz']),pair(['Мои ошибки','errors'],['🏆 Рейтинги','leaders']),zoneButton,home])
  }
  function review(id,x){
    const n=Math.max(0,Number.parseInt(x,10)||0)
    const r=get('SELECT * FROM quiz WHERE person=? AND correct=0 ORDER BY answered DESC,rowid DESC LIMIT 1 OFFSET ?',id,n)
    if(!r)return send(id,'Ошибок пока нет. Здесь появятся вопросы с разбором.',[home])
    const count=get('SELECT count(*) AS n FROM quiz WHERE person=? AND correct=0',id).n
    const q=JSON.parse(r.body),nav=[]
    if(n>0)nav.push(btn('Назад','errors:'+(n-1)))
    if(n+1<count)nav.push(btn('Ещё','errors:'+(n+1)))
    return send(id,['Разбор · '+(n+1)+'/'+count+' · '+r.answered,q.prompt,'Твой ответ — '+q.options[r.choice],
      'Верный ответ — '+q.options[q.key],q.note].join('\n\n'),[...(nav.length?[nav]:[]),[btn('Моя активность','stats')],home])
  }
  function leaders(id,mode='month',page=0){
    const c=local(id),m=mode==='prev'?monthBefore(c.month):c.month
    const period=mode==='all'?'':m
    const scores=all('SELECT p.id,p.alias,sum(q.xp) AS xp FROM quiz q JOIN people p ON p.id=q.person WHERE q.answered LIKE ? AND p.step>=0 GROUP BY p.id HAVING sum(q.xp)>0 ORDER BY xp DESC,p.alias,p.id',period+'%')
    let rank=0
    scores.forEach((s,i)=>{if(!i||s.xp!==scores[i-1].xp)rank++;s.rank=rank})
    const me=scores.find(s=>s.id===id)
    const start=Math.min(Math.max(0,Number(page)||0),Math.max(0,Math.ceil(scores.length/15)-1))*15
    const text=['🏆 '+(period?titleMonth(m):'За всё время'),...(me?['Твоё место · '+me.rank+'   |   '+me.xp+' XP']:[]),'',
      ...scores.slice(start,start+15).map(s=>(['','🥇','🥈','🥉'][s.rank]||s.rank+'.')+' '+s.alias+' · '+s.xp+' XP'+(s.id===id?'  ← ты':''))]
    if(!scores.length)text.push('Пока нет набранных XP.')
    const nav=[]
    if(start>0)nav.push(btn('Назад','leaders:'+mode+':'+(start/15-1)))
    if(start+15<scores.length)nav.push(btn('Ещё','leaders:'+mode+':'+(start/15+1)))
    return send(id,text.join('\n'),[...(nav.length?[nav]:[]),pair(['За месяц','leaders:month'],['За всё время','leaders:all']),[btn('Прошлый месяц','leaders:prev')],[btn('Номинации','honors:'+(mode==='prev'?'prev':'month'))],home])
  }
  function honors(id,prev){
    const c=local(id),month=prev?monthBefore(c.month):c.month
    const stats=all("SELECT p.alias, count(*) AS n, sum(q.correct) AS good, max(q.streak) AS chain FROM quiz q JOIN people p ON p.id=q.person WHERE q.kind='day' AND q.answered LIKE ? GROUP BY p.id",month+'%')
    const helps=all('SELECT p.alias,count(*) AS n FROM gratitude g JOIN people p ON p.id=g.helper WHERE month=? GROUP BY g.helper',month)
    const goals=all("SELECT p.alias,m.event,m.person FROM milestones m JOIN people p ON p.id=m.person WHERE day LIKE ?",month+'%')
    const passes=all("SELECT p.alias,count(*) AS n FROM milestones m JOIN people p ON p.id=m.person WHERE m.event LIKE 'pass-%' AND day LIKE ? GROUP BY m.person",month+'%')
    function top(xs,metric){
      const high=Math.max(0,...xs.map(metric))
      return xs.filter(a=>high&&metric(a)===high)
    }
    const display=xs=>xs.length?xs.slice(0,8).map(p=>p.alias).join(', ')+(xs.length>8?' и ещё '+(xs.length-8):''):'—'
    const content=['🏅 Номинации · '+titleMonth(month),
      '🚀 Первая защита · '+display(goals.filter(p=>p.event==='first')),
      '🔥 Стабильность · '+display(stats.filter(p=>p.chain>=28)),
      '📈 Больше всего защит · '+display(top(passes,p=>p.n)),
      '🎯 Точность · '+display(top(stats.filter(p=>p.n>=5),p=>p.good/p.n)),
      '🤝 Вклад в сообщество · '+display(top(helps,p=>p.n)),
      '💼 Трудоустройство · '+display(goals.filter(p=>p.event==='job')),'',
      'Стабильность — от 28 дней подряд. Точность — доля верных ответов минимум за 5 дней.',
      'Помог одногруппник? Ответь на его сообщение в подключённой группе командой /thanks@'+username+'. От тебя каждому помощнику засчитывается одна благодарность в месяц. Номинации не дают XP.']
    return send(id,content.join('\n\n'),[[btn(prev?'Текущий месяц':'Прошлый месяц',prev?'honors:month':'honors:prev')],[btn('Рейтинги','leaders')],home])
  }
  function thanks(actor,m){
    const who=m.reply_to_message?.from
    if(!who||who.is_bot||who.id===actor||m.reply_to_message.sender_chat||m.sender_chat)return false
    const ok=get('SELECT count(*) AS n FROM people WHERE step>=0 AND id IN (?,?)',actor,who.id).n===2
    if(!ok)return false
    return !!run('INSERT OR IGNORE INTO gratitude VALUES(?,?,?)',actor,who.id,local(who.id).month).changes
  }
  function record(id,old,next,defense){
    if(old<0){
      ensure(id)
      const c=local(id)
      if(c.time>'10:00')run('UPDATE prefs SET last_send=? WHERE person=?',c.day,id)
    }
    const insert=key=>run('INSERT OR IGNORE INTO milestones VALUES(?,?,?)',id,key,local(id).day)
    if(defense&&old>=0&&old<N&&next===old+1){
      insert('pass-'+old)
      insert('first')
    }
    if(next===N+1&&old>=0)insert('job')
  }
  function preview(id,k,slot=0){
    const keys=['1.1','1.2','2.1','2.2','3.1','3.2','3.3','4','common']
    const key=keys[+k]
    if(!key)return send(id,'Банк вопросов · выбери раздел. Знакомство с вопросами не даёт XP.',[...keys.map((code,i)=>[btn((code==='common'?'Общий блиц':code)+' · '+bank[code].length,'preview:'+i+':0')]),home])
    const idx=Number(slot)||0
    const q=bank[key][idx]
    if(!q)return
    const nav=[]
    if(idx)nav.push(btn('Предыдущий','preview:'+k+':'+(idx-1)))
    if(idx+1<bank[key].length)nav.push(btn('Следующий','preview:'+k+':'+(idx+1)))
    return send(id,[key+' · '+(idx+1)+'/'+bank[key].length,q[0],'✓ '+q[1],'• '+q[2],'• '+q[3],q[4]].join('\n'),[nav,[btn('Все разделы','preview')],home])
  }
  function handle(id,admin,a){
    const [op,x,y]=a.split(':')
    if(op==='leaders')return leaders(id,x,y)
    if(op==='honors')return honors(id,x==='prev')
    if(admin)return op==='preview'?preview(id,x,y):undefined
    if(op==='zone')return settings(id)
    if(op==='offset')return settings(id,true)
    if(op==='city')return changeZone(id,cities[+x]?.[1])
    if(op==='utc')return changeZone(id,x+':00')
    if(op==='on'||op==='off'){
      ensure(id)
      run('UPDATE prefs SET muted=?,tries=0,attempt=0 WHERE person=?',Number(op==='off'),id)
      return send(id,op==='off'?'Рассылка выключена. Вопросы доступны в профиле.':'Рассылка включена.',[zoneButton,home])
    }
    if(op==='daily'||op==='blitz')return present(id,op==='daily'?'day':'week')
    if(op==='stats')return stats(id)
    if(op==='errors')return review(id,x)
    if(op==='answer'){
      const out=/^[012]$/.test(y||'')?check(id,x,Number(y)):null
      if(!out)return send(id,'Этот вопрос уже закрыт или принадлежит другому участнику.',[home])
      return result(id,out.row,out.again)
    }
  }
  let running=false
  async function tick(){
    if(running)return
    running=true
    try{
      for(const {id} of all('SELECT id FROM people WHERE step>=0')){
        const c=local(id),p=pref(id)
        if(c.time<'10:00'||c.time>='21:00'||p.muted||p.last_send>=c.day||p.attempt>now())continue
        const start=calendar(Number(d.val('quiz_started')),c.zone)
        if(start.day===c.day&&start.time>'10:00')continue
        if(!get('SELECT 1 FROM people WHERE id=? AND step>=0',id))continue
        ensure(id)
        if(last(id)?.period>=c.day){
          run('UPDATE prefs SET last_send=?,attempt=0,tries=0 WHERE person=?',c.day,id)
          continue
        }
        try{
          await present(id,'day',true)
          run('UPDATE prefs SET last_send=?,attempt=0,tries=0 WHERE person=?',c.day,id)
        }catch(e){
          const wait=e.wait||Math.min(3600,60*2**Math.min(6,p.tries||0))
          run('UPDATE prefs SET attempt=?,tries=tries+1,muted=? WHERE person=?',now()+wait*1000,Number(e.status===403),id)
          if(e.wait){await delay(e.wait*1000);break}
        }
        await delay(110)
      }
    }finally{running=false}
  }
  return {local,summary,handle,tick,changeZone,issue,check,record,thanks,live,points}
}

''',
'questions.json': r'''{
  "4": [
    ["Как точнее представить домашний сетевой проект в резюме?","Назвать его учебным и описать результат","Записать как работу у провайдера","Указать только название симулятора","Проверяемый результат показывает навыки и контекст опыта."],
    ["Какой пункт резюме лучше показывает работу с отказоустойчивостью?","Проверил переключение VRRP при отказе шлюза","Знаком с интернетом","Читал про резервы","Указаны действие, технология и проверка."],
    ["Что добавить к схеме учебной сети, чтобы коллега смог повторить работу?","Адресный план и шаги проверки","Записать только версии ПО","Привести список устройств без связей","Воспроизводимость требует настроек и критериев успеха."],
    ["Какие данные подойдут для публичного примера конфигурации?","Обезличенные учебные данные","Полный вывод с именами клиентов","Неизменённые рабочие конфигурации","Для демонстрации подойдут синтетические адреса и имена."],
    ["Интервьюер просит описать инцидент. С чего лучше начать?","Симптомы и влияние на пользователей","С длинного списка команд","С вывода без проверки","Масштаб и влияние задают контекст решения."],
    ["Что в методе STAR означает последняя буква R?","Result","Reason","Response","В конце полезно назвать итог и подтверждение результата."],
    ["Как ответить на вопрос о технологии без практического опыта?","Обозначить границы опыта и подход к проверке","Свести ответ к общей теории без пояснения опыта","Приписать себе настройку, которую наблюдал","Так интервьюер понимает, что ты знаешь и как учишься."],
    ["Что уточнить при жалобе «не работает сеть» в начале разбора?","Какие устройства, сервисы и время затронуты","Сразу выбрать средство мониторинга","Сразу определить модель нового роутера","Сначала устанавливают границы проблемы."],
    ["Как обосновать устранение неисправности?","Повторить исходный тест и сравнить результат","Проверить только наличие строки конфигурации","Убедиться в доступности одного шлюза","Исходный сценарий позволяет проверить эффект изменения."],
    ["Что подготовить до планового изменения маршрутизации?","План проверки и возврата настроек","Только список команд изменения","Только адрес нового шлюза","Нужны критерии успеха и действия при отклонениях."],
    ["Какой итог работы корректно указать без измерений простоя?","Проверено восстановление связи после отказа","Сократил простой на 99,99%","Гарантировал нулевой простой","Без измерений нельзя обосновать точное число."],
    ["Что полезнее для передачи инцидента следующей смене?","Симптомы, факты, действия и следующий шаг","Полная выгрузка логов без выводов","Только предполагаемая причина","Следующая смена должна продолжить расследование без повторения работы."],
    ["Чем подкрепить гипотезу о перегрузке интерфейса?","Графиком загрузки и счётчиками потерь","Единственным замером вне периода жалоб","Сводкой времени работы устройства","Нужны измерения за период жалобы."],
    ["Как различить факт и предположение в отчёте?","Отдельно указать наблюдение и гипотезу","Назвать первую догадку причиной","Скрыть отрицательные тесты","Гипотеза остаётся предположением до проверки."],
    ["Что в вакансии лучше уточнить, если написано «дежурства»?","Частоту, часы и порядок эскалации","Типовые задачи первого рабочего дня","Размер команды разработки","Режим и зона ответственности существенно меняют работу."],
    ["Что спросить о роли в команде эксплуатации?","Какие задачи решает смена и что передаёт дальше","Название системы заявок","Версию мониторинга","Границы ответственности показывают реальные задачи."],
    ["На собеседовании просят схему сети с резервом. Какой вопрос полезен до выбора модели?","Отказ какого компонента нужно пережить","Какой вендор предпочтителен","Сколько подписей будет на схеме","Разные отказные сценарии требуют разных решений."],
    ["Что назвать при объяснении своего вклада в командный проект?","Свою задачу, действия и проверку","Только общий успех отдела","Все задачи коллег как собственные","Так можно отделить личный вклад от общего результата."],
    ["Как проверить понимание задания, если критерий успеха неясен?","Согласовать ожидаемый результат","Сразу выбрать самый быстрый протокол","Ориентироваться только на прошлое задание","Критерий нужен для выбора проверки."],
    ["Запрос имени не работает, доступ по IP есть. Какую гипотезу назвать первой?","Проблема разрешения имён","Отказ маршрута к этому IP","Потеря адреса интерфейса клиента","Доступ по IP указывает на работоспособность части пути."],
    ["На порту растут CRC-ошибки. Какой уровень стоит проверить прежде всего?","Физический канал","Фильтрацию DNS-запросов","Приоритет статических маршрутов","Начни с среды передачи, разъёмов и интерфейсов."],
    ["Как показать понимание VLAN на техническом интервью?","Объяснить путь кадра через access и trunk","Рассказать только про IP-адресацию","Назвать число созданных портов","Разбор кадра показывает, где назначается и передаётся VLAN."],
    ["Какую проверку добавить после настройки ACL для двух групп доступа?","Разрешённый и запрещённый сценарии","Только разрешённый сценарий","Только запрещённый сценарий","Нужно проверить обе стороны политики."],
    ["Как пояснить выбор резервного маршрута на схеме?","Показать основной путь и событие переключения","Указать только метрику основного маршрута","Показать только список соседей","Важно объяснить условия смены пути."],
    ["Как ответить на просьбу сравнить OSPF и BGP по роли?","OSPF — IGP, BGP передаёт маршруты с учётом политики AS","OSPF всегда выбирает путь по числу AS","BGP использует только суммарный cost","Так видна разница задач протоколов."],
    ["Чем проверить восстановление после изменения DHCP?","Получить аренду на тестовом клиенте и проверить опции","Проверить только счётчики интерфейса","Показать адрес DHCP-сервера","Тест клиента подтверждает выдачу параметров."],
    ["Зачем на схеме отмечать подсети возле интерфейсов?","Для проверки адресации и путей","Чтобы вывести загрузку линии","Чтобы определить аппаратную ревизию","Подписи упрощают разбор маршрутов."],
    ["Как описать ошибку, допущенную в лабораторной?","Причина, исправление и профилактика","Показать только финальную конфигурацию","Рассказать только о первом симптоме","Разбор показывает способность извлекать уроки."],
    ["Как подготовить короткую демонстрацию проекта?","Выбрать сценарий, исходное состояние и проверку","Показать конфигурации без сценария","Привести только теоретическую схему","Понятная последовательность связывает задачу с результатом."],
    ["Какое действие завершает разбор учебного собеседования?","Записать пробелы и повторить слабые темы","Зафиксировать только итоговую оценку","Запомнить формулировки без разбора","Список конкретных пробелов позволяет спланировать практику."]
  ],
  "1.1": [
    ["Сколько уровней в эталонной модели OSI?","7","4","5","Модель идёт от физического уровня до прикладного."],
    ["На каком уровне передают биты по кабелю?","L1","L2","L3","Физический уровень задаёт способ передачи сигналов."],
    ["Как называется блок данных Ethernet на L2?","Кадр","Сегмент","Пакет IP","Коммутатор пересылает кадры Ethernet."],
    ["Где работает IP в модели OSI?","L3","L1","L4","IP отвечает за сетевую адресацию и доставку между сетями."],
    ["Какой уровень OSI отвечает за транспорт?","L4","L2","L5","На четвёртом уровне работают TCP и UDP."],
    ["Что определяет приложение-получатель в заголовке TCP?","Порт назначения","MAC источника","TTL","Порт нужен для выбора конечной точки на узле."],
    ["Что относится к прикладному уровню?","HTTP","Ethernet","IPv4","HTTP описывает запросы и ответы веб-приложений."],
    ["Какова длина IPv4-адреса?","32 бита","48 бит","128 бит","Четыре октета по восемь бит."],
    ["Сколько бит в адресе IPv6?","128","64","32","Полная запись содержит восемь групп по 16 бит."],
    ["Как выглядит корректный адрес IPv4?","192.0.2.18","192.0.2.256","192.0.2.300","Значения каждого октета лежат в пределах 0–255."],
    ["Какой адрес обычно записывают шестью парами шестнадцатеричных цифр?","MAC-48","IPv6","IPv4","Шесть пар дают шесть байтов."],
    ["Как коммутатор выбирает порт для известного unicast-кадра?","По MAC назначения и VLAN","По TTL","По порту TCP","Коммутатор ищет запись для адресата в данной VLAN."],
    ["Какой MAC означает широковещательную доставку?","FF:FF:FF:FF:FF:FF","00:00:00:00:00:01","01:00:5E:00:00:01","Все 48 бит широковещательного MAC равны единице."],
    ["Что делает VLAN на коммутаторе?","Разделяет широковещательные домены","Увеличивает MTU","Шифрует кадры","Широковещание остаётся в пределах своей VLAN."],
    ["Что нужно для обмена IP-трафиком между разными VLAN и подсетями?","Маршрутизация L3","Один общий хаб","Одинаковый тип кабеля","Узлам нужен маршрутизатор или L3-коммутатор."],
    ["Какой стандарт описывает тегирование VLAN в Ethernet?","802.1Q","802.3ad","802.11","Тег 802.1Q несёт идентификатор VLAN."],
    ["Какой протокол сопоставляет локальный IPv4-адрес с MAC?","ARP","DNS","NTP","ARP находит канальный адрес следующего узла в локальном сегменте."],
    ["Узел отправляет пакет в удалённую подсеть через шлюз. Чей MAC он ставит получателем?","Шлюза","Удалённого сервера","Свой","Кадр адресуется следующему узлу на локальном канале."],
    ["При обычной маршрутизации без NAT какой адрес назначения сохраняется до сервера?","IP сервера","MAC первого шлюза","MAC отправителя","После каждого перехода формируется новый канальный заголовок."],
    ["Какой транспорт предоставляет упорядоченный поток байтов?","TCP","UDP","ARP","TCP использует порядковые номера и подтверждения."],
    ["Что характерно для UDP?","Нет установки соединения","Обязательный повтор при потере","Упорядоченный поток байтов","UDP передаёт отдельные датаграммы."],
    ["Какой флаг начинает обычное установление TCP-соединения?","SYN","FIN","RST","Инициатор посылает SYN, затем ожидает SYN-ACK."],
    ["Какой порт по умолчанию использует HTTPS поверх TCP?","443","80","22","Для HTTPS обычно используется TCP 443."],
    ["Зачем нужен DNS при открытии сайта по имени?","Получить IP по имени","Выбрать MAC шлюза","Назначить номер VLAN","Записи A и AAAA связывают имена с адресами."],
    ["Какой носитель передаёт данные световыми импульсами?","Оптоволокно","Витая пара","Коаксиальный кабель","Волокно проводит свет, медные линии передают электрический сигнал."],
    ["Что означает full duplex?","Приём и передача одновременно","Передача по очереди","Только приём","Оба направления могут работать в одно время."],
    ["Для чего служит поле TTL в IPv4?","Ограничивает число переходов","Задаёт скорость порта","Указывает номер VLAN","Маршрутизаторы уменьшают TTL при пересылке."],
    ["Что добавляется к данным по мере движения вниз по стеку?","Заголовки протоколов","Новые приложения","Дополнительные физические линии","Этот процесс называется инкапсуляцией."],
    ["В каком порядке вложены данные обычного HTTP поверх TCP и IPv4, от внешнего к внутреннему?","Ethernet → IP → TCP → HTTP","HTTP → IP → Ethernet → TCP","IP → TCP → Ethernet → HTTP","Кадр несёт IP-пакет, внутри которого находится TCP-сегмент."],
    ["Как называется доставка одному конкретному получателю?","Unicast","Broadcast","Multicast","Unicast адресован одной конечной точке."]
  ],
  "1.2": [
    ["Какой протокол использует обычный IPv4 ping?","ICMP","TCP","UDP","Обычный ping обменивается ICMP Echo Request и Echo Reply."],
    ["Что показывает RTT в ping?","Время туда и обратно","Только время до узла","Скорость канала","Измеряется промежуток между отправкой запроса и получением ответа."],
    ["Из 20 пакетов вернулись 18. Какова доля потерь?","10%","2%","20%","Два из двадцати составляют одну десятую."],
    ["IP сайта доступен, имя не разрешается. Что проверить первым?","DNS","Выбор Root Bridge","Скорость порта","Проверка разрешения имён отделяет проблему DNS от IP-связности."],
    ["Чем посмотреть путь через промежуточные маршрутизаторы в Windows?","tracert","arp -a","ipconfig","tracert отправляет пробы с растущим TTL."],
    ["Что обычно возвращает маршрутизатор, когда TTL пробы истёк?","ICMP Time Exceeded","TCP SYN","ARP Reply","Так traceroute узнаёт адрес очередного перехода."],
    ["В середине трассы звёздочки, но цель отвечает. Что доказано?","Нет ответа на часть проб","Линия обязательно оборвана","У цели отключён IP","Промежуточный узел может ограничивать ответы ICMP."],
    ["Как посмотреть адреса интерфейсов в Linux?","ip addr","ip route","ip neigh","Команда ip addr показывает адреса интерфейсов."],
    ["Как посмотреть маршруты в Linux?","ip route","ip link","ip neigh","В основной таблице видны префиксы и шлюзы."],
    ["Как увидеть соседей IPv4 и IPv6 в Linux?","ip neigh","ip addr","ip rule","В таблице соседей связаны сетевые и канальные адреса."],
    ["Что покажет ipconfig /all в Windows?","Параметры адаптеров и DNS","Дерево STP","Таблицу MAC коммутатора","В расширенном выводе есть параметры адресации и служб."],
    ["Какой режим порта типичен для ПК в одной VLAN без тегов?","Access","Trunk с тегами","Routed","Access связывает нетегированный трафик ПК с одной VLAN данных."],
    ["Как передать несколько VLAN по одной линии между коммутаторами?","Trunk 802.1Q","Один access-порт","Отключить VLAN","На транке теги различают несколько VLAN."],
    ["Что проверить, если через trunk проходит VLAN 10, но не проходит VLAN 20?","Список разрешённых VLAN","DNS на сервере","TTL клиента","VLAN 20 должна быть разрешена на обоих концах и существовать на коммутаторах."],
    ["К какой VLAN обычно относят нетегированный кадр на Cisco 802.1Q trunk?","Native VLAN","Самой большой VLAN","Любой разрешённой VLAN","Оба конца транка должны согласованно трактовать нетегированные кадры."],
    ["По какому полю мост изучает расположение отправителя?","MAC источника","MAC назначения","Порт TCP","Адрес отправителя связывается с входным портом в этой VLAN."],
    ["Что делает обычный мост с неизвестным unicast без ограничений?","Рассылает по другим активным портам VLAN","Отправляет во все VLAN","Передаёт только шлюзу","Неизвестный адрес ищется через рассылку внутри своего сегмента."],
    ["Что произойдёт, если MAC назначения изучен на том же порту, откуда пришёл кадр?","Мост отфильтрует кадр","Кадр уйдёт обратно","Кадр попадёт в другую VLAN","Пересылка внутри того же сегмента через мост не требуется."],
    ["Для чего нужен STP?","Предотвращать петли L2","Назначать IP","Переводить имена в адреса","STP оставляет активную топологию без циклов."],
    ["Как выбирается Root Bridge в одном экземпляре STP?","Минимальный Bridge ID","Максимальный Bridge ID","Максимальное число портов","Лучшим считается наименьший идентификатор моста."],
    ["При равном приоритете в одной VLAN какой мост победит?","С меньшим MAC","С большим MAC","С меньшим IP","MAC разрешает равенство остальных частей Bridge ID."],
    ["Какой приоритет выгоднее для избрания корнем при прочих равных?","4096","8192","32768","Чем меньше значение, тем предпочтительнее мост."],
    ["Какие сообщения передают информацию STP?","BPDU","LSA","DHCP Offer","Коммутаторы обмениваются служебными кадрами с данными о дереве."],
    ["Какой порт некорневого моста даёт лучший путь к корню?","Root port","Designated port другого моста","Любой access-порт","Для каждого дерева некорневой мост выбирает один корневой порт."],
    ["Сколько корневых портов у самого Root Bridge в данном дереве?","0","1","По одному на VLAN","Корню не нужен путь к самому себе."],
    ["Два пути к одному корню имеют стоимость 8 и 19. Какой предпочтительнее?","8","19","Оба одновременно","STP предпочитает меньшую суммарную стоимость пути."],
    ["Какое состояние классического STP изучает MAC, но ещё не пересылает пользовательские кадры?","Learning","Listening","Forwarding","Изучение адресов начинается до обычной пересылки."],
    ["Какая роль RSTP обозначает запасной путь к корню через другой мост?","Alternate","Root","Designated","Alternate может взять на себя роль корневого порта."],
    ["Какой симптом характерен для активной петли Ethernet?","Широковещательный шторм","Одно имя DNS не найдено","Истёк срок аренды DHCP","Копии широковещательных кадров могут многократно циркулировать."],
    ["Какой режим Cisco Packet Tracer удобен для пошагового разбора кадров?","Simulation","Realtime","Physical Workspace","В Simulation можно последовательно просматривать события обмена."]
  ],
  "2.1": [
    ["Какая маска соответствует /26?","255.255.255.192","255.255.255.224","255.255.255.128","В последнем октете два старших бита равны единице."],
    ["Сколько обычных адресов узлов доступно в IPv4 /27?","30","32","28","Из 32 адресов исключаем адрес сети и широковещательный."],
    ["Какой адрес сети у 192.168.10.77/26?","192.168.10.64","192.168.10.0","192.168.10.76","Шаг сетей 64. Число 77 лежит в блоке 64–127."],
    ["Какой broadcast у 10.1.1.32/28?","10.1.1.47","10.1.1.48","10.1.1.63","Блок из 16 адресов заканчивается на 47."],
    ["Какой узел в той же подсети, что 10.0.0.129/25?","10.0.0.200","10.0.0.126","10.0.1.130","Сеть охватывает адреса 10.0.0.128–255."],
    ["Какой самый маленький по вместимости блок подойдёт для 50 узлов?","/26","/27","/25","В /26 доступны 62 адреса узлов, в /27 только 30."],
    ["На сколько сетей /26 делится одна /24?","4","2","8","Два дополнительных бита дают четыре комбинации."],
    ["Какая запись обозначает маршрут по умолчанию для IPv4?","0.0.0.0/0","0.0.0.0/32","127.0.0.0/8","Префикс нулевой длины совпадает с любым адресом."],
    ["Какой маршрут выберут для 10.2.3.4 из трёх активных?","10.2.3.0/24","10.2.0.0/16","10.0.0.0/8","При пересылке выигрывает самый длинный совпавший префикс."],
    ["Узел 192.168.1.10/24 отправляет пакет на 192.168.1.20/24. Кого ищет ARP в обычной LAN?","Самого адресата","Шлюз по умолчанию","DNS-сервер","Оба адреса принадлежат одной подключённой сети."],
    ["Что означает next hop маршрута?","Следующий узел пересылки","Конечное приложение","Срок действия записи","Маршрут указывает соседний узел на пути к цели."],
    ["Зачем нужен обратный маршрут при проверке ping?","Чтобы ответ дошёл до источника","Чтобы назначить MAC","Чтобы включить VLAN","Запрос и ответ требуют доступности в обоих направлениях."],
    ["Какой маршрут обычно появляется автоматически при активации адресованного интерфейса?","Connected","Статический по умолчанию","Полученный по BGP","Маршрутизатор знает непосредственно подключённый префикс."],
    ["Какой из адресов входит в частный блок RFC 1918?","172.20.1.1","172.32.1.1","172.15.1.1","В блок входят адреса от 172.16.0.0 до 172.31.255.255."],
    ["Какой адрес узла допустим в 192.0.2.8/30?","192.0.2.10","192.0.2.8","192.0.2.11","Адреса узлов в этом блоке заканчиваются на 9 и 10."],
    ["Как одному физическому порту маршрутизатора обслуживать несколько VLAN по trunk?","Подынтерфейсы 802.1Q","Несколько DNS-записей","Один access-порт","Каждому подынтерфейсу сопоставляют тег VLAN и IP-адрес."],
    ["Как называется логический интерфейс VLAN на L3-коммутаторе Cisco?","SVI","BPDU","PDU","SVI предоставляет IP-интерфейс для VLAN."],
    ["Что увидим в show ip interface brief на Cisco IOS?","Адреса и состояния интерфейсов","Все правила ACL","Аренды DHCP клиентов","Сводка показывает IP, состояние интерфейса и протокола."],
    ["Что обычно значит administratively down в Cisco IOS?","Интерфейс отключён в конфигурации","Нет записи DNS","Перегружен канал","Состояние связано с административным отключением порта."],
    ["Какой шаг начинает обычный процесс DORA в DHCPv4?","Discover","Offer","Request","Новый клиент ищет доступные DHCP-серверы."],
    ["Чем сервер предлагает IPv4-адрес после Discover?","Offer","Request","Release","Сервер отправляет предложение с параметрами аренды."],
    ["Как клиент выбирает одно из предложений DHCPv4?","Посылает Request","Посылает ACK","Посылает Offer","В фазе выбора клиент сообщает, чьё предложение принимает."],
    ["Чем DHCPv4-сервер подтверждает аренду?","ACK","NAK","Discover","ACK подтверждает параметры, NAK отклоняет запрос."],
    ["Какой транспорт использует DHCPv4?","UDP","TCP","ICMP","Клиент и сервер используют UDP."],
    ["На какой UDP-порт DHCPv4-сервера направляется запрос клиента?","67","68","53","Сервер принимает на 67, клиент на 68."],
    ["Что передаёт DHCPv4 option 3?","Адреса шлюзов","Адреса DNS","Время аренды","Параметр Router сообщает маршрутизаторы подсети."],
    ["Что передаёт DHCPv4 option 6?","Адреса DNS","Маску","Шлюз","Это список DNS-серверов для клиента."],
    ["Как обслуживать клиентов из другой подсети одним DHCP-сервером?","Настроить DHCP relay","Увеличить TTL broadcast","Добавить статическую ARP-запись","Агент ретрансляции передаёт запрос серверу через границу L3."],
    ["Как исключить выдачу статического адреса принтера другим клиентам?","Исключить адрес из динамического пула","Увеличить аренду","Сменить DNS","Динамическая выдача не должна пересекаться со статическими назначениями."],
    ["У Windows-клиента адрес 169.254.8.9/16 вместо ожидаемой аренды. Что проверить?","Доступность DHCP","Только доступность DNS","Настройки HTTP-прокси","Локальный адрес часто назначается, когда ответ DHCP не получен."]
  ],
  "2.2": [
    ["Какой механизм меняет адрес источника при выходе клиента в интернет?","SNAT","DNAT","STP","Source NAT подменяет исходный адрес."],
    ["Какой механизм меняет адрес назначения у входящего пакета?","DNAT","SNAT","LACP","Destination NAT переписывает адрес назначения."],
    ["Что позволяет многим клиентам делить один внешний IPv4-адрес?","PAT","Один статический NAT 1:1","VLAN tagging","PAT различает потоки с помощью транспортных портов."],
    ["Какое сопоставление задаёт статический NAT 1:1?","Постоянную пару адресов","Случайный адрес при каждом пакете","Общий MAC всех узлов","Администратор фиксирует соответствие локального и внешнего IP."],
    ["Что произойдёт при исчерпании пула динамического NAT без PAT?","Новому узлу может не хватить трансляции","Автоматически добавится адрес","Включится IPv6","Для нового отображения требуется свободный адрес."],
    ["Два клиента используют один внешний IP и один сервер TCP. Что может отличать их у сервера?","Внешние порты источника","VLAN клиента","MAC клиента","PAT назначает отличающиеся пары адреса и порта."],
    ["Для чего нужна таблица трансляций PAT?","Вернуть ответ нужному клиенту","Выбрать корень STP","Создать VLAN","Обратное соответствие связывает внешний поток с внутренним."],
    ["Как в Cisco IOS увидеть действующие трансляции NAT?","show ip nat translations","show ip route","show interfaces trunk","Таблица показывает внутренние и внешние адреса отображений."],
    ["Какой адрес Cisco NAT называет inside local?","Адрес внутреннего узла в локальной сети","Адрес внешнего DNS","Внешнее представление внутреннего узла","Inside local описывает внутренний узел со стороны локальной сети."],
    ["Меняется ли порт приложения при каждом статическом NAT только адресов?","Нет, меняется адрес","Да, всегда","Меняется только MAC","Трансляция адреса без трансляции портов сохраняет номер порта."],
    ["В каком порядке обычный ACL Cisco IOS проверяет правила?","Сверху вниз до первого совпадения","От самого длинного префикса","Снизу вверх","Первое подходящее правило определяет результат."],
    ["Чем заканчивается непустой IPv4 ACL Cisco IOS, если ничего не совпало?","Неявным deny","Неявным permit","Перезапуском проверки","Разрешения нужно задавать явно."],
    ["По чему фильтрует стандартный IPv4 ACL Cisco IOS?","По IP источника","По порту назначения","По TCP-флагам","Стандартный список проверяет адрес источника."],
    ["Какой ACL нужен для отбора только TCP-трафика на порт 443 в Cisco IOS?","Расширенный","Стандартный IPv4","Только список VLAN","Расширенный ACL учитывает протокол и порты."],
    ["Какая wildcard-маска соответствует /24 в Cisco ACL?","0.0.0.255","255.255.255.0","0.0.255.255","Последние восемь бит не проверяются."],
    ["Какое значение бита wildcard требует точного совпадения?","0","1","Любое","Ноль означает проверить соответствующий бит адреса."],
    ["Какая wildcard-маска задаёт один хост?","0.0.0.0","255.255.255.255","0.0.0.1","При нулевой маске должны совпасть все биты."],
    ["В ACL сначала permit ip any any, затем deny для узла. Что произойдёт с его IPv4-пакетом?","Будет разрешён","Будет запрещён","Зависит от длины маски deny","Пакет совпал с первым правилом."],
    ["Что означает направление in у ACL на интерфейсе маршрутизатора?","Пакет входит через этот интерфейс","Пакет покидает интерфейс","Пакет создан только самим маршрутизатором","Направление определяется относительно интерфейса."],
    ["Что проверить, если ACL создан, но не фильтрует транзитный трафик?","Привязку к интерфейсу и направление","Срок аренды DHCP","Имя устройства","Список правил применяется в конкретной точке обработки."],
    ["Что показывает рост счётчика совпадений правила ACL?","Пакеты совпадают с условием","Удалённый сервис исправен","Весь маршрут доступен","Счётчик подтверждает только попадание в правило."],
    ["Какой протокол согласует объединение каналов разных производителей?","LACP","STP","HSRP","LACP согласует участников логического канала."],
    ["Какая пара режимов LACP может начать согласование?","Active и passive","Passive и passive","Passive и статический on","Активная сторона начинает обмен LACPDU."],
    ["Что произойдёт при passive с обеих сторон LACP без других настроек?","Согласование не начнётся","Оба порта станут active","Появятся два агрегата","Обе стороны ждут инициативу соседа."],
    ["Четыре линии по 1 Гбит/с в LAG с хешированием по потоку. Каков потолок одного потока в одном направлении?","1 Гбит/с","4 Гбит/с","8 Гбит/с","Один поток закреплён за одной физической линией."],
    ["Что видит STP вместо правильно собранного EtherChannel?","Один логический порт","По корню на каждую линию","Новую VLAN","STP работает с логическим интерфейсом агрегата."],
    ["Какое условие важно при сборке L2-агрегата из trunk-портов?","Согласованные настройки VLAN","Разные native VLAN на каждом участнике","Разные режимы access и trunk","Участники должны иметь совместимые параметры передачи кадров."],
    ["В какой топологии все конечные узлы подключены к одному центру?","Звезда","Кольцо","Полносвязная сеть","У звезды есть центральный узел."],
    ["Сколько двусторонних связей нужно для полной сетки из четырёх узлов?","6 связей","4 связи","12 связей","Каждая пара соединена один раз. Получаем 4 × 3 / 2."],
    ["Что обычно даёт стек коммутаторов администратору?","Управление как единым устройством","Отмену всех VLAN","Обязательное шифрование портов","Несколько участников стека образуют логический коммутатор."]
  ],
  "3.1": [
    ["Где удобно проверять отказоустойчивость до изменения рабочей сети?","В изолированной лаборатории","На единственном рабочем шлюзе","Только в таблице адресов","В EVE-NG или GNS3 можно собрать модель с резервными путями."],
    ["Зачем при моделировании сетевых устройств следить за доступной памятью хоста?","Виртуальные узлы делят ресурсы хоста","ОЗУ определяет длину IPv4","Память меняет стоимость OSPF","Нехватка ресурсов может влиять на поведение модели."],
    ["Что в MLAG означает multi-chassis?","Линии агрегата идут на разные шасси","Агрегат объединяет подсети","Сеть использует несколько MTU","Два согласованных коммутатора могут выглядеть одним партнёром LACP."],
    ["Что видит сервер с одним LACP-агрегатом к исправной паре MLAG?","Один логический агрегат","Обязательные два шлюза","Две независимые таблицы маршрутизации","Пара выступает согласованным партнёром агрегирования."],
    ["Для чего служит peer link в типичной паре MLAG?","Связь и синхронизация между партнёрами","Раздача адресов клиентам","Приём DNS-запросов","Соседи обмениваются состоянием и при необходимости трафиком."],
    ["Что проверяет отдельный канал keepalive в MLAG?","Жив ли второй коммутатор","Срок аренды адреса","Состав таблицы DNS","Это дополнительный сигнал доступности партнёра."],
    ["Как называют ситуацию, когда оба изолированных партнёра считают себя единственными активными?","Split brain","Route summarization","Path MTU","Устройства потеряли согласованность ролей."],
    ["Какой отказ имитировать для проверки подключения к двум шасси MLAG на стенде?","Остановку одного шасси","Смену домена DNS","Перезапуск браузера","Нужно убедиться, что трафик продолжит идти через второе шасси."],
    ["Какую проблему решают HSRP и VRRP?","Отказ шлюза первого перехода","Исчерпание DHCP-пула","Фрагментацию кадров","Клиенты используют виртуальный шлюз, который может сменить активное устройство."],
    ["Какой шлюз прописать клиентам при обычной схеме HSRP?","Виртуальный IP группы","IP только резервного роутера","Адрес сети VLAN","Виртуальный адрес остаётся доступным при смене роли."],
    ["Как называется пересылающий трафик шлюз HSRP?","Active","Standby","Listen","Active обслуживает виртуальный шлюз группы."],
    ["У двух кандидатов HSRP при начальных выборах приоритеты 110 и 90. Кто предпочтительнее?","110","90","Приоритет не важен","HSRP предпочитает больший приоритет."],
    ["Зачем используют preempt в HSRP?","Вернуть роль узлу с большим приоритетом","Установить одинаковые IP интерфейсов","Увеличить MTU","Восстановившийся предпочтительный узел может вернуть активную роль."],
    ["Что даёт отслеживание uplink с понижением приоритета шлюза?","Передачу роли при потере пути вверх","Изменение порта TCP","Шифрование кадров","Без отслеживания локальный интерфейс шлюза может оставаться доступным."],
    ["Какая величина приоритета VRRP зарезервирована за владельцем IP?","255","100","0","Для владельца виртуального адреса предусмотрен наивысший приоритет."],
    ["Что измеряет IP MTU интерфейса?","Максимальный размер IP-пакета без фрагментации на этом канале","Только полезные данные TCP","Время жизни пакета","IP MTU включает заголовок IP и его содержимое."],
    ["Почему в туннеле полезный MTU часто меньше физического?","Добавляются внешние заголовки","Меняется порт DNS","Исчезает IP-заголовок","Инкапсуляция занимает часть доступного размера пакета."],
    ["IPv4 MTU 1500, заголовки IPv4 и TCP по 20 байт. Сколько остаётся для данных TCP?","1460 байт","1480 байт","1500 байт","Вычитаем оба заголовка."],
    ["Что запрещает флаг DF в IPv4?","Фрагментацию пакета","Пересылку через шлюз","Ответ ICMP","Пакет с DF нельзя разделить для более узкого канала."],
    ["Что определяет Path MTU?","Минимальный MTU вдоль пути","Максимальный MTU на любом участке","Число маршрутизаторов","Наименьший размер ограничивает пакет без фрагментации."],
    ["Для чего нужен GRE?","Инкапсулировать трафик в другой протокол","Раздавать IP-адреса","Выбирать корневой мост","GRE позволяет создать логический туннель поверх транспортной сети."],
    ["Что сам по себе базовый GRE не обеспечивает?","Шифрование полезных данных","Инкапсуляцию","Указание типа вложенного протокола","Для конфиденциальности нужен отдельный механизм защиты."],
    ["Что нужно для работы GRE поверх IP между двумя площадками?","Достижимость внешних адресов туннеля","Одинаковая LAN на обеих сторонах","Общий Root Bridge","Для доставки внешнего пакета нужен маршрут через транспортную сеть."],
    ["Какой номер IP-протокола используется для GRE?","47","50","89","GRE обозначается значением 47 в поле Protocol."],
    ["Внешний IPv4 без опций и минимальный GRE добавляют сколько байт?","24","4","40","Внешний IPv4 занимает 20 байт, минимальный GRE ещё 4."],
    ["Что такое IPsec?","Набор механизмов защиты IP-трафика","Протокол выбора маршрута","Тип медного кабеля","IPsec позволяет защищать обмен на сетевом уровне."],
    ["Какой протокол IPsec может обеспечивать конфиденциальность данных?","ESP","AH","GRE","При включённом шифровании ESP защищает содержимое."],
    ["Что защищается как вложенная часть в туннельном режиме ESP с шифрованием?","Исходный IP-пакет целиком","Только MAC назначения","Только внешний IP-заголовок","Исходный заголовок и данные помещаются внутрь нового пакета."],
    ["Для чего в типичном IPsec VPN нужен IKE?","Согласовать параметры защищённого обмена","Выбрать Root Bridge","Раздать адреса всем VLAN","IKE устанавливает и обслуживает ассоциации безопасности."],
    ["Почему после совмещения GRE и IPsec ещё раз проверяют MTU?","Учитывают накладные расходы обоих механизмов","Нужно изменить MAC каждого клиента","MTU всегда удваивается","Дополнительные заголовки уменьшают доступный размер вложенного пакета."]
  ],
  "3.2": [
    ["К какому классу IGP относится OSPF?","Состояния каналов","Дистанционно-векторный","Вектор пути BGP","Маршрутизаторы собирают описание топологии и вычисляют пути."],
    ["Как называется алгоритм расчёта кратчайших путей в OSPF?","SPF Дейкстры","Алгоритм STP","Хеширование LACP","SPF строит дерево кратчайших путей от данного маршрутизатора."],
    ["Что хранит LSDB OSPF?","Объявления о состоянии связей","Только активные TCP-сессии","Аренды DHCP","LSDB содержит LSA, по которым строится представление топологии."],
    ["Какие пакеты OSPF обнаруживают и поддерживают соседей?","Hello","DB Description","Link State Ack","Периодические Hello используются для контроля соседства."],
    ["Какой IP-протокол использует OSPFv2?","89","TCP 179","UDP 520","OSPF работает непосредственно поверх IP с номером 89."],
    ["Два пути OSPF одного типа имеют стоимость 20 и 35. Какой предпочтительнее?","20","35","Зависит только от Router ID","Для путей одного класса сравнивают суммарную стоимость."],
    ["Стоимость двух последовательных каналов OSPF равна 10 и 25. Какова сумма до конца пути?","35","25","15","Метрика пути складывается из стоимостей его участков."],
    ["Какой номер имеет магистральная область OSPF?","0","1","255","Backbone обозначается Area 0."],
    ["Как называется маршрутизатор на границе областей OSPF?","ABR","DR","Route Reflector","Area Border Router соединяет области OSPF."],
    ["Кто вводит внешние маршруты в OSPF при перераспределении?","ASBR","BDR","Коммутатор L2","AS Boundary Router объявляет внешние для OSPF пути."],
    ["Какое состояние означает полную синхронизацию базы с соседом OSPF?","Full","Init","ExStart","Соседство завершило обмен базой."],
    ["Почему два DROther в общей broadcast-сети могут оставаться в 2-Way?","Так предусмотрена работа с DR и BDR","Обязательно различается MTU","Это всегда ошибка аутентификации","Полную смежность DROther строят с DR и BDR."],
    ["Где OSPF обычно не проводит выборы DR и BDR?","Point-to-point","Broadcast Ethernet","NBMA","На линии точка-точка нет необходимости в выделенном маршрутизаторе."],
    ["Как исключить интерфейс из выборов DR в OSPFv2?","Назначить приоритет 0","Назначить 255","Поднять стоимость до 100","Нулевой приоритет исключает кандидата из выборов."],
    ["У кандидатов OSPF приоритеты 1 и 5. Кто предпочтительнее при одновременных выборах DR?","5","1","С меньшим MAC","Выше приоритет интерфейса — выше предпочтение на выборах."],
    ["На общем сегменте OSPF разные Hello и Dead интервалы. Что произойдёт?","Соседство не установится","Автоматически выберут большие","Станут соседями только в Area 0","Эти параметры в Hello должны совпадать."],
    ["Соседи OSPF застряли в ExStart при разных IP MTU. Что проверить первым?","MTU обоих интерфейсов","Порт DHCP","Список записей DNS","Несовпадение MTU может помешать обмену описаниями баз."],
    ["Что описывает LSA типа 1 в OSPFv2?","Связи маршрутизатора в области","Внешний маршрут из BGP","Только маршрут по умолчанию","Router LSA относится к своей области."],
    ["Кто создаёт Network LSA типа 2 в транзитной broadcast-сети OSPFv2?","DR","Каждый клиент VLAN","Только BDR","Выделенный маршрутизатор описывает подключённые маршрутизаторы."],
    ["Какие внешние LSA не распространяются в обычную stub-область?","Тип 5","Тип 1","Тип 2","Stub ограничивает распространение внешних маршрутов AS."],
    ["Что представляет AS в BGP?","Автономную систему","Область OSPF","Сегмент Ethernet","Автономная система проводит согласованную политику маршрутизации."],
    ["Какой транспорт и порт используются для приёма соединений BGP?","TCP 179","UDP 179","TCP 443","BGP устанавливает соединение поверх TCP."],
    ["Соседи BGP в разных автономных системах образуют какой тип сессии?","eBGP","iBGP","OSPF","External BGP связывает разные AS."],
    ["Как называется сессия BGP между узлами одной AS?","iBGP","eBGP","LACP","Internal BGP передаёт информацию внутри автономной системы."],
    ["Когда BGP может нормально обмениваться маршрутами?","Established","Idle","Connect","После согласования сессии соседи могут обмениваться UPDATE."],
    ["Каким сообщением BGP объявляют и отзывают маршруты?","UPDATE","KEEPALIVE","OPEN","UPDATE несёт информацию о доступности префиксов."],
    ["Какой атрибут BGP содержит последовательность автономных систем?","AS_PATH","NEXT_HOP","MED","AS_PATH отражает прохождение объявления через AS."],
    ["Какой LOCAL_PREF предпочтительнее при прочих равных?","200","100","50","Большее значение повышает предпочтение пути внутри AS."],
    ["Что обычно делает BGP с путём, содержащим собственную AS в AS_PATH?","Отклоняет как петлю","Назначает максимальный приоритет","Публикует во все области OSPF","Проверка пути предотвращает возврат маршрута в ту же AS."],
    ["Что нужно для использования BGP-маршрута с заданным NEXT_HOP?","Достижимость следующего узла","Одинаковый MAC соседей","Совпадение VLAN во всех AS","Маршрутизатор должен найти путь к указанному NEXT_HOP."]
  ],
  "3.3": [
    ["Какую задачу решает VRF?","Разделяет таблицы маршрутизации","Увеличивает скорость линии","Синхронизирует время","Каждый экземпляр хранит свой набор маршрутов."],
    ["Можно ли использовать 10.1.0.0/24 у двух клиентов в разных изолированных VRF?","Да, таблицы независимы","Нет, всегда нужен NAT","Да, только в одной VLAN","Одинаковый адрес может встречаться в разных контекстах маршрутизации."],
    ["Какая таблица используется при обычной маршрутизации пакета с интерфейса VRF BLUE?","BLUE","Всегда глобальная","Всегда RED","Входной интерфейс задаёт контекст поиска маршрута."],
    ["Есть ли автоматический обмен маршрутами между изолированными VRF?","Нет, нужен явно настроенный обмен","Да, для всех маршрутов","Только для маршрутов /32","Изоляция сохраняется, пока не настроен обмен."],
    ["Что называют route leaking?","Выборочный обмен маршрутами между таблицами","Потерю пакетов при перегрузке","Перевод IP в MAC","Правила позволяют передавать только нужные префиксы."],
    ["Чем отличается VRF от VLAN?","VRF разделяет маршрутизацию, VLAN — сегменты L2","Обе работают только на L1","VLAN создаёт VPN-туннель","Механизмы относятся к разным уровням сети."],
    ["Маршрут виден глобально, но трафик приходит в VRF RED. Где искать маршрут для него?","В RED","Только в таблице MAC","В любой другой VRF","Маршрут в глобальной таблице может быть недоступен для RED."],
    ["Как проверить путь именно в VRF BLUE с самого маршрутизатора?","Запустить ping в контексте BLUE","Проверить только глобальный ping","Открыть список VLAN","Для локальной пробы нужно выбрать верный контекст."],
    ["Что такое VRF Lite в обычной схеме?","Локальное разделение таблиц без обязательного MPLS","Метод шифрования IP","Сжатие маршрутов","Несколько таблиц можно использовать без MPLS-магистрали."],
    ["Как подключить две VRF к общей службе с минимальной связностью?","Открыть только нужные маршруты и доступ","Объединить все таблицы","Удалить все фильтры","Для сервиса нужны прямой и обратный пути с ограниченным доступом."],
    ["Что делает RD в BGP/MPLS L3VPN?","Различает совпадающие IPv4-префиксы","Шифрует клиентские данные","Устанавливает TCP-сессию","Route Distinguisher формирует отличающиеся VPN-адреса."],
    ["Что помогает определить, какие VPN-маршруты импортировать в VRF?","Route Target","Root Bridge ID","Номер TCP-порта","Политика импорта может сопоставлять Route Target маршрута."],
    ["Что означает site-to-site VPN?","Туннель между сетями площадок","Только доступ одного браузера","Связь двух портов на хабе","Шлюзы объединяют удалённые сегменты через транспортную сеть."],
    ["Какой VPN обычно нужен сотруднику с ноутбуком для подключения к офису?","Remote access","Только site-to-site между шлюзами","MLAG","Клиент подключается к инфраструктуре удалённого доступа."],
    ["Что такое split tunneling?","Через VPN идут только выбранные направления","Отключение туннеля каждый час","Два одинаковых адреса шлюза","Остальной трафик использует обычный выход."],
    ["Куда обычно идёт интернет-трафик клиента при полном VPN-туннеле?","Через VPN-шлюз","Только через локальный DNS","Никуда по определению","В полном туннеле маршрут для общего трафика направлен в VPN."],
    ["Почему одинаковая подсеть дома и в офисе мешает удалённому доступу?","Конфликтуют маршруты к одним адресам","Исчезают записи STP","Уменьшается номер порта","Клиент может считать удалённый узел локальным."],
    ["VPN подключён, внутренний адрес пингуется, а имя не определяется. Где искать проблему?","В DNS для внутреннего домена","В выборе DR","В агрегации портов","IP-путь уже работает, осталось проверить разрешение имён."],
    ["Какой транспорт использует WireGuard для внешних пакетов?","UDP","TCP","ICMP","Вложенный IP-трафик переносится внутри UDP."],
    ["Чем WireGuard идентифицирует настроенного пира?","Открытым ключом","Именем VLAN","MAC первого шлюза","Открытый ключ сопоставляется с настройками пира."],
    ["Что задаёт Endpoint пира WireGuard?","Адрес и UDP-порт удалённой точки","Адрес сети VLAN и её тег","Имя процесса DNS","Это внешняя точка доставки пакетов туннеля."],
    ["Что задают AllowedIPs у пира WireGuard для исходящего трафика внутри интерфейса?","Префиксы назначения для выбора пира","Список номеров TCP-портов","Список имен сайтов","WireGuard сопоставляет адрес назначения с пиром."],
    ["Что проверяется по AllowedIPs после приёма внутреннего пакета WireGuard?","Допустим ли адрес источника у этого пира","Размер оперативной памяти","Значение TTL у DNS","Входной адрес должен соответствовать разрешённому для пира диапазону."],
    ["Для чего используют PersistentKeepalive у пира за NAT?","Поддерживать активность NAT-отображения","Изменять MTU клиента","Переизбирать шлюз VRRP","Периодические пакеты поддерживают состояние при простое."],
    ["Какие транспортные режимы поддерживает OpenVPN?","UDP и TCP","Только ICMP","Только GRE","Режим транспорта согласуют в конфигурациях участников."],
    ["Какие данные обычно передаёт интерфейс TUN в OpenVPN?","IP-пакеты","Кадры Ethernet с MAC","Только запросы DNS","TUN представляет интерфейс третьего уровня."],
    ["Что передаёт интерфейс TAP в OpenVPN?","Кадры Ethernet","Только заголовки TCP","Только пакеты OSPF","TAP представляет виртуальный Ethernet-интерфейс."],
    ["У туннеля есть связь между шлюзами, но не между LAN. Что проверить дальше?","Маршруты LAN и пересылку на обоих шлюзах","Только имя туннеля","Приоритет STP удалённого ПК","Связь конечных точек туннеля не гарантирует транзит через них."],
    ["Маленькие пакеты через VPN проходят, а крупные с DF теряются. Что проверить?","Доступный MTU пути через туннель","Роли Root и Designated","Время аренды DHCP","Внешние заголовки оставляют меньше места для вложенного пакета."],
    ["Как проверить, что VPN работает для конкретного приложения?","Проверить целевой сервис из нужной сети","Посмотреть только значок подключения","Проверить лишь внешний адрес шлюза","Тест должен охватывать маршрут, разрешения и сам сервис."]
  ],
  "common": [
    ["К какому устройству обычно подключают несколько проводных ПК в одной локальной сети для коммутации кадров?","Коммутатор","Медиаконвертер с двумя портами","Пассивная патч-панель","Коммутатор изучает MAC и пересылает кадры."],
    ["Что соединяет разные IP-подсети по таблице маршрутов?","Маршрутизатор","Обычный повторитель","Пассивный разветвитель","Для передачи между подсетями нужен уровень L3."],
    ["В файле 80 мегабит. Сколько это мегабайт?","10","80","640","В одном байте восемь бит."],
    ["Сколько секунд в идеале займёт передача 100 МБ по линии 100 Мбит/с без накладных расходов?","8","1","0,8","100 мегабайт содержат 800 мегабит."],
    ["Как называется сеть в пределах одного офиса в отличие от глобальной сети?","LAN","WAN","SAN хранения данных","LAN обозначает локальную сеть."],
    ["Что такое задержка передачи в сети?","Время доставки","Количество переданных байтов","Доля потерянных пакетов","Задержка измеряется единицами времени."],
    ["Что называют джиттером?","Изменение задержки пакетов","Постоянную скорость порта","Количество узлов","Для голоса важна стабильность времени доставки."],
    ["Из 100 проб получено 97 ответов. Какая доля проб осталась без ответа?","3%","97%","0,3%","Не вернулись 3 ответа из 100."],
    ["Что означает аббревиатура NIC в контексте ПК?","Сетевой адаптер","Имя узла","Сетевой маршрут","Адаптер соединяет устройство со средой передачи."],
    ["Какое соединение обычно не требует кабеля до ноутбука?","Wi-Fi","Ethernet по меди","Оптика до адаптера","Wi-Fi использует радиоканал."],
    ["Что обозначает SSID в Wi-Fi?","Имя беспроводной сети","Пароль пользователя","Адрес шлюза","SSID позволяет различать сети."],
    ["У ноутбука есть связь с Wi-Fi, но сайт не открывается. Что уже известно?","Беспроводное подключение установлено","DNS точно исправен","Сервер сайта точно недоступен","Подключение к точке ещё не проверяет доступность приложения."],
    ["Как называется узел, запрашивающий веб-страницу у сервера?","Клиент","Повторитель","Шлюз провайдера","Клиент инициирует запрос к службе."],
    ["Какое имя обычно указывает на собственный компьютер?","localhost","gateway","broadcast","localhost обозначает локальный узел."],
    ["Какой адрес IPv4 обычно используют для проверки локального стека?","127.0.0.1","192.0.2.1","255.255.255.255","Это адрес петлевого интерфейса."],
    ["Что в IP-настройках определяет границу сетевой части адреса?","Маска или длина префикса","MAC-адрес","Номер порта","Маска отделяет сетевой префикс от части узла."],
    ["Какой сервис обычно автоматически выдаёт клиенту адрес IPv4?","DHCP","DNS","NTP","DHCP передаёт адрес и дополнительные параметры."],
    ["Какой протокол помогает синхронизировать часы устройств?","NTP","HTTP","ARP","NTP нужен для согласования времени, например в журналах."],
    ["Какой протокол используют для защищённого удалённого терминала?","SSH","Telnet","TFTP","SSH защищает сеанс терминала."],
    ["Какая часть https://example.org/help указывает имя узла?","example.org","https","/help","После обозначения схемы следует имя узла."],
    ["Один сайт не открывается, остальные работают. Что логично сравнить первым?","Доступ к этому сайту с другого клиента","Цвет обоих кабелей","Общее число VLAN в компании","Сравнение помогает отделить локальную проблему от общей."],
    ["Что измеряется в Мбит/с?","Скорость передачи данных","Потери пакетов","Время ответа","Мегабиты в секунду показывают объём за единицу времени."],
    ["Какой адрес в обычной домашней сети чаще всего нужен для выхода за пределы подсети?","Шлюз по умолчанию","MAC своего ПК","Адрес локальной петли","Шлюз получает пакеты для удалённых направлений."],
    ["Что описывает физическая топология?","Расположение устройств и соединений","Сроки аренды адресов","Имена доменов","Физическая схема показывает реальные связи."],
    ["Два клиента получили один IPv4 в одном сегменте. Что возможно?","Конфликт адресов","Автоматическое объединение каналов","Увеличение MTU","Один и тот же адрес начинает соответствовать разным узлам."],
    ["Какой тип передачи предназначен для группы подписчиков?","Multicast","Unicast","Broadcast всем узлам","Multicast доставляет данные группе."],
    ["Какая единица меньше секунды ровно в тысячу раз?","Миллисекунда","Микросекунда","Наносекунда","В секунде тысяча миллисекунд."],
    ["Что означает link down на физическом Ethernet-порту?","Физическое соединение не установлено","DNS вернул ошибку","Истёк сертификат сайта","Начать проверку стоит с порта и физической линии."],
    ["Что доказывает успешный ping до шлюза с ПК?","Шлюз ответил на ICMP","Все интернет-сайты доступны","Все порты сервера открыты","Проверен только обмен с адресом шлюза."],
    ["Клиент отправляет 40 Мбит/с в течение 5 секунд. Сколько передано мегабит?","200","8","25","Умножаем скорость на время."]
  ]
}
''',
'test/daily.test.mjs': r'''import {test} from 'node:test'
import assert from 'node:assert/strict'
import {quizzes,calendar,bonus,bank} from '../quiz.mjs'
import {open} from '../db.mjs'
import {createBot} from '../bot.mjs'

const when=Date.parse('2027-01-04T07:00:00Z'),day=86400000
function setup(t,stamp=when){
  const d=open(':memory:')
  t.after(()=>d.db.close())
  d.set('owner',901);d.set('group',-100)
  d.run("INSERT INTO people(id,alias,step) VALUES(1,'Илья',0),(2,'Тимур',6),(3,'Тест',-1)")
  let ms=stamp
  const calls=[]
  const api=async(method,body)=>{
    if(body.text)assert.ok(body.text.length<=4096)
    for(const row of body.reply_markup?.inline_keyboard||[])for(const b of row)
      if(b.callback_data)assert.ok(Buffer.byteLength(b.callback_data)<=64)
    calls.push({method,...body})
    return {message_id:calls.length}
  }
  const clock=()=>ms
  const send=(chat_id,text,keys)=>api('sendMessage',{chat_id,text,reply_markup:{inline_keyboard:keys}})
  const q=quizzes(d,send,'CourseBot',clock)
  const bot=createBot(d,api,'CourseBot',clock)
  const tap=(id,data)=>bot.handle({callback_query:{data,id:'cb',from:{id},message:{chat:{type:'private',id}}}})
  const command=(id,text)=>bot.handle({message:{chat:{id,type:'private'},from:{id},text}})
  const click=(id,text)=>tap(id,calls.at(-1).reply_markup.inline_keyboard.flat().find(b=>b.text.includes(text)).callback_data)
  const answer=(id,r,ok=true)=>q.check(id,r.token,(JSON.parse(r.body).key+(ok?0:1))%3)
  return {d,q,bot,tap,command,click,answer,calls,set:v=>{ms=v},clock,send}
}
test('270 questions, no duplicate prompt, three distinct options, complete keys and explanations',()=>{
  const questions=Object.values(bank).flat()
  assert.ok(questions.length>=270)
  assert.equal(new Set(questions.map(q=>q[0])).size,questions.length)
  for(const rows of Object.values(bank)){
    assert.ok(rows.length>=30)
    for(const r of rows){assert.equal(r.length,5);assert.equal(new Set(r.slice(1,4)).size,3); assert.ok(r[4].length>12)}
  }
})
test('Daily question stays fixed across promotions. No repeat in 30 days or second answer',t=>{
  const {q,answer,d,set}=setup(t)
  const seen=new Set()
  assert.deepEqual(q.issue(3,'day'),[])
  for(let i=0;i<30;i++){
    set(when+i*day)
    const r=q.issue(1,'day')[0]
    assert.equal(r.section,'1.1');seen.add(r.question)
    assert.equal(q.issue(1,'day')[0].token,r.token)
    assert.equal(answer(2,r),null)
    assert.equal(answer(1,r).row.xp,10+bonus(i+1))
    assert.ok(answer(1,r,false).again)
  }
  assert.equal(seen.size,30)
  const r=q.issue(1,'day')[0]
  d.run('UPDATE people SET step=5 WHERE id=1')
  assert.equal(q.issue(1,'day')[0].section,'1.1')
  set(when+30*day)
  assert.equal(answer(1,r),null)
  assert.equal(q.issue(1,'day')[0].section,'3.2')
  assert.equal(q.points(1,q.local(1)).total,590)
})
test('Wrong answer extends streak with no points. Cycle boundaries, 31st day, missed day, month change',t=>{
  const {q,answer,set}=setup(t,Date.parse('2027-01-01T10:00:00Z'))
  let jan
  for(let i=1;i<=35;i++){
    set(Date.parse('2027-01-01T10:00:00Z')+(i-1)*day)
    const x=answer(1,q.issue(1,'day')[0],i!==11).row
    const n=(i-1)%30+1
    assert.equal(x.xp,i===11?0:n<3?10:n<=10?15:n<=20?20:25)
    assert.equal(x.streak,i)
    if(i===31)jan=q.points(1,q.local(1)).monthly
  }
  // 1–4 February are streak days 32–35, i.e. bonus-cycle days 2–5.
  assert.equal(q.points(1,q.local(1)).monthly,10+15+15+15)
  assert.equal(q.points(1,q.local(1)).total,jan+55)
  set(Date.parse('2027-02-06T10:00:00Z'))
  assert.equal(q.live(1,q.local(1)),0)
  assert.equal(answer(1,q.issue(1,'day')[0]).row.streak,1)
})
test('Same weekly questions, frozen after restart. Week expires on local Monday, no impact on streak',t=>{
  const {q,answer,set,d,clock,send}=setup(t)
  const a=q.issue(1,'week'),b=q.issue(2,'week')
  assert.deepEqual(a.map(r=>r.question),b.map(r=>r.question))
  assert.equal(a.length,5);assert.equal(answer(1,a[3]),null)
  assert.equal(answer(1,a[0]).row.xp,5)
  set(when+6*day+13*3600000)
  const resumed=quizzes(d,send,'CourseBot',clock).issue(1,'week')
  assert.equal(resumed[0].xp,5)
  for(const r of resumed.slice(1))assert.equal(answer(1,r).row.xp,5)
  assert.equal(q.points(1,q.local(1)).total,25)
  assert.equal(q.live(1,q.local(1)),0)
  set(when+7*day-10*3600000)
  assert.equal(answer(2,b[0]),null)
  const week2=q.issue(1,'week')
  assert.ok(week2.every(x=>!a.some(y=>y.question===x.question)))
  const all=new Set(a.map(r=>r.question))
  for(let i=1;i<6;i++){
    set(when+i*7*day)
    q.issue(1,'week').forEach(r=>all.add(r.question))
  }
  assert.equal(all.size,30)
})
test('Zone scheduling at 10:00, no duplicate on restart, opt out and one attempt across zone switch',async t=>{
  const {d,q,set,clock,send,calls,answer}=setup(t,when-6*3600000-60000)
  await q.changeZone(2,'Asia/Yakutsk')
  calls.length=0
  await q.tick();assert.equal(calls.length,0)
  set(when-6*3600000);await q.tick()
  assert.equal(calls.length,1);assert.equal(calls[0].chat_id,2)
  await q.tick()
  set(when);await q.tick()
  assert.equal(calls.length,2);assert.equal(calls[1].chat_id,1)
  await quizzes(d,send,'CourseBot',clock).tick()
  assert.equal(calls.length,2)
  const first=q.issue(1,'day')[0]
  answer(1,first)
  await q.changeZone(1,'Pacific/Kiritimati')
  set(when+4*3600000)
  assert.equal(q.issue(1,'day')[0].token,first.token)
  await q.handle(2,false,'off')
  set(when+day-8*3600000)
  calls.length=0
  await q.tick()
  assert.ok(calls.every(r=>r.chat_id!==2))
  assert.equal(q.local(1).zone,'Pacific/Kiritimati')
  assert.equal(calendar(Date.parse('2027-07-14T08:00:00Z'),'Europe/Berlin').time,'10:00')
  assert.equal(calendar(Date.parse('2027-01-14T09:00:00Z'),'Europe/Berlin').time,'10:00')
})
test('Private menu, token replay, shared leaderboard places, weekly resume and owner-only preview',async t=>{
  const {q,calls,click,command,tap,answer}=setup(t)
  await command(1,'/start')
  await click(1,'Вопрос дня')
  const first=q.issue(1,'day')[0]
  await tap(1,'answer:'+first.token+':'+JSON.parse(first.body).key)
  assert.match(calls.at(-1).text,/10 XP/)
  await tap(1,'answer:'+first.token+':0')
  assert.match(calls.at(-1).text,/уже учтён/)
  answer(2,q.issue(2,'day')[0])
  await click(1,'Рейтинги')
  assert.equal(calls.at(-1).text.split('🥇').length,3)
  await click(1,'За всё время')
  await click(1,'Номинации')
  assert.match(calls.at(-1).text,/thanks@CourseBot/)
  await command(1,'/tz +05:30')
  assert.match(calls.at(-1).text,/05:30/)
  await tap(1,'zone'); await click(1,'Другой пояс')
  await tap(1,'blitz');await click(1,'А')
  await click(1,'Дальше')
  assert.match(calls.at(-1).text,/2\/5/)
  await tap(901,'preview');await click(901,'1.1')
  assert.match(calls.at(-1).text,/1\/30/)
  await tap(1,'preview:0:1')
  assert.doesNotMatch(calls.at(-1).text,/2\/30/)
})
test('Group acknowledgement is unique per pair per month. No XP, no self-votes, no unrelated groups',async t=>{
  const {d,bot,q,set}=setup(t)
  const thanks=(actor,to,group=-100)=>bot.handle({message:{chat:{type:'supergroup',id:group},from:{id:actor},reply_to_message:{from:{id:to}},text:'/thanks@CourseBot'}})
  await thanks(1,1);await thanks(1,3);await thanks(1,2,-200)
  assert.equal(d.all('SELECT * FROM gratitude').length,0)
  await thanks(1,2);await thanks(1,2)
  assert.equal(d.all('SELECT * FROM gratitude').length,1)
  assert.equal(q.points(2,q.local(2)).total,0)
  set(when+31*day)
  await thanks(1,2)
  assert.equal(d.all('SELECT * FROM gratitude').length,2)
  d.run('DELETE FROM people WHERE id=2')
  assert.equal(d.all('SELECT * FROM gratitude').length,0)
})
test('Monthly awards count approved defenses once, not repeated corrections',async t=>{
  const {d,tap,click}=setup(t)
  await tap(901,'person:1')
  await click(901,'Зачесть защиту')
  await click(901,'Подтвердить')
  await tap(901,'move:1:1:0')
  await tap(901,'move:1:2:1:pass')
  assert.equal(d.get('SELECT count(*) AS n FROM milestones').n,2)
})


test('Private review does not change score and cannot show another student’s answers',async t=>{
  const {q,answer,tap,calls}=setup(t)
  const r=q.issue(1,'day')[0],data=JSON.parse(r.body)
  answer(1,r,false)
  await tap(2,'errors')
  assert.match(calls.at(-1).text,/Ошибок пока нет/)
  await tap(1,'errors')
  assert.ok(calls.at(-1).text.includes(data.note))
  assert.equal(q.points(1,q.local(1)).total,0)
})
test('Late first deploy sends no surprise batch. A failed delivery is retried and uses the same question',async t=>{
  const {d,set,clock}=setup(t,when+3600000)
  d.run('UPDATE people SET step=-1 WHERE id=2')
  let n=0
  const tokens=[]
  const q=quizzes(d,async(id,text,keys)=>{
    tokens.push(keys[0][0].callback_data)
    if(!n++)throw new Error('test network outage')
  },'Test',clock)
  await q.tick();assert.equal(n,0)
  set(when+day);await q.tick();assert.equal(n,1)
  await q.tick();assert.equal(n,1)
  set(when+day+61000);await q.tick();assert.equal(n,2)
  assert.equal(tokens[0],tokens[1])
})
test('Sunday and Monday use different blitz periods in two local zones',async t=>{
  const {q,set,answer}=setup(t,when-2*day)
  await q.changeZone(2,'Asia/Yakutsk')
  set(Date.parse('2027-01-03T17:00:00Z'))
  assert.equal(q.issue(1,'week')[0].period,'2026-12-28')
  const b=q.issue(2,'week')[0]
  assert.equal(b.period,'2027-01-04')
  assert.equal(answer(2,b).row.xp,5)
  set(when)
  assert.equal(q.issue(1,'week')[0].question,b.question)
})

''',
}

def prepare(root):
    changes={}
    for name,new in SOURCES.items():
        path=root/name
        if not path.exists() and not SUPPORTED[name]:
            changes[path]=new
            continue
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
    saved=Path(tempfile.mkdtemp(prefix="ping2offer-daily-",dir=ROOT.parent))
    print("Копия исходников:",saved,flush=True)
    for file in changes:
        if file.exists():shutil.copy2(file,saved/file.name)
    try:
        for file,text in changes.items():
            tmp=saved/("new-"+file.name)
            tmp.write_text(text,encoding="utf-8")
            if file.exists():shutil.copymode(file,tmp)
            else:tmp.chmod(0o644)
            os.replace(tmp,file)
        restart(rebuild)
    except (Exception,KeyboardInterrupt):
        print("Возвращаю исходные файлы.",flush=True)
        for file in changes:
            if (saved/file.name).exists():shutil.copy2(saved/file.name,file)
            elif file.exists():os.replace(file,saved/("failed-"+file.name))
        restart(rebuild)
        raise
    print("Готово. Открой /start и «Банк вопросов». Ученикам доступна кнопка «Часовой пояс».")

if __name__=="__main__":
    main()
