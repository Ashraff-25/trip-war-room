import {useEffect, useState} from 'react'
import {createRoot} from 'react-dom/client'
import './style.css'
import Nearby from './Nearby.jsx'
import {Itinerary, Money} from './Plan.jsx'

let access = '', renewing = null
const saved = () => sessionStorage.getItem('rt')
const keep = t => { access = t.accessToken; sessionStorage.setItem('rt', t.refreshToken) }
const raw = (path, method, body) => fetch('/api/v1' + path, {method, body: body && JSON.stringify(body),
  headers: {'Content-Type': 'application/json', ...(access && {Authorization: 'Bearer ' + access})}})
const renew = () => renewing ||= raw('/auth/refresh', 'POST', {refreshToken: saved()})
  .then(async r => { if (!r.ok) throw Error('Please sign in again'); keep(await r.json()) })
  .finally(() => renewing = null)

async function api(path, method = 'GET', body) {
  let r = await raw(path, method, body)
  if (r.status === 401 && saved() && !path.startsWith('/auth')) { await renew(); r = await raw(path, method, body) }
  const data = r.status === 204 ? null : await r.json()
  if (!r.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'Please check the form values')
  return data
}
const fields = e => { e.preventDefault(); return Object.fromEntries(new FormData(e.target)) }
const Input = p => <label>{p.label}<input required {...p}/></label>

function Auth({done, run}) {
  const [isNew, setNew] = useState(false)
  return <form className="card narrow" onSubmit={e => { const f = fields(e)
      run(async () => { if (isNew && f.password !== f.confirm) throw Error('The passwords do not match')
        keep(await api('/auth/' + (isNew ? 'register' : 'login'), 'POST', f)); done() }) }}>
    <h2>{isNew ? 'Create account' : 'Sign in'}</h2>
    {isNew && <Input label="Name" name="displayName"/>}
    <Input label="Email" name="email" type="email"/>
    <Input label="Password" name="password" type="password" minLength="8"/>
    {isNew && <Input label="Confirm password" name="confirm" type="password" minLength="8"/>}
    <button>{isNew ? 'Register' : 'Sign in'}</button>
    <button type="button" className="link" onClick={() => setNew(!isNew)}>{isNew ? 'I have an account' : 'Create an account'}</button>
  </form>
}

