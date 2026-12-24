import {useState} from 'react'
import {createRoot} from 'react-dom/client'

function App() {
  const [f, set] = useState({email: '', password: '', displayName: ''})
  const [msg, setMsg] = useState('')
  const send = async path => {
    const body = path === 'login' ? {email: f.email, password: f.password} : f
    const r = await fetch('/api/v1/auth/' + path, {method: 'POST',
      headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)})
    setMsg(r.ok ? 'Signed in' : 'Failed (' + r.status + ')')
  }
  return <main>
    <h1>Trip War Room</h1>
    {Object.keys(f).map(k => <p key={k}><input placeholder={k} type={k === 'password' ? k : 'text'}
      value={f[k]} onChange={e => set({...f, [k]: e.target.value})}/></p>)}
    <button onClick={() => send('register')}>Register</button>{' '}
    <button onClick={() => send('login')}>Log in</button>
    <p>{msg}</p>
  </main>
}
createRoot(document.getElementById('root')).render(<App/>)
