const $=s=>document.querySelector(s);
const rel=p=>p.replace(/^\//,'');
const api=async(path,opt={})=>{const r=await fetch(rel(path),{headers:{'content-type':'application/json'},...opt,body:opt.body?JSON.stringify(opt.body):undefined});const j=await r.json().catch(()=>({}));if(!r.ok)throw new Error(j.detail||r.statusText);return j};
const log=(msg,cls='')=>{const d=document.createElement('div');d.textContent=`${new Date().toLocaleTimeString()}  ${msg}`;if(cls)d.className=cls;$('#log').prepend(d)};
let SPECS=[],WORDS=[],current=null,currentNumber=null,record=null,account=null,AUTH={mode:'standalone'};

async function boot(){
  AUTH=await api('/api/auth/status');if(AUTH.mode==='app'){$('#who').textContent=AUTH.user_name||AUTH.user_id;if(!AUTH.set_up){$('#dlgSetup').showModal();return}if(!AUTH.logged_in){$('#dlgLogin').showModal();return}}
  SPECS=await api('/api/specs');WORDS=await api('/api/vocab/words');
  await refreshAccount();buildNav();showAccount();pollStatus();openTrace();
}
async function refreshAccount(){account=await api('/api/account');$('#acctName').textContent=account.name+(account.file?`  [${account.file}]`:'  [unsaved]')}
function buildNav(){
  const nav=$('#nav');nav.innerHTML='';
  const add=(label,id,n)=>{const b=document.createElement('button');b.innerHTML=`<span>${esc(label)}</span>${n!==undefined?`<span class="n">${esc(n)}</span>`:''}`;b.dataset.view=id;b.onclick=()=>{[...nav.querySelectorAll('button')].forEach(x=>x.classList.remove('active'));b.classList.add('active');route(id)};nav.appendChild(b)};
  const group=t=>{const d=document.createElement('div');d.className='group';d.textContent=t;nav.appendChild(d)};
  group('Account');add('Account and connection','account');add('Import from ElkRP','import');
  group('Programming');for(const s of SPECS)add(s.label,'table:'+s.name,account.counts[s.name]);
  group('Panel');add('Live panel tools','panel');
}
function route(id){
  if(id==='account')return showAccount();
  if(id==='import')return $('#dlgImport').showModal();
  if(id==='panel')return showPanel();
  if(id.startsWith('table:'))return showTable(SPECS.find(s=>s.name===id.slice(6)));
}
function showAccount(){
  $('#main').classList.add('single');$('#list').classList.add('hidden');
  const c=account.connection,i=account.identity;
  $('#editor').innerHTML=`<h2>Account</h2><div class="form">
   <div class="field"><label>Name</label><input id="aName" value="${esc(account.name)}"></div>
   <div class="field"><label>Panel</label><input value="${esc(i.control_type)} ${esc(i.software_version)} serial ${esc(i.serial_number)}" disabled></div>
   <div class="field"><label>Connection method</label><select id="aMethod"><option value="network"${c.method==='network'?' selected':''}>Network</option><option value="serial"${c.method==='serial'?' selected':''}>Serial</option></select></div>
   <div class="field"><label>Host</label><input id="aHost" value="${esc(c.host)}"></div>
   <div class="field"><label>Port</label><input id="aPort" value="${esc(c.port)}"></div>
   <div class="field"><label>Serial port</label><input id="aSerial" value="${esc(c.serial_port)}"></div>
   <div class="field"><label>Baud</label><input id="aBaud" value="${esc(c.baud)}"></div>
   <div class="field" style="grid-column:1/-1"><label>Notes</label><textarea id="aNotes" rows="3">${esc(account.notes)}</textarea></div></div>
   <div class="actions"><button class="btn primary" id="aSave">Apply</button><button class="btn" id="aNew">New account</button><button class="btn" id="aOpen">Open file</button><button class="btn" id="aSaveFile">Save to file</button></div>
   <p class="note">Account files live in <span class="mono" id="aDir"></span>. Secrets are never written to them.</p>`;
  $('#aSave').onclick=async()=>{await api('/api/account',{method:'PUT',body:{name:$('#aName').value,notes:$('#aNotes').value,connection:{method:$('#aMethod').value,host:$('#aHost').value,port:+$('#aPort').value,serial_port:$('#aSerial').value,baud:+$('#aBaud').value}}});await refreshAccount();log('Account updated')};
  $('#aNew').onclick=async()=>{const n=prompt('Account name');if(!n)return;await api('/api/accounts/new',{method:'POST',body:{name:n}});await refreshAccount();buildNav();showAccount()};
  $('#aSaveFile').onclick=async()=>{const n=account.file||prompt('File name',account.name);if(!n)return;const r=await api('/api/accounts/save',{method:'POST',body:{name:n}});await refreshAccount();log('Saved '+r.file)};
  $('#aOpen').onclick=async()=>{const l=await api('/api/accounts');const n=prompt('Open which file?\n'+l.files.join('\n'),l.files[0]||'');if(!n)return;await api('/api/accounts/open/'+encodeURIComponent(n),{method:'POST'});await refreshAccount();buildNav();showAccount();log('Opened '+n)};
  api('/api/accounts').then(l=>{$('#aDir').textContent=l.directory});
}
async function showTable(spec){
  current=spec;$('#main').classList.remove('single');$('#list').classList.remove('hidden');
  const l=await api('/api/records/'+spec.name);
  const list=$('#list');list.innerHTML=`<div class="toolbar"><button class="btn" id="lAdd">Add</button><span class="note">${esc(l.items.length)} of ${esc(spec.count)}</span></div>`;
  for(const it of l.items){const r=document.createElement('div');r.className='row';r.innerHTML=`<span class="num">${esc(it.number)}</span><span>${esc(it.title)||'<i>(unnamed)</i>'}</span>`;r.onclick=()=>{[...list.querySelectorAll('.row')].forEach(x=>x.classList.remove('active'));r.classList.add('active');openRecord(spec,it.number)};list.appendChild(r)}
  $('#lAdd').onclick=()=>{const n=+prompt(`${spec.label}: number (${spec.first}-${spec.count})`);if(!n||n<spec.first||n>spec.count)return;openRecord(spec,n).then(()=>showTable(spec))};
  $('#editor').innerHTML=`<h2>${esc(spec.label)}</h2><p class="note">${esc(spec.table)}, ${esc(spec.size)} bytes per record${spec.wire?`, wire opcode 0x${esc(spec.wire.opcode.toString(16).padStart(2,'0'))}`:''}.</p>${spec.unmapped_reason?`<p class="note"><span class="tag warn">Not sendable yet</span> ${esc(spec.unmapped_reason)}</p>`:''}<p class="note">Select a record.</p>`;
  if(l.items.length)list.querySelector('.row').click();
}
async function openRecord(spec,number){
  currentNumber=number;const r=await api(`/api/records/${spec.name}/${number}`);record=r.record;
  const ed=$('#editor');ed.innerHTML=`<h2>${esc(spec.label)} ${esc(number)}</h2>`;
  const form=document.createElement('div');form.className='form';
  for(const f of [...spec.fields,...spec.extra]){if(f.hidden)continue;form.appendChild(fieldEditor(f))}
  ed.appendChild(form);
  const act=document.createElement('div');act.className='actions';
  act.innerHTML=`<button class="btn primary" id="rSave">Apply</button><button class="btn" id="rBytes">Show bytes</button><button class="btn" id="rRead">Read from panel</button><button class="btn" id="rVerify">Verify CRC</button><button class="btn" id="rPreview">Preview send</button><button class="btn danger" id="rSend">Send to panel</button><button class="btn" id="rDel">Remove</button>`;
  ed.appendChild(act);
  const hex=document.createElement('div');hex.className='hex';hex.textContent=r.hex;ed.appendChild(hex);
  const wired=!!spec.wire;$('#rRead').disabled=$('#rVerify').disabled=$('#rPreview').disabled=$('#rSend').disabled=!wired;
  $('#rVerify').onclick=async()=>{try{const v=await api('/api/panel/verify',{method:'POST',body:{spec:spec.name,number}});log(`${spec.label} ${number}: panel CRC ${v.panel_crc}, local CRC ${v.local_crc}, ${v.match?'match':'DIFFER'}`,v.match?'ok':'bad')}catch(e){log('Verify failed: '+e.message,'bad')}};
  $('#rSave').onclick=async()=>{const res=await api(`/api/records/${spec.name}/${number}`,{method:'PUT',body:record});hex.textContent=res.hex;log(`${spec.label} ${number} applied`)};
  $('#rBytes').onclick=async()=>{const res=await api(`/api/records/${spec.name}/${number}`);hex.textContent=res.hex};
  $('#rDel').onclick=async()=>{if(!confirm('Remove this record from the account file?'))return;await api(`/api/records/${spec.name}/${number}`,{method:'DELETE'});showTable(spec)};
  $('#rRead').onclick=async()=>{try{const res=await api('/api/panel/read',{method:'POST',body:{spec:spec.name,number}});hex.textContent='panel: '+res.hex;const d=Object.keys(res.diff);log(d.length?`${spec.label} ${number}: panel differs in ${d.join(', ')}`:`${spec.label} ${number}: panel matches local`);if(d.length&&confirm('Replace the local record with the panel copy?')){await api(`/api/records/${spec.name}/${number}`,{method:'PUT',body:res.record});openRecord(spec,number)}}catch(e){log('Read failed: '+e.message,'bad')}};
  $('#rPreview').onclick=async()=>{await $('#rSave').onclick();const res=await api('/api/panel/write',{method:'POST',body:{spec:spec.name,number,dry_run:true}});hex.textContent='would send frame:\n'+res.frame;log('Preview shown; nothing sent')};
  $('#rSend').onclick=async()=>{await $('#rSave').onclick();const res=await api('/api/panel/write',{method:'POST',body:{spec:spec.name,number,dry_run:true}});if(!confirm(`Send ${spec.label} ${number} to the panel?\n\n${res.frame}`))return;try{const w=await api('/api/panel/write',{method:'POST',body:{spec:spec.name,number,dry_run:false}});hex.textContent='sent:\n'+w.frame+'\nreply:\n'+w.reply;log(`${spec.label} ${number} sent`,'ok')}catch(e){log('Send failed: '+e.message,'bad')}};
}
function fieldEditor(f){
  const d=document.createElement('div');d.className='field';const lab=document.createElement('label');lab.textContent=f.label;d.appendChild(lab);
  if(f.kind==='u8'&&f.bits.length){
    const box=document.createElement('div');box.className='bits';
    for(const b of f.bits){const l=document.createElement('label');
      if(b.width===1){const c=document.createElement('input');c.type='checkbox';c.checked=!!((record[f.name]>>b.lsb)&1);c.onchange=()=>{const m=1<<b.lsb;record[f.name]=c.checked?(record[f.name]|m):(record[f.name]&~m)};l.append(c,b.label||b.name)}
      else{const s=document.createElement('select');const mask=(1<<b.width)-1;for(let v=0;v<=mask;v++){const o=document.createElement('option');o.value=v;o.textContent=b.choices[v]!==undefined?b.choices[v]:String(v);s.appendChild(o)}s.value=(record[f.name]>>b.lsb)&mask;s.onchange=()=>{record[f.name]=(record[f.name]&~(mask<<b.lsb))|((+s.value&mask)<<b.lsb)};l.append(b.label||b.name,s)}
      box.appendChild(l)}
    d.appendChild(box);return d}
  if(f.kind==='u8'&&f.choices.length){const s=document.createElement('select');f.choices.forEach((c,i)=>{const o=document.createElement('option');o.value=i;o.textContent=`${i}: ${c}`;s.appendChild(o)});s.value=record[f.name];s.onchange=()=>record[f.name]=+s.value;d.appendChild(s);return d}
  if(f.kind==='u8'||f.kind==='u16'){const i=document.createElement('input');i.type='number';i.min=f.minimum;i.max=f.kind==='u16'?65535:f.maximum;i.value=record[f.name];i.className='mono';i.onchange=()=>record[f.name]=+i.value;d.appendChild(i);return d}
  if(f.kind==='voice'){const v=document.createElement('div');v.className='voice';for(let k=0;k<f.length;k++){const s=document.createElement('select');const o0=document.createElement('option');o0.value=0;o0.textContent='(none)';s.appendChild(o0);for(const w of WORDS){const o=document.createElement('option');o.value=w.id;o.textContent=w.text;s.appendChild(o)}s.value=record[f.name][k];s.onchange=()=>record[f.name][k]=+s.value;v.appendChild(s)}d.appendChild(v);return d}
  const i=document.createElement('input');i.value=record[f.name]??'';i.maxLength=f.length;if(f.kind!=='text')i.className='mono';if(f.kind==='code')i.type='password';i.onchange=()=>record[f.name]=i.value;d.appendChild(i);return d;
}
function showPanel(){
  $('#main').classList.add('single');$('#list').classList.add('hidden');
  $('#editor').innerHTML=`<h2>Live panel tools</h2><p class="note">These operate on the connected panel. Reads are safe. Writes are previewed as exact frames and require confirmation.</p>
   <div class="actions"><button class="btn primary" id="pReceive">Receive all from panel</button><button class="btn" id="pStatus">Refresh status</button><button class="btn" id="pTrace">Dump trace</button><button class="btn danger" id="pDisc">Disconnect</button></div>
   <p class="note" id="pProgress">Receive reads every mapped table item by item and replaces the local copy; unanswered items are listed, not treated as errors.</p><div class="hex" id="pOut"></div>`;
  $('#pReceive').onclick=async()=>{if(!confirm('Read every mapped table from the panel into the open account? Local edits to those tables are replaced.'))return;try{await api('/api/panel/receive',{method:'POST',body:{}});log('Receive started')}catch(e){log('Receive failed: '+e.message,'bad')}};
  $('#pStatus').onclick=async()=>{$('#pOut').textContent=JSON.stringify(await api('/api/panel/status'),null,1)};
  $('#pTrace').onclick=async()=>{const t=await api('/api/panel/trace');$('#pOut').textContent=t.map(x=>`${x.when} ${x.direction} ${x.hex}  ${x.note}`).join('\n')||'(empty)'};
  $('#pDisc').onclick=async()=>{await api('/api/panel/disconnect',{method:'POST'});log('Disconnected');pollStatus()};
}
async function pollStatus(){try{const s=await api('/api/panel/status');$('#panelStatus').innerHTML=s.connected?`<span class="tag ok">Online</span> <span class="mono">${esc(s.login.firmware)} sn ${esc(s.login.serial_number)}</span>`:`<span class="tag bad">Offline</span>`;$('#btnConnect').textContent=s.connected?'Disconnect':'Connect'}catch(e){}}
$('#btnConnect').onclick=async()=>{const s=await api('/api/panel/status');if(s.connected){await api('/api/panel/disconnect',{method:'POST'});log('Disconnected');return pollStatus()}const d=await api('/api/defaults');const c=d.from_app?d:account.connection;$('#cMethod').value=c.method;$('#cHost').value=c.host;$('#cPort').value=c.port;$('#cSerial').value=c.serial_port;$('#cBaud').value=c.baud;$('#cRelease').textContent=d.release_integration?'The elkm1 integration is disabled for the session and re-enabled afterwards; its entities are absent meanwhile.':'';$('#dlgConnect').showModal()};
$('#cCancel').onclick=()=>$('#dlgConnect').close();
$('#cGo').onclick=async()=>{try{const r=await api('/api/panel/connect',{method:'POST',body:{method:$('#cMethod').value,host:$('#cHost').value,port:+$('#cPort').value,serial_port:$('#cSerial').value,baud:+$('#cBaud').value,rp_code:$('#cCode').value}});$('#cCode').value='';$('#dlgConnect').close();log(`Logged in: firmware ${r.login.firmware}, serial ${r.login.serial_number}`,'ok');pollStatus()}catch(e){log('Connect failed: '+e.message,'bad')}};
$('#iCancel').onclick=()=>$('#dlgImport').close();
$('#iList').onclick=async()=>{try{const r=await api('/api/import/mdb',{method:'POST',body:{path:$('#iPath').value,password:$('#iPass').value}});const s=$('#iAccount');s.innerHTML='';for(const a of r.accounts){const o=document.createElement('option');o.value=a.Account;o.textContent=`${a.Account}: ${a.Name} (${a.ControlType})`;s.appendChild(o)}$('#iGo').disabled=!r.accounts.length;log(`${r.accounts.length} account(s) in database`)}catch(e){log('Import failed: '+e.message,'bad')}};
$('#iGo').onclick=async()=>{try{await api('/api/import/mdb',{method:'POST',body:{path:$('#iPath').value,password:$('#iPass').value,account_id:String($('#iAccount').value)}});$('#iPass').value='';$('#dlgImport').close();await refreshAccount();buildNav();showAccount();log('Imported '+account.name,'ok')}catch(e){log('Import failed: '+e.message,'bad')}};
$('#sGo').onclick=async()=>{if($('#sPass').value!==$('#sPass2').value)return log('Passphrases differ','bad');try{await api('/api/auth/setup',{method:'POST',body:{passphrase:$('#sPass').value}});$('#sPass').value=$('#sPass2').value='';$('#dlgSetup').close();location.reload()}catch(e){log('Setup failed: '+e.message,'bad')}};
$('#lGo').onclick=async()=>{try{await api('/api/auth/login',{method:'POST',body:{passphrase:$('#lPass').value}});$('#lPass').value='';$('#dlgLogin').close();location.reload()}catch(e){log('Login failed: '+e.message,'bad')}};
$('#uGo').onclick=async()=>{try{await api('/api/auth/step_up',{method:'POST',body:{passphrase:$('#uPass').value}});$('#uPass').value='';$('#dlgStepUp').close();log('Writes enabled for this session','ok');refreshWriteState()}catch(e){log('Enable writes failed: '+e.message,'bad')}};
$('#uCancel').onclick=()=>$('#dlgStepUp').close();
$('#btnWrites').onclick=()=>{if(AUTH.mode!=='app'){return log(AUTH.read_only?'The service is configured read only':'Standalone mode: writes are always enabled on localhost')}$('#dlgStepUp').showModal()};
async function refreshWriteState(){try{AUTH=await api('/api/auth/status');const b=$('#btnWrites');b.textContent=AUTH.read_only?'Read only':(AUTH.can_write?'Writes enabled':'Enable writes');b.disabled=!!AUTH.read_only;$('#loginWho').textContent=AUTH.user_name||AUTH.user_id}catch(e){}}
function openTrace(){try{const base=location.pathname.endsWith('/')?location.pathname:location.pathname+'/';const ws=new WebSocket((location.protocol==='https:'?'wss':'ws')+'://'+location.host+base+'ws/trace');ws.onmessage=ev=>{const t=JSON.parse(ev.data);if(t.kind==='progress'){const p=$('#pProgress');if(p)p.textContent=`${t.message}  (${t.item}/${t.total} in ${t.table})`;return}if(t.kind==='receive_done'){log(`Receive done: read ${JSON.stringify(t.read)}; changed ${JSON.stringify(t.changed)}; unanswered ${Object.values(t.unanswered).reduce((a,b)=>a+b.length,0)} items${t.errors.length?'; errors: '+t.errors.join(' | '):''}`,'ok');refreshAccount().then(buildNav);return}const d=document.createElement('div');d.className=t.direction;d.textContent=`${t.direction} ${t.hex}  ${t.note}`;$('#trace').prepend(d);if($('#trace').childElementCount>400)$('#trace').lastChild.remove()};ws.onclose=()=>setTimeout(openTrace,3000)}catch(e){}}
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
setInterval(pollStatus,10000);setInterval(refreshWriteState,60000);refreshWriteState();boot().catch(e=>log('Startup failed: '+e.message,'bad'));
