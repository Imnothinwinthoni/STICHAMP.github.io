const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
let me=null,cam=null,sendTimer=null;
const roleNames={admin:'Branch Administrator',student:'Student',representative:'Group Representative',operator:'Livestream Operator'};
function toast(message){const t=$('#toast');if(!t)return;t.textContent=message;t.classList.add('show');setTimeout(()=>t.classList.remove('show'),3000)}
async function api(url,opts={}){const r=await fetch(url,{...opts,headers:{'Content-Type':'application/json',...(opts.headers||{})}});const d=await r.json().catch(()=>({}));if(!r.ok)throw new Error(d.error||'Something went wrong.');return d}
function formData(form){return Object.fromEntries(new FormData(form).entries())}
function showPage(name){
 const pages={overview:'overviewPage',account:'accountPage',events:'eventsPage',scrimmages:'scrimmagesPage',livestream:'livestreamPage',leaderboard:'leaderboardPage',branches:'branchesPage'};
 Object.entries(pages).forEach(([key,id])=>{const el=$('#'+id);if(el)el.classList.toggle('hidden',key!==name)});
 $$('.nav[data-page]').forEach(b=>b.classList.toggle('active',b.dataset.page===name));
 const titles={overview:'Branch Overview',account:'My Account',events:'Events & Competitions',scrimmages:'Scrimmage Hub',livestream:'Website Livestream',leaderboard:'Branch Leaderboard',branches:'STI School Branches'};
 $('#pageTitle').textContent=titles[name]||'Branch Overview';$('#crumb').textContent=(name||'overview').toUpperCase();
 if(name==='overview')loadDashboard();
 if(name==='events')loadDashboard();
 if(name==='scrimmages')loadDashboard();
 if(name==='livestream')checkStream();
 if(name==='leaderboard')loadLeaderboard();
 if(name==='branches')loadBranches();
}
function showApp(){
 $('#auth').classList.add('hidden');$('#app').classList.remove('hidden');
 $('#sideBranch').textContent=(me.branch||'STI BRANCH').toUpperCase();$('#sideRole').textContent=roleNames[me.role]||me.role;
 $('#userName').textContent=me.name;$('#userRole').textContent=roleNames[me.role]||me.role;
 $('#avatar').textContent=(me.name||'U')[0].toUpperCase();$('#welcomeName').textContent=me.name;
 $('#accountName').textContent=me.name;$('#accountAvatar').textContent=(me.name||'U')[0].toUpperCase();
 $('#accountId').textContent=me.school_id;$('#accountRole').textContent=roleNames[me.role]||me.role;
 $('#accountBranch').textContent=me.branch;$('#accountTeam').textContent=me.team||'Not assigned';
 $('#createEventBtn').classList.toggle('hidden',me.role!=='admin');
 $('#requestScrimBtn').classList.toggle('hidden',me.role!=='representative');
 $('#operatorPanel').classList.toggle('hidden',me.role!=='operator');
 const actions={admin:['Publish a branch event','Review scrimmage approvals'],representative:['Submit a scrimmage request','Track team requests'],operator:['Start a website livestream','Monitor broadcast status'],student:['Explore STI branches','View student teams']};
 $('#roleActions').innerHTML=(actions[me.role]||[]).map(x=>`<span class="action-chip">${x}</span>`).join('');
 showPage('overview');
}
async function loadDashboard(){
 try{
  const d=await api('/api/dashboard');
  $('#eventCount').textContent=d.events.length;$('#scrimCount').textContent=d.scrimmages.length;
  $('#streamStatus').textContent=d.stream?'LIVE':'OFFLINE';
  const next=$('#nextEvents');
  if(d.events.length){next.className='event-list';next.innerHTML=d.events.slice(0,4).map(e=>`<article class="event-item"><b>${escapeHtml(e.title)}</b><span>${escapeHtml(e.category)} · ${escapeHtml(e.event_date)}</span></article>`).join('')}
  else{next.className='empty';next.innerHTML='<b>No upcoming events yet</b><span>When your branch admin publishes an event, it will appear here.</span>'}
  const ol=$('#overviewLeaderboard');
  if(ol)ol.innerHTML=d.leaderboard.length?d.leaderboard.map((x,i)=>`<div class="leader-row"><b>${i+1}. ${escapeHtml(x.team_name)}</b><span>${x.points} pts · ${x.wins} wins</span></div>`).join(''):'<b>No verified rankings yet</b><span>Team rankings will appear after eligible matches are completed and verified.</span>';
  const ev=$('#eventsList');if(ev)ev.innerHTML=d.events.length?d.events.map(e=>`<article class="event-item"><b>${escapeHtml(e.title)}</b><span>${escapeHtml(e.category)} · ${escapeHtml(e.event_date)} · ${escapeHtml(e.venue||'Venue TBA')}</span><p>${escapeHtml(e.details||'')}</p></article>`).join(''):'<b>No events published yet</b><span>Check back when your branch admin posts the next activity.</span>';
  const sl=$('#scrimList');if(sl)sl.innerHTML=d.scrimmages.length?d.scrimmages.map(s=>`<article class="event-item"><b>${escapeHtml(s.opponent||'Scrimmage')}</b><span>${escapeHtml(s.category||'')} · ${escapeHtml(s.event_date||'')} · ${escapeHtml(s.status||'Pending')}</span></article>`).join(''):'<b>No scrimmages yet</b><span>There are currently no submitted or scheduled matches.</span>';
 }catch(e){if(e.message.includes('sign in')){me=null;$('#app').classList.add('hidden');$('#auth').classList.remove('hidden')}else toast(e.message)}
}
function escapeHtml(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
async function loadLeaderboard(){try{const d=await api('/api/dashboard');$('#leaderboardList').innerHTML=d.leaderboard.length?d.leaderboard.map((x,i)=>`<div class="leader-row"><b>${i+1}. ${escapeHtml(x.team_name)}</b><span>${x.points} pts · ${x.wins} wins · ${x.losses} losses</span></div>`).join(''):'<b>No leaderboard rankings yet</b><span>Rankings will appear after approved matches are completed, livestreamed, and verified by an authorized official.</span>'}catch(e){toast(e.message)}}
async function loadBranches(){try{const d=await api('/api/branches');$('#branchList').innerHTML=d.branches.map(b=>`<button class="branch-option" data-branch="${escapeHtml(b.name)}"><b>${escapeHtml(b.name)}</b><span>${b.student_count} students</span></button>`).join('');$$('[data-branch]').forEach(b=>b.onclick=()=>loadBranchStudents(b.dataset.branch))}catch(e){toast(e.message)}}
async function loadBranchStudents(branch){try{const d=await api('/api/branches/'+encodeURIComponent(branch)+'/students');$('#branchDirectoryTitle').textContent=d.branch;$('#branchStudents').innerHTML=d.students.length?d.students.map(s=>`<div class="student-row"><b>${escapeHtml(s.name)}</b><span>${escapeHtml(s.team||'Not assigned')}</span></div>`).join(''):'<b>No students listed</b>'}catch(e){toast(e.message)}}
async function checkStream(){try{const d=await api('/api/dashboard');$('#viewerStatus').textContent=d.stream?'● LIVE':'● OFFLINE';$('#streamStatus').textContent=d.stream?'LIVE':'OFFLINE';if(d.stream){$('#viewerFrame').src='/api/stream/frame?branch='+encodeURIComponent(me.branch)+'&t='+Date.now();$('#viewerFrame').classList.remove('hidden');$('#streamPlaceholder').classList.add('hidden')}else{$('#viewerFrame').classList.add('hidden');$('#streamPlaceholder').classList.remove('hidden')}}catch(e){}}
$$('.nav[data-page]').forEach(button=>button.addEventListener('click',()=>showPage(button.dataset.page)));
$('#loginForm').addEventListener('submit',async e=>{e.preventDefault();const btn=e.submitter||e.target.querySelector('button[type="submit"],button');btn.disabled=true;try{const d=await api('/api/login',{method:'POST',body:JSON.stringify(formData(e.target))});me=d.user;showApp();toast('Signed in successfully.')}catch(err){toast(err.message)}finally{btn.disabled=false}});
$('#logout').onclick=async()=>{try{await api('/api/logout',{method:'POST',body:'{}'})}finally{me=null;location.reload()}};
$('#createEventBtn').onclick=()=>$('#eventFormWrap').classList.toggle('hidden');
$('#eventForm').onsubmit=async e=>{e.preventDefault();try{await api('/api/events',{method:'POST',body:JSON.stringify(formData(e.target))});e.target.reset();$('#eventFormWrap').classList.add('hidden');toast('Event published.');loadDashboard()}catch(x){toast(x.message)}};
$('#requestScrimBtn').onclick=()=>$('#scrimFormWrap').classList.toggle('hidden');
$('#scrimForm').onsubmit=async e=>{e.preventDefault();try{await api('/api/scrimmages',{method:'POST',body:JSON.stringify(formData(e.target))});e.target.reset();$('#scrimFormWrap').classList.add('hidden');toast('Scrimmage request sent.');loadDashboard()}catch(x){toast(x.message)}};
document.addEventListener('click',async e=>{const b=e.target.closest('[data-decision]');if(b){try{await api(`/api/scrimmages/${b.dataset.id}/decision`,{method:'POST',body:JSON.stringify({action:b.dataset.decision})});toast('Request updated.');loadDashboard()}catch(x){toast(x.message)}}});
$('#startStream').onclick=async()=>{try{await api('/api/stream/start',{method:'POST',body:'{}'});cam=await navigator.mediaDevices.getUserMedia({video:{width:960,height:540},audio:false});$('#localVideo').srcObject=cam;$('#localVideo').classList.remove('hidden');$('#operatorMessage').textContent='Broadcasting. Keep this page open.';$('#startStream').disabled=true;$('#stopStream').disabled=false;const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d');sendTimer=setInterval(async()=>{if(!cam)return;const v=$('#localVideo');if(!v.videoWidth)return;canvas.width=480;canvas.height=Math.round(480*v.videoHeight/v.videoWidth);ctx.drawImage(v,0,0,canvas.width,canvas.height);try{await api('/api/stream/frame',{method:'POST',body:JSON.stringify({frame:canvas.toDataURL('image/jpeg',.55)})})}catch(err){}},350);toast('Livestream started.')}catch(e){toast(e.message||'Camera access was denied.');await api('/api/stream/stop',{method:'POST',body:'{}'}).catch(()=>{})}};
$('#stopStream').onclick=async()=>{clearInterval(sendTimer);sendTimer=null;if(cam){cam.getTracks().forEach(t=>t.stop());cam=null}await api('/api/stream/stop',{method:'POST',body:'{}'}).catch(()=>{});$('#localVideo').classList.add('hidden');$('#startStream').disabled=false;$('#stopStream').disabled=true;$('#operatorMessage').textContent='Broadcast stopped.';checkStream();toast('Livestream stopped.')};
$('#passwordForm').onsubmit=async e=>{e.preventDefault();try{const d=await api('/api/password/change',{method:'POST',body:JSON.stringify(formData(e.target))});toast(d.message||'Password updated.');e.target.reset()}catch(x){toast(x.message)}};
(async()=>{try{const d=await api('/api/me');if(d.user){me=d.user;showApp()}else{$('#app').classList.add('hidden');$('#auth').classList.remove('hidden')}}catch(e){$('#app').classList.add('hidden');$('#auth').classList.remove('hidden')}})();
setInterval(()=>{if(me){loadDashboard();if(!$('#livestreamPage').classList.contains('hidden'))checkStream()}},10000);
