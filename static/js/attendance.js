let roster=[];
const $=id=>document.getElementById(id);
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function count(){let p=roster.filter(x=>x.status==='present').length,a=roster.filter(x=>x.status==='absent').length;$('counts').textContent=`${roster.length} students · ${p} present · ${a} absent · ${roster.length-p-a} not marked`;}
function draw(){const q=$('search').value.toLowerCase();$('rows').innerHTML=roster.filter(x=>x.student_id.toLowerCase().includes(q)).map(x=>`<tr><td><a href="/student/${encodeURIComponent(x.student_id)}"><b>${esc(x.student_id)}</b></a></td><td>${esc(x.program)}</td><td><div class="attendance-status"><label><input type="radio" name="${esc(x.student_id)}" value="present" ${x.status==='present'?'checked':''}> Present</label><label><input type="radio" name="${esc(x.student_id)}" value="absent" ${x.status==='absent'?'checked':''}> Absent</label></div></td></tr>`).join('')||'<tr><td colspan="3">No matching students.</td></tr>';$('totalPill').textContent=`${roster.length} students`;count();}
async function init(){try{let r=await fetch('/api/metadata'),m=await r.json();if(!r.ok)throw Error(m.error||'Metadata unavailable');$('cohort').innerHTML='<option value="">Select cohort</option>'+[...new Set(m.classes.map(x=>x.cohort))].map(x=>`<option>${esc(x)}</option>`).join('');$('subject').innerHTML='<option value="">Select subject</option>'+m.subjects.map(x=>`<option value="${esc(x.subject_id)}">${esc(x.subject_name)} (${esc(x.subject_id)})</option>`).join('');$('cohort').addEventListener('change',()=>{$('program').innerHTML='<option value="">Select program</option>'+[...new Set(m.classes.filter(x=>x.cohort===$('cohort').value).map(x=>x.program))].map(x=>`<option>${esc(x)}</option>`).join('');});const now=new Date();$('date').value=`${now.getFullYear()}-${String(now.getMonth()+1).padStart(2,'0')}-${String(now.getDate()).padStart(2,'0')}`;}catch(e){$('message').textContent=e.message;}}
$('load').onclick=async()=>{let cohort=$('cohort').value,program=$('program').value,subject_id=$('subject').value,date=$('date').value;if(!cohort||!program||!subject_id||!date){$('message').textContent='Please select all four session details.';return;}try{let r=await fetch('/api/attendance?'+new URLSearchParams({cohort,program,subject_id,date})),d=await r.json();if(!r.ok)throw Error(d.error);roster=d.map(x=>({...x,status:x.attendance_record_id?(Number(x.attended_sessions)>0?'present':'absent'):''}));$('registerPanel').hidden=false;$('registerSubtitle').textContent=`${cohort} · ${program} · ${date}`;$('message').textContent=`Loaded ${roster.length} active students. Existing marks are editable.`;draw();}catch(e){$('message').textContent=e.message;}};
$('rows').addEventListener('change',e=>{if(e.target.matches('input[type=radio]')){let id=e.target.name,x=roster.find(s=>s.student_id===id);if(x)x.status=e.target.value;count();}});
$('search').oninput=draw;$('allPresent').onclick=()=>{roster.forEach(x=>x.status='present');draw();};$('allAbsent').onclick=()=>{roster.forEach(x=>x.status='absent');draw();};
$('save').onclick=async()=>{if(!roster.length)return;if(roster.some(x=>!x.status)){ $('message').textContent='Mark every student Present or Absent before saving.';return;}$('save').disabled=true;try{let r=await fetch('/api/attendance',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({date:$('date').value,cohort:$('cohort').value,program:$('program').value,subject_id:$('subject').value,records:roster.map(x=>({student_id:x.student_id,status:x.status}))})}),d=await r.json();if(!r.ok)throw Error(d.error);$('message').textContent=d.message+' Dashboard indicators recalculate when you return.';$('message').className='form-message success';$('load').click();}catch(e){$('message').textContent=e.message;$('message').className='form-message error';}finally{$('save').disabled=false;}};
init();

// Calendar overview: each day summarizes Present/Absent counts for the selected class and subject.
let calendarCursor=new Date();
const monthKey=d=>({year:d.getFullYear(),month:d.getMonth()+1});
async function loadAttendanceCalendar(){
 const cohort=$('cohort').value,program=$('program').value,subject_id=$('subject').value;
 const title=$('calendarTitle');
 title.textContent=calendarCursor.toLocaleDateString(undefined,{month:'long',year:'numeric'});
 if(!cohort||!program||!subject_id){$('attendanceCalendar').innerHTML='<p class="muted">Select cohort, program and subject to view recorded attendance.</p>';return;}
 const {year,month}=monthKey(calendarCursor);
 try{
  const r=await fetch('/api/attendance/calendar?'+new URLSearchParams({cohort,program,subject_id,year,month}));
  const data=await r.json();if(!r.ok)throw Error(data.error||'Calendar could not be loaded');
  const first=new Date(year,month-1,1),offset=(first.getDay()+6)%7,days=new Date(year,month,0).getDate();
  const byDay=Object.fromEntries(data.map(x=>[Number(x.attendance_date.slice(-2)),x]));
  const heads=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map(x=>`<div class="calendar-weekday">${x}</div>`).join('');
  let cells='';for(let i=0;i<offset;i++)cells+='<button class="calendar-day" disabled aria-hidden="true"></button>';
  for(let day=1;day<=days;day++){const x=byDay[day],date=`${year}-${String(month).padStart(2,'0')}-${String(day).padStart(2,'0')}`;cells+=x?`<button class="calendar-day has-records" type="button" data-date="${date}" title="${x.present_count} present, ${x.absent_count} absent"><span class="day-number">${day}</span><span class="day-stats"><span style="color:#218052">P: ${x.present_count}</span><br><span style="color:#c24141">A: ${x.absent_count}</span></span></button>`:`<button class="calendar-day" type="button" data-date="${date}" title="No saved register"><span class="day-number">${day}</span><span class="day-stats">No register</span></button>`;}
  $('attendanceCalendar').innerHTML=heads+cells;
 }catch(e){$('attendanceCalendar').innerHTML=`<p class="form-message error">${esc(e.message)}</p>`;}
}
$('attendanceCalendar').addEventListener('click',e=>{const b=e.target.closest('[data-date]');if(!b)return;$('date').value=b.dataset.date;$('load').click();});
$('prevMonth').onclick=()=>{calendarCursor=new Date(calendarCursor.getFullYear(),calendarCursor.getMonth()-1,1);loadAttendanceCalendar();};
$('nextMonth').onclick=()=>{calendarCursor=new Date(calendarCursor.getFullYear(),calendarCursor.getMonth()+1,1);loadAttendanceCalendar();};
['cohort','program','subject'].forEach(id=>$(id).addEventListener('change',loadAttendanceCalendar));
