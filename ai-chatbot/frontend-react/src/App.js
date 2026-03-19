import React, {useState} from 'react';
import axios from 'axios';
import './index.css';
function App(){
  const [messages,setMessages]=useState([]);
  const [input,setInput]=useState('');
  const [backend,setBackend]=useState('http://localhost:8000');
  const [token,setToken]=useState('');
  const [personality,setPersonality]=useState('friendly');
  const [username,setUsername]=useState('');
  const [password,setPassword]=useState('');
  const [audioSrc,setAudioSrc]=useState(null);

  const register = async ()=>{
    try{
      await axios.post(backend+'/register',{username,password});
      alert('Registered. Now login.');
    }catch(e){alert('Reg error:'+e)}
  }
  const login = async ()=>{
    try{
      const res = await axios.post(backend+'/login',{username,password});
      setToken(res.data.token);
      alert('Logged in');
    }catch(e){alert('Login error:'+e)}
  }

  const send = async ()=>{
    if(!input) return;
    setMessages(prev=>[...prev,{role:'user',text:input}]);
    try{
      const res = await axios.post(backend+'/chat',{text:input,personality},{headers:{Authorization:'Bearer '+token}});
      setMessages(prev=>[...prev,{role:'assistant',text:res.data.reply,personality}]);
    }catch(e){setMessages(prev=>[...prev,{role:'assistant',text:'[error] '+String(e)}]);}
    setInput('');
  }

  const uploadKB = async (file) =>{
    const fd = new FormData(); fd.append('file', file);
    const res = await axios.post(backend + '/upload_kb', fd, {headers:{Authorization:'Bearer '+token,'Content-Type':'multipart/form-data'}});
    alert('KB uploaded: '+res.data.id);
  }

  const uploadAudio = async (file)=>{
    const fd = new FormData(); fd.append('audio', file);
    const res = await axios.post(backend + '/transcribe', fd, {headers:{Authorization:'Bearer '+token,'Content-Type':'multipart/form-data'}});
    setMessages(prev=>[...prev,{role:'user',text:res.data.text}]);
  }

  const getTTS = async (text)=>{
    const res = await axios.get(backend + '/tts', {params:{text}, headers:{Authorization:'Bearer '+token}});
    setAudioSrc(res.data.audio_path);
  }

  return (
    <div className='p-4'>
      <h1 className='text-2xl font-bold mb-4'>AI Chatbot — Final</h1>
      <div className='flex gap-4'>
        <div className='flex-1'>
          <div className='border p-2 h-96 overflow-auto'>
            {messages.map((m,i)=>(<div key={i}><b>{m.role==='user'?'You':'Bot'}:</b> {m.text}</div>))}
          </div>
          <div className='mt-2 flex gap-2'>
            <input value={input} onChange={e=>setInput(e.target.value)} className='flex-1 border p-2' />
            <button onClick={send} className='bg-blue-500 text-white p-2 rounded'>Send</button>
          </div>
          <div className='mt-2'>
            <input type='file' onChange={e=>uploadKB(e.target.files[0])} /> Upload KB (txt/md)
            <input type='file' onChange={e=>uploadAudio(e.target.files[0])} /> Upload audio (transcribe)
          </div>
          {audioSrc && (<div><audio controls src={audioSrc}></audio></div>)}
        </div>
        <div style={{width:300}}>
          <div className='mb-2'>Backend URL<input value={backend} onChange={e=>setBackend(e.target.value)} className='border p-1 w-full'/></div>
          <div className='mb-2'>Username<input value={username} onChange={e=>setUsername(e.target.value)} className='border p-1 w-full'/></div>
          <div className='mb-2'>Password<input value={password} onChange={e=>setPassword(e.target.value)} type='password' className='border p-1 w-full'/></div>
          <div className='mb-2 flex gap-2'><button onClick={register} className='p-2 bg-gray-200'>Register</button><button onClick={login} className='p-2 bg-green-500 text-white'>Login</button></div>
          <div className='mb-2'>Token<input value={token} onChange={e=>setToken(e.target.value)} className='border p-1 w-full'/></div>
          <div className='mb-2'>Personality<select value={personality} onChange={e=>setPersonality(e.target.value)} className='border p-1 w-full'><option>friendly</option><option>professional</option><option>sarcastic</option><option>motivational</option></select></div>
          <div className='mt-4'>
            <button onClick={()=>getTTS('Hello, this is a demo')} className='p-2 bg-indigo-500 text-white'>Generate TTS</button>
          </div>
        </div>
      </div>
    </div>
  );
}
export default App;
