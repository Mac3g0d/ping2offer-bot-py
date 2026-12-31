#!/usr/bin/env python3
"""Награды и собеседования Ping2Offer. Запуск на сервере через sudo python3."""
from pathlib import Path
from hashlib import sha256
import os
import shutil
import subprocess
import tempfile
import time

ROOT = Path("/opt/ping2offer")

SUPPORTED = {
  "bot.mjs": [
    "effe9b29619f0c9ab86ff3263259ed371894995c1af9550d55056e72b43af3cc",
    "7a62f093fe082d773a6e2cce0c8d39aa4ddc2b3a5955038d4b2f5af489e24256",
    "9408769987bba1f91cf8926e903c27710a8c44aad8e0c7b015a8256a22fc732a"
  ],
  "db.mjs": [
    "a5b7a71bccb5c82e2af3c6e6ebde115eb4320e250cacdbd4c903579aee030cd4",
    "7b41c72a7d49b38f32fcedfecad2bbe52e557e23c48d308d3a140a3ce42cba90"
  ],
  "test/bot.test.mjs": [
    "6fce66c2a1796f842eebd6a9a8908186c9274c4974d1be51ca036599d5dfda88",
    "01fe1cd4f6890f51da50e30669c4a3baa21f88bb0477bcc7bf467287a4c0101b"
  ],
  "quiz.mjs": [
    "f637cc579936514c028dce036957aa787d0b8899e447ed315cc49ef1e1e428f5",
    "ca2768346e9ee7c1d8345af52edf1951b2787ceda1aa9c89c0601e4056727152",
    "4ad45a08efc681dcabe9d984bf68e3b752fe5be2a080dd173e68c838853a6b8e",
    "075b1b636963bba2692b54860a7e9e7393f93909ac9ad2c4b964e4d83f3d2930",
    "653764664c9bf4dda5af7a92ab3cdd8422343fabc5965dc0873164d63b4a02e0"
  ],
  "test/daily.test.mjs": [
    "c7f079730bdded3149a5e42a9aa9f341d67254dd3687737f99c26f8287b4d39a",
    "58d6e091e7a049f61ad5758555d917e59c0e126dbba5745c95320f34909a8149",
    "c5b6e0b378084889751232dff3ab122c42ef90ac2889b3b58dffbb1d26ca3b0d",
    "1b0362edf18dfe4cd3e3249c11830890c24d04641696eb8996144b9ec54210f9",
    "46496e3cb284dd9e6be6a63f40a3fa186f639a27dbfd06d26269a03d24cf4f23"
  ],
  "Dockerfile": [
    "ecdbc3319d2148cde83b6dcfa45c412c91f0da114ec44e932c38edb02c489148"
  ],
  ".dockerignore": [
    "05c349b1591ca425d93035a00c690a010006e9cd292ccf6bdc6fca3574c1f643"
  ],
  "awards.mjs": []
}
SOURCES = {
'bot.mjs': r'''import {stages,N,board,label,award,move,rank,groupNames} from './db.mjs'
import {randomUUID} from 'node:crypto'
import {quizzes} from './quiz.mjs'
const btn=(text,callback_data)=>({text,callback_data})
const back=[btn('Главное меню','home')]
const rankLine=s=>s<0?'':s===N+1?rank(s):'Ранг · '+rank(s)
function career(s){
  if(s<0)return []
  if(s===N+1)return [rank(s)]
  return [rankLine(s),s<N?'Текущий спринт — '+label(s):label(s)]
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
  const publicKeys=[[{text:'Мой профиль и награды',url:'https://t.me/'+username+'?start=profile'}]]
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
          [btn('🎖 Медали','shelf:0:0'),btn('Новая медаль','new')],
          [btn('Банк вопросов','preview'),btn('🏆 Рейтинги','leaders')]])
      }
      if(!p)return identityPreview()
      const rename=p.alias!==telegramAlias(d,from)?[[btn('Использовать имя из Telegram','rename')]]:[]
      if(p.step<0)return say('Заявка на имя «'+p.alias+'» ждёт подтверждения преподавателя.',[[btn('Проверить статус','home')],...rename,[btn('Отозвать заявку','withdraw')]])
      const done=Math.min(p.step,N)
      const progress=stages.map((_,i)=>i<done?'🟩':i===p.step?'🟧':'⬜').join('')
      const medals=get('SELECT COUNT(*) AS n FROM earned WHERE person=?',id).n
      const j=p.step===N+1?job(id):null
      return say([...career(p.step),...(j?['💼 '+j.title,j.visible?'Должность видна группе':'Должность скрыта от группы']:[]),
        '',progress,'Пройдено этапов: '+done+' из '+N,
        ...quiz.summary(id),'🎖 Медалей: '+medals+'   |   🏅 Номинаций: '+quiz.awards.count(id)].join('\n'),[
          [btn('Вопрос дня','daily'),btn('⚡ Блиц недели','blitz')],
          [btn('📊 Моя активность','stats'),btn('🏆 Рейтинги','leaders')],
          [btn('Мой путь','path'),btn('Мои награды','awards')],
          [btn('Карта группы','map'),btn('Кто со мной?','peers:'+p.step+':0')],
          ...(j?[visibilityButton(j)]:[]),...rename])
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
    if(['daily','blitz','stats','errors','leaders','honors','awards','preview','zone','city','utc','offset','on','off','answer'].includes(op)){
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
        const title=admin?(student?'🎖 Медали · '+student.alias:'🎖 Каталог медалей'):'🎖 Мои медали'
        const lines=[title]
        if(uid){
          lines.push('Собрано '+medals.filter(t=>t.at).length+' из '+medals.length)
          for(const badge of all('SELECT title FROM badges WHERE person=?',uid))lines.push(badge.title)
        }
        const rows=page(items,+y,'shelf:'+uid+':')
        if(!admin)rows.splice(-1,0,[btn('Мои награды','awards')])
        return say(lines.join('\n'),rows)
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
    if(q.step>=0&&op==='interviews'){
      const month=quiz.local(target).month
      const n=quiz.awards.interviews(target,month)
      const nonce=randomUUID()
      flow.set(id,{type:'interviews',target,nonce,n,month,expires:Date.now()+600000})
      const choices=[btn('Добавить 1','iv:'+target+':'+nonce+':1')]
      if(n)choices.push(btn('Убрать 1','iv:'+target+':'+nonce+':-1'))
      return say([q.alias+' · Собеседования · '+month,'Подтверждено за месяц · '+n,
        'В общем рейтинге · +'+n*20+' XP','',
        'Учитывай каждую состоявшуюся встречу с работодателем один раз. В конце месяца все лидеры получат ещё по 100 XP.'].join('\n'),[choices,card,back])
    }
    if(q.step>=0&&(op==='iv'||op==='ivok')){
      if(!held||current.type!==(op==='iv'?'interviews':'ivok')||current.target!==target||current.nonce!==y||
        current.month!==quiz.local(target).month||quiz.awards.interviews(target,current.month)!==current.n)return stale()
      const again=[btn('Собеседования','interviews:'+target)]
      const {month,n}=current
      if(op==='iv'){
        if(!['1','-1'].includes(z)||n+Number(z)<0)return stale()
        const next=n+Number(z),nonce=randomUUID()
        flow.set(id,{...current,type:'ivok',next,nonce})
        return say(q.alias+' · '+month+'\nСобеседования за месяц · '+n+' → '+next+
          '\nОбщий рейтинг · '+(next>n?'+20':'−20')+' XP\nУченик получит уведомление.',
          [[btn('Подтвердить','ivok:'+target+':'+nonce)],again,card])
      }
      if(!quiz.awards.confirm(target,month,current.next))return stale()
      const text='💼 Собеседования · '+month+'\nПодтверждено за месяц · '+current.next+
        '\nОбщий рейтинг · '+(current.next>n?'+20':'−20')+' XP'
      const ok=await notify(target,text,[[btn('Мои награды','awards')],back])
      return say(q.alias+'\n'+text+(ok?'':'\nУведомление не доставлено.'),[again,card,back])
    }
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
      if(q.step>=0)choices.push([btn('Выдать медаль','shelf:'+target+':0')],
        [btn('Собеседования · '+quiz.awards.interviews(target,quiz.local(target).month),'interviews:'+target)])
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
      const sent=await notify(target,'🏅 Новая медаль «'+t.title+'» за тему '+t.topic+'!\nПосмотри коллекцию в профиле.',[[btn('Мои награды','awards')],back])
      return say('Медаль «'+t.title+'» выдана. '+(sent?'Ученик получил личное сообщение.':'Уведомление не доставлено.'),[card,back])
    }
    if(op==='delete')return say('Удалить запись «'+q.alias+'», прогресс и все награды без возможности отмены?',[[btn('Подтвердить удаление','remove:'+target+':'+q.revision+':'+q.joined)],card])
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
  rows.push('🎖 Награды в личном профиле')
  const full=rows.join('\n')
  if(full.length<=4000)return full
  return ['🌐 Путь сетевого инженера','',...Array.from({length:N+2},(_,s)=>label(s)+' — '+group(s).length),'','Список по этапам доступен ученикам в личном чате с ботом.'].join('\n')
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
  await click(sId,'Мои награды')
  await click(sId,'Медали')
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
  await msg(sId,'/start')
  assert.match(calls.at(-1).text,/🎖 Медалей: 4 .*Номинаций: 0$/)
  assert.doesNotMatch(calls.at(-1).text,/Коллекционер|Полная коллекция/)
  await click(sId,'Мои награды')
  await click(sId,'Медали')
  assert.match(calls.at(-1).text,/Собрано 4 из 5/)
  assert.match(calls.at(-1).text,/Коллекционер/)
  assert.match(calls.at(-1).text,/Полная коллекция/)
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
    assert.equal(lines[0],i===9?title:'Ранг · '+title)
    assert.doesNotMatch(calls.at(-1).text,/Илья|👤|Следующий ранг|Сейчас —|Зачтено|✓ |Спринт 5/)
    if(i<N)assert.equal(lines[1],'Текущий спринт — '+labelForTest(i))
    else assert.doesNotMatch(calls.at(-1).text,/Текущий спринт|🟧/)
    if(i===N)assert.equal(lines[1],'💼 Собеседования')
    const done=Math.min(i,N)
    assert.ok(lines.includes('🟩'.repeat(done)+(i<N?'🟧'+'⬜'.repeat(N-i-1):'')))
    assert.ok(lines.includes('Пройдено этапов: '+done+' из '+N))
    assert.match(lines.at(-1),/^🎖 Медалей: 1 .*Номинаций: 0$/)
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
'quiz.mjs': r'''import {readFileSync} from 'node:fs'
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
''',
'Dockerfile': r'''FROM node:24-bookworm-slim
WORKDIR /app
COPY --chmod=644 course.json questions.json db.mjs bot.mjs quiz.mjs awards.mjs admin.mjs main.mjs ./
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
!awards.mjs
!db.mjs
!bot.mjs
!main.mjs
!admin.mjs
!test
!test/bot.test.mjs
!test/daily.test.mjs
!test/original.json
''',
'awards.mjs': r'''// The monthly snapshot and its XP ledger are the same rows. Only the teacher
// can change the interview count, and only while the month is open.
export const nominations={
  first:['🚀 Первая защита',10,'Первая зачтённая защита за весь курс.'],
  streak:['🔥 Стабильность',10,'В этом месяце серия достигла 28 дней или продолжалась дольше.'],
  accuracy:['🎯 Точность',10,'От 90% верных ответов на вопросы дня при участии хотя бы 15 дней за месяц.'],
  blitz:['⚡ Эксперт блица',10,'Завершить за месяц хотя бы 4 блица с результатом 5/5.'],
  leader:['🏆 Лидер месяца',10,'Больше всего XP за вопросы дня и блицы.'],
  progress:['📈 Прогресс месяца',10,'Больше всего зачтённых защит за месяц.'],
  help:['🤝 Вклад в сообщество',50,'Больше всего благодарностей от разных учеников за месяц.'],
  interviews:['💼 Собеседования',100,'Больше всего подтверждённых собеседований за месяц. Каждый участник также получает 20 XP за каждое подтверждённое собеседование.']
}

export function createAwards(d,openMonth){
  const {db,get,run,all,tx}=d
  db.exec(`
    CREATE TABLE IF NOT EXISTS interviews(
      person INTEGER REFERENCES people ON DELETE CASCADE,
      month TEXT NOT NULL, n INTEGER NOT NULL CHECK(n>=0),
      PRIMARY KEY(person,month));
    CREATE TABLE IF NOT EXISTS nominations(
      person INTEGER REFERENCES people ON DELETE CASCADE,
      month TEXT NOT NULL, kind TEXT NOT NULL, xp INTEGER NOT NULL,
      PRIMARY KEY(person,month,kind));
    CREATE INDEX IF NOT EXISTS nomination_month ON nominations(month);
    CREATE TEMP VIEW IF NOT EXISTS earned_xp AS
      SELECT person,substr(answered,1,7) AS period,xp FROM quiz WHERE answered IS NOT NULL
      UNION ALL SELECT person,NULL,xp FROM nominations
      UNION ALL SELECT person,NULL,20*n FROM interviews;
  `)
  if(!d.val('awards_from'))d.set('awards_from',openMonth())
  const start=d.val('awards_from')
  const cursor=()=>d.val('awards_cursor')||start
  function calculate(month){
    const winners=[]
    const add=(person,kind)=>winners.push({person,kind,xp:nominations[kind][1]})
    const best=(kind,rows)=>{
      const max=rows.reduce((n,r)=>Math.max(n,r.n),0)
      for(const row of rows)if(max>0&&row.n===max)add(row.person,kind)
    }
    const pattern=month+'-%'
    for(const r of all("SELECT person FROM milestones WHERE event='first' AND day LIKE ?",pattern))add(r.person,'first')
    for(const r of all(`SELECT person,count(*) AS n,sum(correct) AS good,max(streak) AS chain
      FROM quiz WHERE kind='day' AND answered LIKE ? GROUP BY person`,pattern)){
      if(r.chain>=28)add(r.person,'streak')
      if(r.n>=15&&r.good*10>=r.n*9)add(r.person,'accuracy')
    }
    // For a week crossing the month boundary, count only the date of the fifth answer.
    for(const r of all(`SELECT person FROM (
      SELECT person,period FROM quiz WHERE kind='week' AND answered IS NOT NULL
      GROUP BY person,period HAVING count(*)=5 AND sum(correct)=5 AND max(answered) LIKE ?
    ) GROUP BY person HAVING count(*)>=4`,pattern))add(r.person,'blitz')
    best('interviews',all('SELECT person,n FROM interviews WHERE month=?',month))
    best('leader',all('SELECT person,sum(xp) AS n FROM quiz WHERE answered LIKE ? GROUP BY person',pattern))
    best('progress',all("SELECT person,count(*) AS n FROM milestones WHERE event LIKE 'pass-%' AND day LIKE ? GROUP BY person",pattern))
    best('help',all('SELECT helper AS person,count(*) AS n FROM gratitude WHERE month=? GROUP BY helper',month))
    return winners
  }
  function settle(){
    const end=openMonth()
    if(cursor()>=end)return
    tx(()=>{
      let month=cursor()
      while(month<end){
        for(const row of calculate(month)){
          run('INSERT OR IGNORE INTO nominations(person,month,kind,xp) VALUES(?,?,?,?)',row.person,month,row.kind,row.xp)
        }
        month=get("SELECT strftime('%Y-%m',?,'+1 month') AS next",month+'-01').next
      }
      d.set('awards_cursor',month)
    })
  }
  function results(month){
    settle()
    const closed=month<cursor()
    const rows=closed?all('SELECT person,kind,xp FROM nominations WHERE month=?',month):calculate(month)
    const people=new Map(all('SELECT id,alias FROM people WHERE step>=0').map(p=>[p.id,p.alias]))
    return {closed,rows:rows.filter(r=>people.has(r.person)).map(r=>({...r,alias:people.get(r.person)}))}
  }
  function history(id){
    settle()
    return all('SELECT month,kind,xp FROM nominations WHERE person=? ORDER BY month DESC,kind',id)
  }
  function count(id){
    settle()
    return get('SELECT count(*) AS n FROM nominations WHERE person=?',id).n
  }
  function interviews(id,month){
    return get('SELECT n FROM interviews WHERE person=? AND month=?',id,month)?.n||0
  }
  function confirm(id,month,n){
    if(month<openMonth()||month<cursor()||!Number.isSafeInteger(n)||n<0)return false
    run(`INSERT INTO interviews(person,month,n) VALUES(?,?,?)
      ON CONFLICT(person,month) DO UPDATE SET n=excluded.n`,id,month,n)
    return true
  }
  settle()
  return {start,settle,results,history,count,interviews,confirm}
}
''',
}

def prepare(root):
    changes={}
    for name,new in SOURCES.items():
        path=root/name
        if not path.exists() and name=="awards.mjs":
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
    saved=Path(tempfile.mkdtemp(prefix="ping2offer-awards-",dir=ROOT.parent))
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
    print("Готово. Открой /start → «Мои награды» или карточку ученика в меню преподавателя.")

if __name__=="__main__":
    main()
