import {randomBytes} from 'node:crypto'
import {resolve} from 'node:path'
import {backup} from 'node:sqlite'
import {open,dir} from './db.mjs'
process.umask(0o077)
const d=open()
try{
  switch(process.argv[2]){
    case 'pair':{
      if(d.val('owner')){console.log('Преподаватель уже подключён. Открой /start в личном чате.');break}
      if(!d.val('username')){console.error('Бот ещё не готов. Проверь логи и повтори команду.');process.exitCode=1;break}
      const code=randomBytes(16).toString('hex')
      d.tx(()=>{d.set('pair',code);d.set('until',Date.now()+600000)})
      console.log('Открой личный чат @'+d.val('username')+' и отправь команду в течение 10 минут. Никому её не пересылай.\n/start '+code)
      break
    }
    case 'backup':{
      const path=resolve(dir,'backup-'+Date.now()+'.sqlite')
      await backup(d.db,path)
      console.log(path)
      break
    }
    default: console.log('node admin.mjs pair | backup')
  }
}finally{d.db.close()}

