// The monthly snapshot and its XP ledger are the same rows. Only the teacher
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
