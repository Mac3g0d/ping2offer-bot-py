import {stages,N,board,label,award,move,rank,groupNames} from './db.mjs'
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
