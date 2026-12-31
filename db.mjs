import {DatabaseSync} from 'node:sqlite'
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
