import {readFileSync} from 'node:fs'
import {randomUUID,randomInt} from 'node:crypto'
import {setTimeout as delay} from 'node:timers/promises'
import {stages,N} from './db.mjs'
import {createAwards,nominations} from './awards.mjs'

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
function blitzSummary({n,ok,xp}){
  if(!n)return '⚡ Блиц недели · ещё не начат'
  if(n<5)return '⚡ Блиц · пройдено '+n+'/5 · верно '+ok+' · '+xp+' XP'
  return '⚡ Блиц завершён · '+ok+'/5 верно · '+xp+' XP'
}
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
  // Wait until the westernmost supported zone has finished the month.
  const awards=createAwards(d,()=>calendar(now(),'Europe/Kaliningrad').month)
  function points(id,c){
    awards.settle()
    return get('SELECT coalesce(sum(xp),0) AS total,coalesce(sum(CASE WHEN period=? THEN xp ELSE 0 END),0) AS monthly FROM earned_xp WHERE person=?',c.month,id)
  }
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
    const w=progress(id,local(id))
    const text=[]
    if(again&&r.kind==='day'){
      text.push('✅ Ответ за сегодня уже учтён.','')
    }else{
      const q=JSON.parse(r.body)
      text.push(again?'Ответ уже учтён.':r.correct?'✅ Верно!':'Ответ неверный.',q.prompt,
        'Твой ответ — '+q.options[r.choice],...(!r.correct?['Верный ответ — '+q.options[q.key]]:[]),q.note,'')
    }
    const keys=[]
    if(r.kind==='day'){
      text.push((r.correct?'+'+r.xp+' XP'+(bonus(r.streak)?' (10 + '+bonus(r.streak)+' за серию)':''):'0 XP · Ответ засчитан в серию.'),'🔥 Серия · '+r.streak+' дн.   |   Цикл · '+((r.streak-1)%30+1)+'/30')
      if(w.n<5)keys.push([btn('⚡ Блиц недели · '+w.n+'/5','blitz')])
    }else{
      text.push('За ответ · '+r.xp+' XP',blitzSummary(w))
      if(w.n<5)keys.push([btn('Дальше · '+(w.n+1)+'/5','blitz')])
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
      return send(id,blitzSummary(w)+'\nСледующий блиц откроется '+dateAt(c.week,7)+'.',links())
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
      blitzSummary(w),'','За месяц · '+s.monthly+' XP','За всё время · '+s.total+' XP']
    return send(id,line.join('\n'),[
      pair(['Вопрос дня','daily'],['⚡ Блиц','blitz']),
      pair(['Мои ошибки','errors'],['🏆 Рейтинги','leaders']),
      [btn('Как получить XP?','stats:xp'),...zoneButton],home])
  }
  function xpHelp(id){
    const lines=[
      '💡 Как получить XP?','',
      '📅 Вопрос дня',
      'У тебя одна попытка до полуночи по местному времени. Если рассылка включена и ты ещё не ответил, вопрос придёт в 10:00.','',
      '🔥 XP за верный ответ с учётом серии',
      'Дни 1–2 · 10 XP',
      'Дни 3–10 · 15 XP',
      'Дни 11–20 · 20 XP',
      'Дни 21–30 · 25 XP','',
      'Ошибка даёт 0 XP, но сохраняет серию. Если пропустить день, серия прервётся. На 31-й день серия продолжается, а за верный ответ снова дают 10 XP.','',
      '⚡ Блиц недели',
      'С понедельника по воскресенье у всех 5 общих вопросов. Можно проходить по частям. За каждый верный ответ +5 XP, максимум 25 XP. Блиц не влияет на серию.','',
      '🏅 Номинации и собеседования',
      'За каждое подтверждённое собеседование сразу +20 XP. В конце месяца лидерам по собеседованиям ещё +100 XP, за вклад в сообщество +50 XP, за остальные номинации по +10 XP.','',
      '🏆 Рейтинги',
      'В месячном рейтинге учитываются только вопросы дня и блицы. Каждый месяц все начинают с нуля. В общий рейтинг также идут XP за собеседования и номинации. Ранг зависит от этапа курса.'
    ]
    return send(id,lines.join('\n'),[[btn('Условия номинаций','honors:rules')],[btn('🕙 Сменить часовой пояс','zone')],[btn('📊 Моя активность','stats')],home])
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
    awards.settle()
    const scores=all(`SELECT p.id,p.alias,sum(q.xp) AS xp FROM earned_xp q JOIN people p ON p.id=q.person
      WHERE (?='' OR q.period=?) AND p.step>=0 GROUP BY p.id HAVING sum(q.xp)>0 ORDER BY xp DESC,p.alias,p.id`,period,period)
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
  function honors(id,mode){
    const rules=mode==='rules',prev=mode==='prev'
    const c=local(id),month=prev?monthBefore(c.month):c.month
    const toList=[btn('Номинации месяца','honors:month')]
    if(rules){
      const lines=['🏅 Условия номинаций','',
        'Достижения получают все, кто выполнил условие.']
      for(const [key,[name,xp,rule]] of Object.entries(nominations)){
        if(key==='leader')lines.push('','В соревнованиях побеждают все, кто делит лучший результат выше нуля.')
        lines.push('',name+' · +'+xp+' XP',rule)
      }
      lines.push('','Итоги подводим 1-го числа в 01:00 МСК. Бонусы идут только в общий рейтинг.')
      return send(id,lines.join('\n'),[toList,...(id===+d.val('owner')?[]:[[btn('Мои награды','awards')]]),home])
    }
    const nav=[[btn(prev?'Текущий месяц':'Прошлый месяц',prev?'honors:month':'honors:prev')],
      [btn('Условия номинаций','honors:rules')],[btn('Рейтинги','leaders')],home]
    if(month<awards.start)return send(id,'Первый месяц в истории наград — '+titleMonth(awards.start)+'.',nav)
    const {rows,closed}=awards.results(month)
    const content=['🏅 Номинации · '+titleMonth(month),
      closed?'Итоги месяца · бонусы начислены':'Предварительные результаты · итоги 1-го числа в 01:00 МСК','','Достижения']
    for(const [key,[name,xp]] of Object.entries(nominations)){
      if(key==='leader')content.push('','Лидеры месяца')
      const people=rows.filter(r=>r.kind===key).sort((a,b)=>a.alias.localeCompare(b.alias,'ru'))
      const shown=people.slice(0,6)
      const me=people.find(r=>r.person===id)
      if(me&&!shown.includes(me))shown[5]=me
      const names=shown.map(r=>r.alias).join(', ')+(people.length>6?' и ещё '+(people.length-6):'')
      content.push(name+' · +'+(people[0]?.xp??xp)+' XP',names||'—')
    }
    content.push('','При равенстве результатов награду получают все лидеры. Бонусы идут только в общий рейтинг.',
      '','Чтобы поблагодарить ученика, ответь на его сообщение в группе командой /thanks@'+username+'. Каждого можно поблагодарить раз в месяц.')
    return send(id,content.join('\n'),nav)
  }
  function personalAwards(id,section,offset){
    const rows=awards.history(id)
    const total=rows.reduce((n,r)=>n+r.xp,0)
    const interviews=get('SELECT coalesce(sum(n),0) AS n FROM interviews WHERE person=?',id).n
    const menu=[btn('Мои награды','awards')]
    const list=[btn('🏅 Номинации','awards:list')]
    if(section==='list'){
      const lines=['🏅 Мои номинации · '+rows.length+'   |   +'+total+' XP','',
        rows.length?'Нажми на награду, чтобы посмотреть месяцы.':'Здесь появятся награды после подведения итогов месяца.']
      const keys=[]
      for(const [key,[name]] of Object.entries(nominations)){
        const n=rows.filter(r=>r.kind===key).length
        if(n)keys.push([btn(name+' ×'+n,'awards:'+key+':0')])
      }
      return send(id,lines.join('\n'),[...keys,[btn('Номинации месяца','honors:month')],[btn('Условия номинаций','honors:rules')],menu,home])
    }
    if(Object.hasOwn(nominations,section)){
      const items=rows.filter(r=>r.kind===section)
      const page=Math.min(Math.max(0,Math.floor((items.length-1)/12)),Math.max(0,parseInt(offset,10)||0))
      const [name,,rule]=nominations[section]
      const lines=[name+' ×'+items.length,rule,'',...items.slice(page*12,page*12+12).map(r=>titleMonth(r.month)+' · +'+r.xp+' XP')]
      const nav=[]
      if(page)nav.push(btn('Новее','awards:'+section+':'+(page-1)))
      if((page+1)*12<items.length)nav.push(btn('Раньше','awards:'+section+':'+(page+1)))
      return send(id,lines.join('\n'),[...(nav.length?[nav]:[]),list,menu,home])
    }
    const medals=get('SELECT count(*) AS n FROM earned WHERE person=?',id).n
    const lines=['Мои награды','','🎖 Медалей · '+medals,'🏅 Номинаций · '+rows.length+'   |   +'+total+' XP',
      '💼 Собеседований · '+interviews+'   |   +'+interviews*20+' XP',
      'За текущий месяц подтверждено · '+awards.interviews(id,local(id).month),'','Бонусы входят только в общий рейтинг.']
    return send(id,lines.join('\n'),[[btn('🎖 Медали','shelf:'+id+':0'),...list],[btn('Условия номинаций','honors:rules')],home])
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
    if(op==='honors')return honors(id,x)
    if(admin)return op==='preview'?preview(id,x,y):undefined
    if(op==='awards')return personalAwards(id,x,y)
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
    if(op==='stats')return x==='xp'?xpHelp(id):stats(id)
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
      awards.settle()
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
  return {local,summary,handle,tick,changeZone,issue,check,record,thanks,live,points,awards}
}

