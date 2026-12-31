#!/usr/bin/env python3
"""Часовые пояса России Ping2Offer. Запуск на сервере через sudo python3."""
from pathlib import Path
from hashlib import sha256
import os
import shutil
import subprocess
import tempfile
import time

ROOT = Path("/opt/ping2offer")

SUPPORTED = {
  "quiz.mjs": [
    "ca2768346e9ee7c1d8345af52edf1951b2787ceda1aa9c89c0601e4056727152"
  ],
  "test/daily.test.mjs": [
    "58d6e091e7a049f61ad5758555d917e59c0e126dbba5745c95320f34909a8149"
  ]
}
SOURCES = {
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
// Keep the first 12 callback IDs compatible with already delivered keyboards.
const cities=[
 ['Москва',moscow,3],['Калининград','Europe/Kaliningrad',2],['Самара','Europe/Samara',4],
 ['Екатеринбург','Asia/Yekaterinburg',5],['Омск','Asia/Omsk',6],['Новосибирск','Asia/Novosibirsk',7],
 ['Красноярск','Asia/Krasnoyarsk',7],['Иркутск','Asia/Irkutsk',8],['Якутск','Asia/Yakutsk',9],
 ['Владивосток','Asia/Vladivostok',10],['Магадан','Asia/Magadan',11],['Камчатка','Asia/Kamchatka',12]]
const zoneFor=h=>cities.find(c=>c[2]===h)?.[1]
const russianZone=raw=>{
  if(cities.some(c=>c[1]===raw))return raw
  const match=/^(?:UTC)?\+0?([2-9]|1[0-2])(?::00)?$/i.exec(raw||'')
  return match?zoneFor(+match[1]):undefined
}
const tzName=z=>{
  const city=cities.find(c=>c[1]===z)
  return city?city[0]+' (UTC+'+city[2]+')':'Москва (UTC+3)'
}
function migrateZone(raw,ms){
  if(russianZone(raw))return russianZone(raw)
  try{
    const c=calendar(ms,raw)
    const offset=(Date.parse(c.day+'T'+c.time+':00Z')-Math.floor(ms/60000)*60000)/3600000
    return zoneFor(offset)||moscow
  }catch{return moscow}
}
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
  if(!d.val('zones_ru_v1'))tx(()=>{
    const ms=now()
    for(const p of all('SELECT person,zone,pending FROM prefs')){
      const zone=migrateZone(p.zone,ms)
      const pending=p.pending?migrateZone(p.pending,ms):null
      if(zone!==p.zone||pending!==p.pending)
        run('UPDATE prefs SET zone=?,pending=? WHERE person=?',zone,pending,p.person)
    }
    d.set('zones_ru_v1',1)
  })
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

  function settings(id){
    const c=local(id),p=pref(id)
    const active=cities.find(item=>item[1]===(p.pending||c.zone))?.[2]
    const keys=[[1,0],[2,3],[4],[5],[7,8],[9,10],[11]].map(row=>row.map(i=>{
      const [name,,hours]=cities[i]
      const text=hours===7?'Новосибирск / Красноярск':name
      return btn((active===hours?'✓ ':'')+text+' · +'+hours,'city:'+i)
    }))
    const note=p.pending?'\nПосле полуночи — '+tzName(p.pending):''
    return send(id,'🕙 '+tzName(c.zone)+' · '+c.time+note+'\n\nВыбери часовой пояс России. Число рядом с городом — смещение от UTC.\nВопрос дня приходит в 10:00 по местному времени.',[...keys,[btn(p.muted?'Включить рассылку':'Отключить рассылку',p.muted?'on':'off')],home])
  }
  function changeZone(id,raw){
    const zone=russianZone(raw)
    if(!zone)return settings(id)
    const next=calendar(now(),zone)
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
    if(op==='offset')return settings(id)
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
  await q.changeZone(1,'Asia/Kamchatka')
  set(when+4*3600000)
  assert.equal(q.issue(1,'day')[0].token,first.token)
  await q.handle(2,false,'off')
  set(when+day-8*3600000)
  calls.length=0
  await q.tick()
  assert.ok(calls.every(r=>r.chat_id!==2))
  assert.equal(q.local(1).zone,'Asia/Kamchatka')
  assert.equal(calendar(Date.parse('2027-07-14T08:00:00Z'),'Europe/Kaliningrad').time,'10:00')
  assert.equal(calendar(Date.parse('2027-01-14T07:00:00Z'),'Europe/Moscow').time,'10:00')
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
  await command(1,'/tz +05:00')
  assert.match(calls.at(-1).text,/Екатеринбург/)
  await tap(1,'zone'); await click(1,'Камчатка')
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


test('Menu shows 11 Russian zones. Old international callbacks and foreign /tz inputs cannot select a zone',async t=>{
  const {q,tap,calls,command}=setup(t)
  await tap(1,'zone')
  const rows=calls.at(-1).reply_markup.inline_keyboard.flat().filter(b=>b.callback_data.startsWith('city:'))
  assert.equal(rows.length,11)
  assert.ok(!JSON.stringify(calls.at(-1)).includes('Другой пояс'))
  for(let i=0;i<rows.length;i++){
    const hours=i+2
    assert.ok(rows[i].text.endsWith('+'+hours))
    await tap(1,rows[i].callback_data)
    assert.equal(q.local(1).time,String(7+hours).padStart(2,'0')+':00')
  }
  for(const a of ['offset','city:12','city:17','city:23','utc:-04','utc:+13'])await tap(1,a)
  for(const zone of ['Europe/Paris','+05:30','Asia/Dubai','-04:00','UTC+1','+14:00'])await command(1,'/tz '+zone)
  assert.equal(q.local(1).zone,'Asia/Kamchatka')
  await tap(1,'city:6')
  assert.equal(q.local(1).zone,'Asia/Krasnoyarsk')
  await command(1,'/tz UTC+3')
  assert.equal(q.local(1).zone,'Europe/Moscow')
})
test('Legacy settings map to equal offsets or Moscow without losing pending changes or points',async t=>{
  const {q,d,answer,clock,send}=setup(t)
  answer(1,q.issue(1,'day')[0])
  d.run("INSERT INTO prefs(person,zone,pending,until_day,muted) VALUES(1,'Asia/Dubai','Asia/Kolkata','2027-01-04',1),(2,'America/New_York',NULL,NULL,0)")
  d.run("DELETE FROM settings WHERE k='zones_ru_v1'")
  const next=quizzes(d,send,'CourseBot',clock)
  assert.equal(next.local(1).zone,'Europe/Samara')
  assert.equal(next.local(2).zone,'Europe/Moscow')
  const p=d.get('SELECT * FROM prefs WHERE person=1')
  assert.equal(p.muted,1)
  assert.equal(p.pending,'Europe/Moscow')
  assert.equal(next.points(1,next.local(1)).total,10)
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
    saved=Path(tempfile.mkdtemp(prefix="ping2offer-ru-",dir=ROOT.parent))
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
    print("Готово. Открой /start → «Часовой пояс».")

if __name__=="__main__":
    main()
