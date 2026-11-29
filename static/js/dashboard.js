const charts = {};
const $ = (id) => document.getElementById(id);
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (ch) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));

async function api(url, options = {}) {
  const response = await fetch(url, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data;
}

function chartOptions(percent = false, legend = false) {
  return {
    responsive: true,
    maintainAspectRatio: false,
    interaction: { intersect: false, mode: 'index' },
    layout: { padding: { top: 8, right: 8, bottom: 2, left: 2 } },
    animation: { duration: 650, easing: 'easeOutQuart' },
    plugins: {
      legend: { display: legend, position: 'bottom', labels: { usePointStyle: true, boxWidth: 8, padding: 16, color: '#64748b', font: { family: 'DM Sans', size: 11 } } },
      tooltip: { backgroundColor: '#14243a', padding: 11, cornerRadius: 8, titleFont: { family: 'DM Sans' }, bodyFont: { family: 'DM Sans' } }
    },
    scales: {
      x: { grid: { display: false }, ticks: { color: '#8491a5', maxRotation: 0, autoSkip: true, font: { family: 'DM Sans', size: 10, weight: '600' } }, border: { display: false } },
      y: { beginAtZero: true, max: percent ? 100 : undefined, grid: { color: '#edf1f7', drawTicks: false }, ticks: { color: '#8491a5', padding: 9, font: { family: 'DM Sans', size: 10 }, callback: (v) => percent ? `${v}%` : v }, border: { display: false } }
    }
  };
}

function drawFallbackChart(canvasId, config) {
  const canvas = $(canvasId);
  const area = canvas?.parentElement || document.querySelector(`[data-chart-id="${canvasId}"]`);
  if (!area) return;
  area.dataset.chartId = canvasId;
  if (canvas) canvas.remove();

  const labels = config.data?.labels || [];
  const datasets = config.data?.datasets || [];
  if (!labels.length || !datasets.length) {
    area.innerHTML = '<div class="chart-fallback fallback-empty">No data available for this chart.</div>';
    return;
  }
  const palette = ['#5479e8', '#35a58a', '#efaa56', '#8a77d6'];
  const legend = `<div class="fallback-legend">${datasets.map((d, i) => `<span><i class="fallback-dot" style="background:${d.backgroundColor || d.borderColor || palette[i % palette.length]}"></i>${escapeHtml(d.label || `Series ${i + 1}`)}</span>`).join('')}</div>`;

  if (config.type === 'line') {
    const values = (datasets[0].data || []).map(Number);
    const max = Math.max(100, ...values, 1);
    const width = 620, height = 220, left = 34, right = 12, top = 12, bottom = 32;
    const xStep = values.length > 1 ? (width - left - right) / (values.length - 1) : 0;
    const points = values.map((value, i) => {
      const x = left + i * xStep;
      const y = height - bottom - (Math.max(0, value) / max) * (height - top - bottom);
      return `${x},${y}`;
    }).join(' ');
    const grid = [0, 25, 50, 75, 100].map(v => {
      const y = height - bottom - (v / max) * (height - top - bottom);
      return `<line x1="${left}" y1="${y}" x2="${width-right}" y2="${y}" stroke="#edf1f7"/><text x="2" y="${y+3}">${v}%</text>`;
    }).join('');
    const color = datasets[0].borderColor || palette[0];
    area.innerHTML = `${legend}<svg class="fallback-line" viewBox="0 0 ${width} ${height}" preserveAspectRatio="none">${grid}<polyline points="${points}" fill="none" stroke="${color}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>${values.map((v,i) => { const x=left+i*xStep; const y=height-bottom-(Math.max(0,v)/max)*(height-top-bottom); return `<circle cx="${x}" cy="${y}" r="3.5" fill="${color}"/>`; }).join('')}</svg>`;
    return;
  }

  if (config.type === 'doughnut') {
    const total = datasets[0].data.reduce((sum, value) => sum + (Number(value) || 0), 0) || 1;
    const rows = labels.map((label, i) => {
      const value = Number(datasets[0].data[i]) || 0;
      const color = datasets[0].backgroundColor?.[i] || palette[i % palette.length];
      return `<div class="fallback-bar-row"><span class="fallback-row-label">${escapeHtml(label)}</span><div><div class="fallback-track"><div class="fallback-fill" style="width:${value/total*100}%;background:${color}"></div></div><small>${value.toLocaleString()} (${(value/total*100).toFixed(1)}%)</small></div></div>`;
    }).join('');
    area.innerHTML = `<div class="chart-fallback">${rows}</div>`;
    return;
  }

  const allValues = datasets.flatMap(d => d.data || []).map(Number).filter(Number.isFinite);
  const max = Math.max(Number(config.options?.scales?.y?.max) || 0, ...allValues, 1);
  const rows = labels.map((label, rowIndex) => {
    const bars = datasets.map((dataset, seriesIndex) => {
      const value = Number(dataset.data?.[rowIndex]) || 0;
      const color = Array.isArray(dataset.backgroundColor) ? dataset.backgroundColor[rowIndex] : (dataset.backgroundColor || palette[seriesIndex % palette.length]);
      return `<div class="fallback-track" title="${escapeHtml(dataset.label || '')}: ${value}"><div class="fallback-fill" style="width:${Math.max(0,Math.min(100,value/max*100))}%;background:${color}"></div></div>`;
    }).join('');
    return `<div class="fallback-bar-row"><span class="fallback-row-label">${escapeHtml(label)}</span><div class="fallback-bars">${bars}</div></div>`;
  }).join('');
  area.innerHTML = `<div class="chart-fallback">${legend}${rows}</div>`;
}

function replaceChart(key, canvasId, config) {
  if (charts[key]) charts[key].destroy();
  const canvas = $(canvasId);
  if (typeof window.Chart === 'undefined') {
    drawFallbackChart(canvasId, config);
    return;
  }
  if (canvas) charts[key] = new window.Chart(canvas, config);
}

async function loadDashboard() {
  const [summary, subjects, trend, distribution, activity, cohort, review] = await Promise.all([
    api('/api/summary'), api('/api/subjects'), api('/api/attendance-trend'), api('/api/score-distribution'),
    api('/api/activity-summary'), api('/api/cohort-summary'), api('/api/review')
  ]);
  $('totalStudents').textContent = summary.total_students;
  $('studentCaption').textContent = `${summary.students} active · ${summary.total_students - summary.students} other status`;
  $('averageScore').textContent = `${summary.average_score}%`;
  $('attendanceRate').textContent = `${summary.attendance_rate}%`;
  $('passRate').textContent = `${summary.pass_rate}%`;
  $('reviewCount').textContent = summary.review_count;
  $('reviewBadge').textContent = `${summary.review_count} to review`;

  replaceChart('subject', 'subjectChart', {
    type: 'bar', data: { labels: subjects.map(x => x.subject_name), datasets: [
      { label: 'Average score', data: subjects.map(x => x.avg_score), backgroundColor: '#5b73f6', borderRadius: 8, borderSkipped: false, maxBarThickness: 36 },
      { label: 'Pass rate', data: subjects.map(x => x.pass_rate), backgroundColor: '#25aa91', borderRadius: 8, borderSkipped: false, maxBarThickness: 36 }
    ] }, options: chartOptions(true, true)
  });
  replaceChart('attendance', 'attendanceChart', {
    type: 'line', data: { labels: trend.map(x => x.week || 'Unlabelled'), datasets: [{ label: 'Attendance rate', data: trend.map(x => x.attendance_rate), borderColor: '#5479e8', backgroundColor: 'rgba(84,121,232,.12)', fill: true, tension: .34, pointRadius: 3, pointHoverRadius: 5, borderWidth: 2.5 }] },
    options: { ...chartOptions(true, false), elements: { line: { capBezierPoints: true } } }
  });
  replaceChart('scores', 'scoreChart', {
    type: 'bar', data: { labels: distribution.map(x => x.band), datasets: [{ label: 'Assessment records', data: distribution.map(x => x.records), backgroundColor: ['#dbe3ff','#c8d4ff','#b4c5ff','#a0b5ff','#8ca5fb','#7994f2','#7188e4','#668bd4','#4faeaa','#2ca78d'], borderRadius: 6, borderSkipped: false, maxBarThickness: 30 }] },
    options: { ...chartOptions(false, false), scales: { ...chartOptions(false).scales, x: { ...chartOptions(false).scales.x, ticks: { ...chartOptions(false).scales.x.ticks, maxRotation: 0 } } } }
  });
  replaceChart('engagement', 'engagementChart', {
    type: 'doughnut', data: { labels: ['Resources viewed', 'Assignments submitted', 'Discussion posts'], datasets: [{ data: [activity.resources_viewed, activity.assignments_submitted, activity.discussion_posts], backgroundColor: ['#5479e8','#35a58a','#efaa56'], borderColor: '#fff', borderWidth: 4, hoverOffset: 6 }] },
    options: { responsive: true, maintainAspectRatio: false, cutout: '68%', plugins: { legend: { display: true, position: 'bottom', labels: { usePointStyle: true, padding: 14, boxWidth: 8, color: '#64748b', font: { family: 'DM Sans', size: 10 } } } } }
  });
  replaceChart('cohort', 'cohortChart', {
    type: 'bar', data: { labels: cohort.map(x => x.cohort), datasets: [{ label: 'Average score', data: cohort.map(x => x.average_score), backgroundColor: '#8b7ae5', borderRadius: 8, borderSkipped: false, maxBarThickness: 38 }] },
    options: { ...chartOptions(true, false), indexAxis: 'y' }
  });

  $('reviewRows').innerHTML = review.length ? review.map(x => `<tr>
    <td><a class="student-link" href="/student/${encodeURIComponent(x.student_id)}">${escapeHtml(x.student_id)}</a>${x.student_name ? `<small class="sub-cell">${escapeHtml(x.student_name)}</small>` : ''}</td>
    <td>${escapeHtml(x.cohort || '—')}</td><td>${escapeHtml(x.program || '—')}</td>
    <td>${x.avg_score == null ? '—' : `${Number(x.avg_score).toFixed(1)}%`}</td>
    <td>${x.attendance == null ? '—' : `${Number(x.attendance).toFixed(1)}%`}</td>
    <td><span class="reason-text">${escapeHtml(x.review_reasons)}</span></td></tr>`).join('') : '<tr><td colspan="6" class="table-empty">No review prompts from the available data.</td></tr>';
}

let studentsCache = [];
function renderStudents() {
  const query = $('studentSearch').value.trim().toLowerCase();
  const rows = studentsCache.filter(s => [s.student_id, s.student_name, s.cohort, s.program, s.enrollment_status].some(v => String(v || '').toLowerCase().includes(query)));
  $('recordCount').textContent = `${rows.length} of ${studentsCache.length} students`;
  $('studentRows').innerHTML = rows.length ? rows.map(s => `<tr>
    <td><a class="student-link" href="/student/${encodeURIComponent(s.student_id)}">${escapeHtml(s.student_id)}</a></td>
    <td>${escapeHtml(s.student_name || '—')}</td><td>${escapeHtml(s.cohort)}</td><td>${escapeHtml(s.program)}</td>
    <td><span class="status-chip ${String(s.enrollment_status).toLowerCase().replace(/\s+/g, '-')}">${escapeHtml(s.enrollment_status)}</span></td>
    <td class="action-cell"><button class="text-action" data-action="edit" data-id="${escapeHtml(s.student_id)}">Edit</button><button class="text-action danger" data-action="delete" data-id="${escapeHtml(s.student_id)}">Delete</button></td>
  </tr>`).join('') : '<tr><td colspan="6" class="table-empty">No student records match this search.</td></tr>';
}

async function loadStudents() {
  studentsCache = await api('/api/students');
  renderStudents();
}

function openStudentDialog(student = null) {
  $('studentForm').reset();
  $('editMode').value = student ? 'edit' : 'create';
  $('dialogTitle').textContent = student ? `Edit ${student.student_id}` : 'Add student';
  $('dialogEyebrow').textContent = student ? 'UPDATE PROFILE' : 'NEW PROFILE';
  $('studentId').value = student?.student_id || '';
  $('studentId').readOnly = Boolean(student);
  $('studentName').value = student?.student_name || '';
  $('studentCohort').value = student?.cohort || '';
  $('studentProgram').value = student?.program || '';
  $('studentStatus').value = student?.enrollment_status || 'Active';
  $('studentDialog').showModal();
}
function closeStudentDialog() { $('studentDialog').close(); }

$('addStudentBtn').addEventListener('click', () => openStudentDialog());
$('closeDialog').addEventListener('click', closeStudentDialog);
$('cancelDialog').addEventListener('click', closeStudentDialog);
$('studentSearch').addEventListener('input', renderStudents);
$('studentRows').addEventListener('click', async (event) => {
  const button = event.target.closest('button[data-action]');
  if (!button) return;
  const student = studentsCache.find(x => x.student_id === button.dataset.id);
  if (!student) return;
  if (button.dataset.action === 'edit') return openStudentDialog(student);
  if (button.dataset.action === 'delete') {
    if (!confirm(`Delete ${student.student_id}? If academic records are linked, the API will block deletion to preserve history.`)) return;
    try {
      const result = await api(`/api/students/${encodeURIComponent(student.student_id)}`, { method: 'DELETE' });
      $('crudMessage').textContent = result.message;
      await Promise.all([loadStudents(), loadDashboard()]);
    } catch (error) { $('crudMessage').textContent = error.message; }
  }
});

$('studentForm').addEventListener('submit', async (event) => {
  event.preventDefault();
  const isEdit = $('editMode').value === 'edit';
  const id = $('studentId').value.trim().toUpperCase();
  const payload = {
    student_id: id, student_name: $('studentName').value.trim(), cohort: $('studentCohort').value.trim(),
    program: $('studentProgram').value.trim(), enrollment_status: $('studentStatus').value
  };
  $('saveStudentBtn').disabled = true;
  try {
    const result = await api(isEdit ? `/api/students/${encodeURIComponent(id)}` : '/api/students', {
      method: isEdit ? 'PUT' : 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload)
    });
    $('crudMessage').textContent = result.message;
    closeStudentDialog();
    await Promise.all([loadStudents(), loadDashboard()]);
  } catch (error) {
    $('crudMessage').textContent = error.message;
  } finally { $('saveStudentBtn').disabled = false; }
});

(async function startDashboard() {
  try {
    await Promise.all([loadDashboard(), loadStudents()]);
  } catch (error) {
    $('crudMessage').textContent = `Dashboard could not load: ${error.message}`;
    console.error(error);
  }
})();


// Keep the workspace navigation in sync with the section currently in view.
(function activateSectionNavigation() {
  const links = [...document.querySelectorAll('.side-link[href^=\"#\"]')];
  const targets = links.map(link => document.querySelector(link.getAttribute('href'))).filter(Boolean);
  if (!('IntersectionObserver' in window) || !targets.length) return;
  const observer = new IntersectionObserver(entries => {
    entries.forEach(entry => {
      if (!entry.isIntersecting) return;
      links.forEach(link => link.classList.toggle('active', link.getAttribute('href') === `#${entry.target.id}`));
    });
  }, { rootMargin: '-18% 0px -65% 0px', threshold: 0 });
  targets.forEach(target => observer.observe(target));
})();
