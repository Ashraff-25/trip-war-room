import {useEffect, useRef, useState} from 'react'

const KEY = import.meta.env.VITE_GOOGLE_MAPS_API_KEY
let loading
const load = () => loading ||= new Promise((ok, fail) => {
  window.__maps = ok
  window.gm_authFailure = () => document.dispatchEvent(new Event('maps-denied'))
  const s = document.createElement('script')
  s.src = `https://maps.googleapis.com/maps/api/js?key=${KEY}&loading=async&callback=__maps`
  s.onerror = () => { loading = null; fail(Error('Google Maps could not load. Check your connection.')) }
  document.head.append(s)
})
const km = (a, b) => { const r = Math.PI / 180
  const h = Math.sin((b.lat - a.lat) * r / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin((b.lng - a.lng) * r / 2) ** 2
  return 12742 * Math.asin(Math.sqrt(h)) }
const LISBON = {lat: 38.7118, lng: -9.1366}

export default function Nearby({tripId, api, run, version}) {
  const box = useRef(), map = useRef(), pins = useRef([])
  const [ready, setReady] = useState(false), [center, setCenter] = useState(LISBON), [kind, setKind] = useState('restaurant')
  const [places, setPlaces] = useState([]), [picks, setPicks] = useState([]), [chosen, setChosen] = useState(null), [busy, setBusy] = useState(false)

  useEffect(() => { if (!KEY) return
    const denied = () => run(() => { throw Error('Google rejected the API key. Check billing, enabled APIs and restrictions.') })
    document.addEventListener('maps-denied', denied)
    run(async () => { await load()
      const {Map} = await google.maps.importLibrary('maps')
      map.current = new Map(box.current, {center: LISBON, zoom: 15, mapId: 'DEMO_MAP_ID'})
      map.current.addListener('click', e => setCenter(e.latLng.toJSON()))
      setReady(true) })
    return () => document.removeEventListener('maps-denied', denied) }, [])

  useEffect(() => { if (!ready) return
    let stale = false
    run(async () => { setBusy(true)
      try {
        const {Place, SearchNearbyRankPreference} = await google.maps.importLibrary('places')
        const {places: found} = await Place.searchNearby({
          fields: ['id', 'displayName', 'location', 'formattedAddress', 'rating'],
          locationRestriction: {center, radius: 2000}, includedPrimaryTypes: kind === 'room' ? ['guest_house', 'hostel', 'bed_and_breakfast'] : [kind],
          maxResultCount: 20, rankPreference: SearchNearbyRankPreference.DISTANCE})
        const list = await Promise.all(found.map(async p => ({id: p.id, name: p.displayName, address: p.formattedAddress,
          rating: p.rating, pos: p.location.toJSON()})))
        if (!stale) { setPlaces(list); setChosen(null) }
      } finally { setBusy(false) } })
    return () => { stale = true } }, [ready, center, kind])

  useEffect(() => { if (!ready) return
    run(async () => { const {AdvancedMarkerElement, PinElement} = await google.maps.importLibrary('marker')
      pins.current.forEach(m => m.map = null)
      const pin = (position, title, color) => new AdvancedMarkerElement({map: map.current, position, title,
        content: new PinElement({background: color, borderColor: '#fff', glyphColor: '#fff'}).element, gmpClickable: true})
      pins.current = [pin(center, 'Search point', '#f2b632'), ...places.map(p => {
        const m = pin(p.pos, p.name, p.id === chosen ? '#168a46' : '#1f5fbf')
        m.addListener('click', () => setChosen(p.id)); return m })] }) }, [ready, places, chosen])

  useEffect(() => { run(async () => {
    const list = await api(`/trips/${tripId}/picks`)
    if (!KEY) return setPicks(list)
    await load(); const {Place} = await google.maps.importLibrary('places')
    setPicks(await Promise.all(list.map(async x => { const p = new Place({id: x.placeId})
      await p.fetchFields({fields: ['displayName']}).catch(() => {})
      return {...x, name: p.displayName || 'Place unavailable'} }))) }) }, [tripId, version])

  const locate = () => navigator.geolocation.getCurrentPosition(
    g => { const c = {lat: g.coords.latitude, lng: g.coords.longitude}; setCenter(c); map.current.panTo(c) },
    () => run(() => { throw Error('Location is blocked. Allow it in the browser, or click the map instead.') }))
  const choose = id => run(async () => { await api(`/trips/${tripId}/picks`, 'PUT', {kind, placeId: id}); setChosen(id)
    if (!picks.some(x => x.placeId === id)) setTimeout(() => map.current.panTo(places.find(p => p.id === id).pos)) })

  if (!KEY) return <p className="card">Map is off. Add VITE_GOOGLE_MAPS_API_KEY to client/.env.local and restart npm run dev.</p>
  return <div className="card"><h3>Real places near you</h3>
    <div className="filters">
      <button onClick={locate} disabled={!ready}>Use my location</button>
      <button onClick={() => { setCenter(LISBON); map.current.panTo(LISBON) }} disabled={!ready}>Go to Lisbon</button>
      <select aria-label="Place type" value={kind} onChange={e => setKind(e.target.value)}>
        <option value="restaurant">Restaurants</option><option value="hotel">Hotels</option><option value="room">Rooms to rent</option></select>
    </div>
    <p>Click anywhere on the map to search within 2 km of that point.</p>
    <div ref={box} className="map"/>
    <p>{busy ? 'Searching…' : `${places.length} closest results`}</p>
    <div className="results">{places.map(p => <div className={'row' + (p.id === chosen ? ' active' : '')} key={p.id}>
      <span><b>{p.name}</b><br/>{p.address}<br/>{km(center, p.pos).toFixed(2)} km away
        {p.rating && `, rated ${p.rating}`}</span>
      <button onClick={() => choose(p.id)}>Choose</button></div>)}</div>
    <h3>Group choices</h3>
    {picks.length ? picks.map(x => <div className="row" key={x.userId + x.kind}><span>{x.displayName}: {x.name}</span><b>{x.kind}</b></div>)
      : <p>No one has chosen a place yet.</p>}
  </div>
}
