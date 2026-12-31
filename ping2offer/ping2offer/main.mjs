import {readFileSync} from 'node:fs'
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

