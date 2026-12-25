import {useEffect, useState} from 'react'

const euro = c => '€' + (c / 100).toFixed(2)
const values = e => { e.preventDefault(); const f = new FormData(e.target); return [f, Object.fromEntries(f), e.target] }

function useList(path, api, run, version) {
  const [data, setData] = useState(null), [mine, setMine] = useState(0)
  useEffect(() => { run(async () => setData(await api(path))) }, [path, version, mine])
  return [data, () => setMine(n => n + 1)]
}

export function Itinerary({trip, api, run, version, canEdit}) {
  const base = `/trips/${trip.tripId}/plans`
  const [plans, reload] = useList(base, api, run, version)
  const days = []
  for (let d = new Date(trip.startDate); d <= new Date(trip.endDate) && days.length < 60; d.setUTCDate(d.getUTCDate() + 1))
    days.push(d.toISOString().slice(0, 10))
  return <><h2>Shared itinerary</h2>
    {canEdit && <form className="card filters" onSubmit={e => { const [, f, form] = values(e)
        run(async () => { await api(base, 'POST', f); form.reset(); reload() }) }}>
      <select name="day" aria-label="Day">{days.map(d => <option key={d}>{d}</option>)}</select>
      <input name="at" type="time" aria-label="Time" required/>
      <input name="title" placeholder="What are we doing?" required maxLength="120"/>
      <button>Add to itinerary</button></form>}
    {days.map((d, n) => <div className="card day" key={d}><h3>Day {n + 1}, {d}</h3>
      {plans?.filter(p => p.day === d).map(p => <div className="row" key={p.id}><span><b>{p.at}</b> {p.title}</span>
        {canEdit && <button className="link" onClick={() => run(async () => { await api(`${base}/${p.id}`, 'DELETE'); reload() })}>Delete</button>}</div>)}
      {!plans?.some(p => p.day === d) && <p>Nothing planned yet.</p>}</div>)}</>
}

export function Money({trip, api, run, version, people, canEdit}) {
  const base = `/trips/${trip.tripId}/expenses`
  const [data, reload] = useList(base, api, run, version)
  const name = id => people.find(p => p.userId === +id)?.displayName || 'Traveller'
  if (!data) return <p>Loading budget…</p>
  const left = trip.totalBudget * 100 - data.spentCents
  return <><h2>Budget and expenses</h2>
    <div className="stats">{[['Budget', euro(trip.totalBudget * 100)], ['Spent', euro(data.spentCents)], [left < 0 ? 'Over budget' : 'Remaining', euro(Math.abs(left))]]
      .map(([k, v]) => <div className="card" key={k}>{k}<b>{v}</b></div>)}</div>
    <progress className={left < 0 ? 'over' : ''} max={trip.totalBudget * 100} value={data.spentCents} aria-label="Budget used"/>
    {canEdit && <form className="card" onSubmit={e => { const [all, f, form] = values(e)
        run(async () => { await api(base, 'POST', {description: f.description, amount: +f.amount, splitBetween: all.getAll('who').map(Number)}); form.reset(); reload() }) }}>
      <h3>Add an expense you paid</h3>
      <div className="filters"><input name="description" placeholder="Dinner, taxi, tickets" required maxLength="120"/>
        <input name="amount" type="number" step="0.01" min="0.01" placeholder="Amount in €" required/></div>
      <p>Split equally between</p>
      {people.map(p => <label className="check" key={p.userId}><input type="checkbox" name="who" value={p.userId} defaultChecked/>{p.displayName}</label>)}
      <button>Add expense</button></form>}
    <div className="card"><h3>Who pays whom</h3>
      {data.settlements.map(s => <div className="row" key={s.from + '-' + s.to}><span>{name(s.from)} pays {name(s.to)}</span><b>{euro(s.cents)}</b></div>)}
      {!data.settlements.length && <p>Everyone is settled up.</p>}</div>
    <div className="card"><h3>Expenses</h3>
      {data.items.map(x => <div className="row" key={x.id}><span>{x.description}, paid by {name(x.payerId)}, split {x.shared} ways</span>
        <span><b>{euro(x.cents)}</b>{canEdit && <button className="link" onClick={() => run(async () => { await api(`${base}/${x.id}`, 'DELETE'); reload() })}>Delete</button>}</span></div>)}
      {!data.items.length && <p>No expenses yet.</p>}</div></>
}