function Room({trip, me, run, page}) {
  const [seenMap, setSeenMap] = useState(false), [changes, setChanges] = useState(0)
  useEffect(() => { if (page === 'Explore map') setSeenMap(true) }, [page])
  const [people, setPeople] = useState([]), [online, setOnline] = useState([]), [venues, setVenues] = useState([])
  const [version, setVersion] = useState(0)
  const [q, setQ] = useState({text: '', category: '', diet: '', max: ''})
  const load = () => run(async () => setPeople(await api(`/trips/${trip.tripId}/members`)))
  useEffect(() => {
    let ws, timer, closed = false
    const connect = () => {
      ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws/trips/${trip.tripId}`)
      ws.onopen = () => ws.send(JSON.stringify({token: access}))
      ws.onmessage = e => { const m = JSON.parse(e.data)
        if (m.event === 'trip.picks.changed') setVersion(n => n + 1)
        if (m.event === 'trip.data.changed') setChanges(n => n + 1)
        if (m.payload.online) setOnline(m.payload.online)
        if (m.event === 'trip.members.changed') load() }
      ws.onclose = () => { setOnline([]); if (!closed) timer = setTimeout(() => renew().then(connect, () => {}), 2000) }
    }
    load(); connect()
    run(async () => setVenues((await api(`/destinations/${encodeURIComponent(trip.destination)}/venues`)).venues))
    return () => { closed = true; clearTimeout(timer); ws.close() }
  }, [trip.tripId])
  const mine = people.find(p => p.userId === me.id)?.role
  const [tab, setTab] = useState('Hotels')
  const tabs = {Hotels: ['lodging'], Restaurants: ['breakfast', 'lunch', 'dinner'], Experiences: ['activity']}
  const icons = {lodging: '🏨', breakfast: '🥐', lunch: '🥗', dinner: '🍽️', activity: '🧭'}
  const inTab = venues.filter(v => tabs[tab].includes(v.category))
  const shown = inTab.filter(v => v.name.toLowerCase().includes(q.text.toLowerCase())
    && (!q.category || v.category === q.category) && (!q.diet || v.dietaryTags.includes(q.diet))
    && (!q.max || v.pricePerPerson <= +q.max))
    .sort((a, b) => q.sort === 'high' ? b.pricePerPerson - a.pricePerPerson : a.pricePerPerson - b.pricePerPerson)
  const select = (key, label, list) => <select aria-label={label} value={q[key] || ''} onChange={e => setQ({...q, [key]: e.target.value})}>
    <option value="">{label}</option>{list.map(x => <option key={x}>{x}</option>)}</select>
  return <section>
    {page === 'Overview' && <div className="hero"><h2>{trip.destination}</h2>
      <p>{trip.startDate} to {trip.endDate}. Group budget €{trip.totalBudget.toLocaleString()}.</p>
      <button onClick={() => run(() => navigator.clipboard.writeText(trip.inviteCode))}>Copy invite code {trip.inviteCode}</button>
    </div>}
    {page === 'Itinerary' && <Itinerary trip={trip} api={api} run={run} version={changes} canEdit={mine !== 'viewer'}/>}
    {page === 'Budget' && <Money trip={trip} api={api} run={run} version={changes} people={people} canEdit={mine !== 'viewer'}/>}
    {(page === 'Members' || page === 'Overview') && <div className="card"><h3>Travellers ({people.length} of {trip.maxParticipants})</h3>
      {people.map(p => <div className="row" key={p.userId}>
        <span><i className={online.includes(p.userId) ? 'on' : ''}/>{p.displayName}</span>
        {mine === 'leader' && p.role !== 'leader'
          ? <select value={p.role} onChange={e => run(() => api(`/trips/${trip.tripId}/members/${p.userId}`, 'PATCH', {role: e.target.value}))}>
              <option>planner</option><option>viewer</option></select>
          : <b>{p.role}</b>}
      </div>)}
    </div>}
    {seenMap && <div hidden={page !== 'Explore map'}><Nearby tripId={trip.tripId} api={api} run={run} version={version}/></div>}
    {page === 'Stays and food' && <><h2>Sample catalogue</h2><p>Fictional venues for Lisbon.</p>
    <nav className="tabs">{Object.keys(tabs).map(t => <button key={t} aria-pressed={t === tab}
      onClick={() => { setTab(t); setQ({text: '', category: '', diet: '', max: ''}) }}>{t}</button>)}</nav>
    <div className="filters">
      <input placeholder={'Search ' + tab.toLowerCase()} value={q.text} onChange={e => setQ({...q, text: e.target.value})}/>
      {tab === 'Restaurants' && <>{select('category', 'Any meal', tabs.Restaurants)}
        {select('diet', 'Any diet', ['vegetarian', 'vegan', 'halal', 'gluten-free'])}</>}
      <input type="number" min="0" placeholder="Max € per person" value={q.max} onChange={e => setQ({...q, max: e.target.value})}/>
      <select aria-label="Sort" value={q.sort || 'low'} onChange={e => setQ({...q, sort: e.target.value})}>
        <option value="low">Price: low to high</option><option value="high">Price: high to low</option></select>
    </div>
    <p>{shown.length} of {inTab.length} {tab.toLowerCase()}</p>
    <div className="grid">{shown.map(v => <article className="card venue" key={v.venueId}>
      <div className={'art ' + v.category} aria-hidden="true">{icons[v.category]}</div>
      <h3>{v.name}</h3>
      <p>{tab === 'Hotels' ? 'Lisbon hotel' : `${v.category}, open ${v.hours.open} to ${v.hours.close}`}</p>
      <p className="price">€{v.pricePerPerson} <small>per person</small></p>
      {v.dietaryTags.map(t => <span className="tag" key={t}>{t}</span>)}
      {tab === 'Hotels' && <Rooms id={v.venueId} run={run}/>}
    </article>)}</div>
    {!shown.length && <p className="card">Nothing matches these filters. Clear the search or raise the maximum price.</p>}</>}
  </section>
}

function Rooms({id, run}) {
  const [list, setList] = useState(null)
  const toggle = () => list ? setList(null) : run(async () => setList(await api(`/venues/${id}/rooms`)))
  return <div><button onClick={toggle} aria-expanded={!!list}>{list ? 'Hide rooms' : 'View rooms'}</button>
    {list?.map(r => <div className="row" key={r.name}><span>{r.name}, sleeps {r.sleeps}</span><b>€{r.pricePerNight} a night</b></div>)}</div>
}

function App() {
  const [me, setMe] = useState(null), [trips, setTrips] = useState([]), [open, setOpen] = useState(null), [error, setError] = useState(''), [page, setPage] = useState('Overview')
  const run = async fn => { try { setError(''); await fn() } catch (e) { setError(e.message) } }
  const refresh = async id => { const list = await api('/trips'); setTrips(list); if (id) setOpen(id) }
  const start = () => run(async () => { setMe(await api('/me')); await refresh() })
  useEffect(() => { if (saved()) run(async () => { await renew(); await start() }) }, [])
  const signOut = () => run(async () => { await api('/auth/logout', 'POST', {refreshToken: saved()})
    sessionStorage.clear(); access = ''; setMe(null); setOpen(null); setTrips([]) })
  const trip = trips.find(t => t.tripId === open)
  return <>
    <div className="scene" aria-hidden="true"><div/></div><header><h1>✈ Trip War Room</h1>{me && <span>{me.displayName} <button onClick={signOut}>Sign out</button></span>}</header>
    {error && <p className="error" role="alert">{error}</p>}
    {!me ? <div className="welcome"><div className="pitch"><h2>Plan the trip together, split the cost fairly</h2>
      <p>One shared room for your itinerary, budget, places and people.</p>
      <div className="pass" aria-hidden="true"><b>BLR ✈ LIS</b><span>4 travellers, 5 days</span><span>Gate open</span></div></div>
      <Auth done={start} run={run}/></div> : <main>
      <aside>
        <nav className="side">{[['🏠', 'Overview'], ['🗓️', 'Itinerary'], ['💶', 'Budget'], ['🗺️', 'Explore map'], ['🏨', 'Stays and food'], ['👥', 'Members']]
          .map(([icon, name]) => <button key={name} aria-current={page === name ? 'page' : undefined} onClick={() => setPage(name)}><span aria-hidden="true">{icon}</span>{name}</button>)}</nav>
        <h3>My trips</h3>
        {trips.map(t => <button key={t.tripId} className={'trip' + (t.tripId === open ? ' active' : '')} onClick={() => setOpen(t.tripId)}>
          {t.destination}<small>{t.startDate} · {t.myRole}</small></button>)}
        <form className="card" onSubmit={e => { const f = fields(e)
            run(async () => refresh((await api('/trips/join/' + encodeURIComponent(f.code.trim()), 'POST')).tripId)) }}>
          <Input label="Invite code" name="code"/><button>Join trip</button></form>
        <form className="card" onSubmit={e => { const f = fields(e)
            run(async () => refresh((await api('/trips', 'POST', {...f, destination: 'Lisbon, Portugal'})).tripId)) }}>
          <b>New Lisbon trip</b>
          <Input label="Start" name="startDate" type="date" min={new Date().toLocaleDateString('en-CA')}/><Input label="End" name="endDate" type="date"/>
          <Input label="Budget (€)" name="totalBudget" type="number" min="1"/>
          <Input label="Room size" name="maxParticipants" type="number" min="1" max="50" defaultValue="4"/>
          <button>Create</button></form>
      </aside>
      {trip ? <Room key={trip.tripId} page={page} trip={trip} me={me} run={run}/> : <p>Select, join or create a trip.</p>}
    </main>}
  </>
}
createRoot(document.getElementById('root')).render(<App/>)
