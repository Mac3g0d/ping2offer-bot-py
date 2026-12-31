import {test} from 'node:test'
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
  assert.equal(d.get('SELECT sum(xp) AS n FROM quiz WHERE person=1').n,590)
  assert.equal(q.points(1,q.local(1)).total,590+30) // accuracy, streak, leader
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
  assert.equal(q.points(1,q.local(1)).total,jan+55+30)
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
test('Blitz receipt and activity agree for 0–5 correct answers, with 5 XP per correct answer',async t=>{
  for(let correct=0;correct<=5;correct++){
    const {q,tap,calls,answer}=setup(t)
    const last=()=>calls.at(-1).text
    answer(1,q.issue(1,'day')[0])
    await tap(1,'stats')
    assert.match(last(),/Блиц недели · ещё не начат/)
    for(const [i,r] of q.issue(1,'week').entries()){
      const choice=(JSON.parse(r.body).key+(i<correct?0:1))%3
      await tap(1,'answer:'+r.token+':'+choice)
      if(i===2&&correct===2){
        await tap(1,'stats')
        assert.ok(last().includes('пройдено 3/5 · верно 2 · 10 XP'))
      }
    }
    const summary='⚡ Блиц завершён · '+correct+'/5 верно · '+correct*5+' XP'
    assert.ok(last().includes(summary))
    await tap(1,'blitz')
    assert.ok(last().includes(summary))
    await tap(1,'stats')
    assert.ok(last().includes(summary))
    assert.ok(last().includes('За месяц · '+(10+correct*5)+' XP'))
  }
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
test('Time zone stays in activity and is absent from the main menu',async t=>{
  const {calls,command,click}=setup(t)
  const hasZone=()=>calls.at(-1).reply_markup.inline_keyboard.flat().some(b=>b.callback_data==='zone')
  await command(1,'/start')
  assert.equal(hasZone(),false)
  await click(1,'Моя активность')
  assert.equal(hasZone(),true)
  await click(1,'Часовой пояс')
  assert.match(calls.at(-1).text,/Выбери часовой пояс России/)
})
test('Compact activity links to XP rules, activity and Russian time zone settings without changing points',async t=>{
  const {calls,command,click,q,answer}=setup(t)
  answer(1,q.issue(1,'day')[0])
  await command(1,'/start')
  await click(1,'Моя активность')
  const activity=calls.at(-1).text
  assert.match(activity,/За всё время · 10 XP$/)
  assert.doesNotMatch(activity,/Ошибка даёт|Блиц открывается|Бонус за серию|Дни 3–10/)
  await click(1,'Как получить XP?')
  const help=calls.at(-1).text
  for(const [start,end] of [[1,2],[3,10],[11,20],[21,30]]){
    assert.ok(help.includes('Дни '+start+'–'+end+' · '+(10+bonus(start))+' XP'))
  }
  assert.match(help,/0 XP, но сохраняет серию/)
  assert.match(help,/31-й день/)
  assert.match(help,/\+5 XP, максимум 25 XP/)
  await click(1,'Моя активность')
  assert.equal(calls.at(-1).text,activity)
  await click(1,'Как получить XP?')
  await click(1,'Сменить часовой пояс')
  assert.match(calls.at(-1).text,/Выбери часовой пояс России/)
  await click(1,'Самара')
  assert.match(calls.at(-1).text,/Самара/)
  assert.equal(q.points(1,q.local(1)).total,10)
  assert.equal(q.live(1,q.local(1)),1)
})
test('Daily feedback appears once and reopens as a receipt for both right and wrong answers',async t=>{
  const {q,calls,click,command,tap,set}=setup(t)
  for(const id of [1,2]){
    await command(id,'/start')
    await click(id,'Вопрос дня')
    const r=q.issue(id,'day')[0],question=JSON.parse(r.body)
    const action='answer:'+r.token+':'+((question.key+id-1)%3)
    await tap(id,action)
    assert.ok(calls.at(-1).text.includes(question.note))
    await click(id,'Главное меню')
    await click(id,'Вопрос дня')
    const receipt=calls.at(-1).text
    assert.match(receipt,/Ответ за сегодня уже учтён/)
    assert.match(receipt,id===1?/\+10 XP/:/0 XP/)
    assert.match(receipt,/Серия · 1 дн./)
    assert.doesNotMatch(receipt,/Твой ответ|Верный ответ/)
    for(const s of [question.prompt,question.note])assert.ok(!receipt.includes(s))
    await tap(id,action)
    assert.equal(calls.at(-1).text,receipt)
    assert.equal(q.points(id,q.local(id)).total,id===1?10:0)
  }
  set(when+day)
  await tap(1,'daily')
  assert.match(calls.at(-1).text,/Одна попытка/)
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

test('Only teacher can confirm and correct interviews. Replays and outdated month do not count',async t=>{
  const {q,tap,calls,click,set,d}=setup(t)
  const button=label=>calls.at(-1).reply_markup.inline_keyboard.flat().find(b=>b.text.includes(label)).callback_data
  const change=async(label)=>{
    await tap(901,'person:1')
    await click(901,'Собеседования')
    await click(901,label)
    return button('Подтвердить')
  }
  const action=await change('Добавить')
  await tap(1,action)
  assert.equal(q.awards.interviews(1,'2027-01'),0)
  await tap(901,action)
  await tap(901,action)
  assert.equal(q.awards.interviews(1,'2027-01'),1)
  assert.equal(q.points(1,q.local(1)).total,20)
  assert.equal(q.points(1,q.local(1)).monthly,0)
  await tap(1,'leaders:month')
  assert.match(calls.at(-1).text,/Пока нет/)
  await tap(1,'leaders:all')
  assert.match(calls.at(-1).text,/Илья · 20 XP/)
  await tap(901,await change('Убрать'))
  assert.equal(q.points(1,q.local(1)).total,0)
  assert.ok(!q.awards.results('2027-01').rows.length)
  const stale=await change('Добавить')
  set(Date.parse('2027-02-01T04:00:00Z'))
  await tap(901,stale)
  assert.match(calls.at(-1).text,/устарело/)
  assert.equal(d.get('SELECT sum(n) AS n FROM interviews').n,0)
  assert.equal(q.awards.count(1),0)
})
test('Monthly ties, bonuses, timezone cutoff, history and recovery after downtime',async t=>{
  const {d,q,clock,send,answer,tap,click,set,calls}=setup(t)
  for(const id of [1,2]){
    answer(id,q.issue(id,'day')[0])
    q.record(id,0,1,true)
    q.awards.confirm(id,'2027-01',2)
    d.run('INSERT INTO gratitude VALUES(?,?,?)',3-id,id,'2027-01')
  }
  q.record(1,8,9,false)
  assert.equal(q.awards.history(1).length,0)
  assert.equal(q.points(1,q.local(1)).total,50)
  await tap(1,'honors:month')
  assert.match(calls.at(-1).text,/Предварительные/)
  assert.doesNotMatch(calls.at(-1).text,/Трудоустройство/)
  set(Date.parse('2027-01-31T21:59:59Z'))
  assert.equal(q.local(1).month,'2027-02')
  assert.equal(q.awards.count(1),0)
  set(Date.parse('2027-01-31T22:00:00Z'))
  await q.tick()
  for(const id of [1,2]){
    assert.deepEqual(q.awards.history(id).map(r=>r.kind),['first','help','interviews','leader','progress'])
    assert.equal(q.points(id,q.local(id)).total,10+40+10+50+100+10+10)
    assert.equal(q.points(id,q.local(id)).monthly,0)
  }
  await tap(1,'leaders:prev')
  assert.match(calls.at(-1).text,/Илья · 10 XP/)
  await tap(1,'leaders:all')
  assert.match(calls.at(-1).text,/Илья · 230 XP/)
  await tap(1,'home')
  assert.match(calls.at(-1).text,/Номинаций: 5/)
  await click(1,'Мои награды')
  assert.match(calls.at(-1).text,/Собеседований · 2 .*40 XP/)
  await click(1,'Номинации')
  await click(1,'Вклад в сообщество')
  assert.match(calls.at(-1).text,/январь 2027 г. · \+50 XP/)
  await tap(1,'honors:prev')
  assert.match(calls.at(-1).text,/Итоги месяца/)
  assert.ok(!q.awards.confirm(1,'2027-01',5))
  assert.equal(quizzes(d,send,'CourseBot',clock).points(1,q.local(1)).total,230)
  q.awards.confirm(1,'2027-02',3)
  q.awards.confirm(2,'2027-02',1)
  answer(2,q.issue(2,'day')[0])
  set(Date.parse('2027-05-01T12:00:00Z'))
  const next=quizzes(d,send,'CourseBot',clock)
  assert.equal(next.points(1,next.local(1)).total,230+60+100)
  assert.equal(next.points(2,next.local(2)).total,230+20+10+10)
  assert.equal(next.awards.count(1),6)
  await tap(1,'awards:list')
  await click(1,'Собеседования ×2')
  assert.match(calls.at(-1).text,/февраль 2027 г. · \+100 XP/)
  await tap(2,'awards:interviews:1')
  assert.doesNotMatch(calls.at(-1).text,/февраль 2027 г. · \+100 XP/)
  d.run('DELETE FROM people WHERE id=2')
  assert.equal(next.awards.history(2).length,0)
  assert.equal(next.points(2,next.local(2)).total,0)
  assert.equal(next.points(1,next.local(1)).total,390)
})
test('Accuracy threshold, shared stability and four perfect blitzes count by completion month',t=>{
  const {d,q,set}=setup(t)
  const add=(id,kind,period,slot,correct,streak,answered)=>d.run(
    'INSERT INTO quiz(person,kind,period,slot,correct,xp,streak,answered) VALUES(?,?,?,?,?,?,?,?)',
    id,kind,period,slot,correct,correct*5,streak,answered)
  d.run("INSERT INTO people(id,alias,step) VALUES(4,'Анна',0),(5,'Вера',0)")
  for(const [id,n,good] of [[1,20,18],[2,20,17],[4,14,14],[5,15,15]]){
    for(let i=1;i<=n;i++){
      const date='2027-01-'+String(i).padStart(2,'0')
      add(id,'day',date,0,Number(i<=good),i+8,date)
    }
  }
  for(const id of [1,2]){
    for(const week of ['2026-12-28','2027-01-04','2027-01-11','2027-01-18']){
      for(let i=0;i<5;i++){
        const end=week==='2026-12-28'&&i===4?'2027-01-01':week
        add(id,'week',week,i,Number(!(id===2&&i===4&&week==='2027-01-18')),0,end)
      }
    }
  }
  set(Date.parse('2027-02-02T00:00:00Z'))
  const winners=key=>q.awards.results('2027-01').rows.filter(r=>r.kind===key).map(r=>r.person).sort()
  assert.deepEqual(winners('accuracy'),[1,5])
  assert.deepEqual(winners('streak'),[1,2])
  assert.deepEqual(winners('blitz'),[1])
  assert.deepEqual(winners('interviews'),[])
  assert.deepEqual(winners('help'),[])
})
