'use strict';

const charts = {};
const $ = (id) => document.getElementById(id);

/* ------------------------------------------------------------------
   BASIC HELPERS
------------------------------------------------------------------ */

const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (ch) => ({
  '&': '&amp;',
  '<': '&lt;',
  '>': '&gt;',
  '"': '&quot;',
  "'": '&#39;'
}[ch]));

function setText(id, value) {
  const element = $(id);
  if (element) {
    element.textContent = value;
  }
}

function setCrudMessage(message) {
  const element = $('crudMessage');
  if (element) {
    element.textContent = message;
  }
}

function on(id, eventName, handler) {
  const element = $(id);
  if (element) {
    element.addEventListener(eventName, handler);
  }
}

function asArray(value) {
  return Array.isArray(value) ? value : [];
}

function numericValue(value, fallback = 0) {
  if (
    value === null ||
    value === undefined ||
    value === ''
  ) {
    return fallback;
  }

  const number = Number(value);

  return Number.isFinite(number)
    ? number
    : fallback;
}

function displayNumber(value, suffix = '') {
  if (
    value === null ||
    value === undefined ||
    value === ''
  ) {
    return '—';
  }

  const number = Number(value);

  return Number.isFinite(number)
    ? `${number}${suffix}`
    : '—';
}

/* ------------------------------------------------------------------
   API
------------------------------------------------------------------ */

async function api(url, options = {}) {
  let response;

  try {
    response = await fetch(url, options);
  } catch (error) {
    throw new Error(
      `Network error while requesting ${url}: ${error.message}`
    );
  }

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new Error(
      data.error || `Request failed (${response.status})`
    );
  }

  return data;
}

/* ------------------------------------------------------------------
   STANDARD CHART OPTIONS
------------------------------------------------------------------ */

function chartOptions(percent = false, legend = false) {
  return {
    responsive: true,
    maintainAspectRatio: false,

    interaction: {
      intersect: false,
      mode: 'index'
    },

    layout: {
      padding: {
        top: 8,
        right: 8,
        bottom: 2,
        left: 2
      }
    },

    animation: {
      duration: 650,
      easing: 'easeOutQuart'
    },

    plugins: {
      legend: {
        display: legend,
        position: 'bottom',

        labels: {
          usePointStyle: true,
          boxWidth: 8,
          padding: 16,
          color: '#64748b',

          font: {
            family: 'DM Sans',
            size: 11
          }
        }
      },

      tooltip: {
        backgroundColor: '#14243a',
        padding: 11,
        cornerRadius: 8,

        titleFont: {
          family: 'DM Sans'
        },

        bodyFont: {
          family: 'DM Sans'
        }
      }
    },

    scales: {
      x: {
        grid: {
          display: false
        },

        ticks: {
          color: '#8491a5',
          maxRotation: 0,
          autoSkip: true,

          font: {
            family: 'DM Sans',
            size: 10,
            weight: '600'
          }
        },

        border: {
          display: false
        }
      },

      y: {
        beginAtZero: true,
        max: percent ? 100 : undefined,

        grid: {
          color: '#edf1f7',
          drawTicks: false
        },

        ticks: {
          color: '#8491a5',
          padding: 9,

          font: {
            family: 'DM Sans',
            size: 10
          },

          callback: (value) => (
            percent ? `${value}%` : value
          )
        },

        border: {
          display: false
        }
      }
    }
  };
}

/* ------------------------------------------------------------------
   FALLBACK CHART
------------------------------------------------------------------ */

function drawFallbackChart(canvasId, config) {
  const canvas = $(canvasId);

  const area =
    canvas?.parentElement ||
    document.querySelector(
      `[data-chart-id="${canvasId}"]`
    );

  if (!area) {
    return;
  }

  area.dataset.chartId = canvasId;

  if (canvas) {
    canvas.remove();
  }

  const labels = asArray(
    config.data?.labels
  );

  const datasets = asArray(
    config.data?.datasets
  );

  if (
    !labels.length ||
    !datasets.length ||
    datasets.every(
      (dataset) => !asArray(dataset.data).length
    )
  ) {
    area.innerHTML =
      '<div class="chart-fallback fallback-empty">' +
      'No data available for this chart.' +
      '</div>';

    return;
  }

  const palette = [
    '#5479e8',
    '#35a58a',
    '#efaa56',
    '#8a77d6'
  ];

  const legend = `
    <div class="fallback-legend">
      ${datasets.map((dataset, index) => {
        const color =
          dataset.backgroundColor ||
          dataset.borderColor ||
          palette[index % palette.length];

        return `
          <span>
            <i
              class="fallback-dot"
              style="background:${color}"
            ></i>
            ${escapeHtml(
              dataset.label || `Series ${index + 1}`
            )}
          </span>
        `;
      }).join('')}
    </div>
  `;

  /* ---------------- LINE ---------------- */

  if (config.type === 'line') {
    const values = asArray(
      datasets[0].data
    ).map((value) => numericValue(value));

    if (!values.length) {
      area.innerHTML =
        '<div class="chart-fallback fallback-empty">' +
        'No data available for this chart.' +
        '</div>';

      return;
    }

    const max = Math.max(
      100,
      ...values,
      1
    );

    const width = 620;
    const height = 220;
    const left = 34;
    const right = 12;
    const top = 12;
    const bottom = 32;

    const xStep =
      values.length > 1
        ? (width - left - right) /
          (values.length - 1)
        : 0;

    const points = values.map(
      (value, index) => {
        const x =
          left +
          index * xStep;

        const y =
          height -
          bottom -
          (
            Math.max(0, value) /
            max
          ) *
          (height - top - bottom);

        return `${x},${y}`;
      }
    ).join(' ');

    const grid = [
      0,
      25,
      50,
      75,
      100
    ].map((value) => {
      const y =
        height -
        bottom -
        (value / max) *
        (height - top - bottom);

      return `
        <line
          x1="${left}"
          y1="${y}"
          x2="${width - right}"
          y2="${y}"
          stroke="#edf1f7"
        />

        <text
          x="2"
          y="${y + 3}"
        >
          ${value}%
        </text>
      `;
    }).join('');

    const color =
      datasets[0].borderColor ||
      palette[0];

    const circles = values.map(
      (value, index) => {
        const x =
          left +
          index * xStep;

        const y =
          height -
          bottom -
          (
            Math.max(0, value) /
            max
          ) *
          (height - top - bottom);

        return `
          <circle
            cx="${x}"
            cy="${y}"
            r="3.5"
            fill="${color}"
          />
        `;
      }
    ).join('');

    area.innerHTML = `
      ${legend}

      <svg
        class="fallback-line"
        viewBox="0 0 ${width} ${height}"
        preserveAspectRatio="none"
      >
        ${grid}

        <polyline
          points="${points}"
          fill="none"
          stroke="${color}"
          stroke-width="3"
          stroke-linecap="round"
          stroke-linejoin="round"
        />

        ${circles}
      </svg>
    `;

    return;
  }

  /* ---------------- DOUGHNUT ---------------- */

  if (config.type === 'doughnut') {
    const values = asArray(
      datasets[0].data
    );

    const total =
      values.reduce(
        (sum, value) =>
          sum + numericValue(value),
        0
      ) || 1;

    const rows = labels.map(
      (label, index) => {
        const value =
          numericValue(
            values[index]
          );

        const color =
          datasets[0]
            .backgroundColor?.[index] ||
          palette[
            index % palette.length
          ];

        const percentage =
          value / total * 100;

        return `
          <div class="fallback-bar-row">
            <span class="fallback-row-label">
              ${escapeHtml(label)}
            </span>

            <div>
              <div class="fallback-track">
                <div
                  class="fallback-fill"
                  style="
                    width:${percentage}%;
                    background:${color}
                  "
                ></div>
              </div>

              <small>
                ${value.toLocaleString()}
                (${percentage.toFixed(1)}%)
              </small>
            </div>
          </div>
        `;
      }
    ).join('');

    area.innerHTML = `
      <div class="chart-fallback">
        ${rows}
      </div>
    `;

    return;
  }

  /* ---------------- BAR ---------------- */

  const allValues = datasets
    .flatMap(
      (dataset) =>
        asArray(dataset.data)
    )
    .map(Number)
    .filter(Number.isFinite);

  const max = Math.max(
    Number(
      config.options?.scales?.y?.max
    ) || 0,
    ...allValues,
    1
  );

  const rows = labels.map(
    (label, rowIndex) => {
      const bars = datasets.map(
        (dataset, seriesIndex) => {
          const value =
            numericValue(
              dataset.data?.[rowIndex]
            );

          const color =
            Array.isArray(
              dataset.backgroundColor
            )
              ? (
                  dataset.backgroundColor[
                    rowIndex
                  ] ||
                  palette[
                    seriesIndex %
                    palette.length
                  ]
                )
              : (
                  dataset.backgroundColor ||
                  palette[
                    seriesIndex %
                    palette.length
                  ]
                );

          const barWidth =
            Math.max(
              0,
              Math.min(
                100,
                value / max * 100
              )
            );

          return `
            <div
              class="fallback-track"
              title="${escapeHtml(
                dataset.label || ''
              )}: ${value}"
            >
              <div
                class="fallback-fill"
                style="
                  width:${barWidth}%;
                  background:${color}
                "
              ></div>
            </div>
          `;
        }
      ).join('');

      return `
        <div class="fallback-bar-row">
          <span class="fallback-row-label">
            ${escapeHtml(label)}
          </span>

          <div class="fallback-bars">
            ${bars}
          </div>
        </div>
      `;
    }
  ).join('');

  area.innerHTML = `
    <div class="chart-fallback">
      ${legend}
      ${rows}
    </div>
  `;
}

/* ------------------------------------------------------------------
   CHART CREATION
------------------------------------------------------------------ */

function replaceChart(
  key,
  canvasId,
  config
) {
  if (charts[key]) {
    charts[key].destroy();
    delete charts[key];
  }

  const canvas = $(canvasId);

  if (
    typeof window.Chart === 'undefined' ||
    !canvas
  ) {
    drawFallbackChart(
      canvasId,
      config
    );

    return;
  }

  try {
    charts[key] =
      new window.Chart(
        canvas,
        config
      );
  } catch (error) {
    console.error(
      `Could not render chart "${key}".`,
      error
    );

    drawFallbackChart(
      canvasId,
      config
    );
  }
}

/* ------------------------------------------------------------------
   REVIEW TABLE
------------------------------------------------------------------ */

function renderReviewRows(
  review,
  reviewAvailable
) {
  const reviewRows =
    $('reviewRows');

  if (!reviewRows) {
    return;
  }

  if (!reviewAvailable) {
    reviewRows.innerHTML = `
      <tr>
        <td
          colspan="6"
          class="table-empty"
        >
          Review prompts could not be loaded.
          Other dashboard sections are still available.
        </td>
      </tr>
    `;

    return;
  }

  reviewRows.innerHTML =
    review.length
      ? review.map(
          (item) => `
            <tr>
              <td>
                <a
                  class="student-link"
                  href="/student/${encodeURIComponent(
                    item.student_id
                  )}"
                >
                  ${escapeHtml(
                    item.student_id
                  )}
                </a>

                <small class="sub-cell">
                  ${escapeHtml(
                    item.student_name ||
                    'Name not provided'
                  )}
                </small>
              </td>

              <td>
                ${escapeHtml(
                  item.cohort || '—'
                )}
              </td>

              <td>
                ${escapeHtml(
                  item.program || '—'
                )}
              </td>

              <td>
                ${
                  item.avg_score == null
                    ? '—'
                    : `${Number(
                        item.avg_score
                      ).toFixed(1)}%`
                }
              </td>

              <td>
                ${
                  item.attendance == null
                    ? '—'
                    : `${Number(
                        item.attendance
                      ).toFixed(1)}%`
                }
              </td>

              <td>
                <span class="reason-text">
                  ${escapeHtml(
                    item.review_reasons
                  )}
                </span>
              </td>
            </tr>
          `
        ).join('')

      : `
        <tr>
          <td
            colspan="6"
            class="table-empty"
          >
            No review prompts from the available data.
          </td>
        </tr>
      `;
}

/* ------------------------------------------------------------------
   COHORT INFORMATION DISPLAY
------------------------------------------------------------------ */

function getCohortInfoElement() {
  let info = $('cohortChartInfo');

  if (info) {
    return info;
  }

  const canvas =
    $('cohortChart');

  if (
    !canvas ||
    !canvas.parentElement
  ) {
    return null;
  }

  info =
    document.createElement('div');

  info.id =
    'cohortChartInfo';

  info.setAttribute(
    'aria-live',
    'polite'
  );

  info.style.cssText = `
    margin-top: 12px;
    padding: 10px 14px;
    border-radius: 10px;
    background: #f4f6fc;
    color: #334155;
    font-family: DM Sans, sans-serif;
    font-size: 12px;
    line-height: 1.6;
    min-height: 20px;
    transition:
      background-color 0.2s ease,
      opacity 0.2s ease;
  `;

  canvas.parentElement.insertAdjacentElement(
    'afterend',
    info
  );

  return info;
}

/* ------------------------------------------------------------------
   DASHBOARD
------------------------------------------------------------------ */

async function loadDashboard() {
  const payload =
    await api('/api/dashboard');

  if (
    !payload ||
    typeof payload !== 'object'
  ) {
    throw new Error(
      'The dashboard API returned an invalid response.'
    );
  }

  const summary =
    payload.summary || null;

  const subjects =
    asArray(payload.subjects);

  const trend =
    asArray(
      payload.attendance_trend
    );

  const distribution =
    asArray(
      payload.score_distribution
    );

  const activity =
    payload.activity_summary || null;

  const cohort =
    asArray(
      payload.cohort_summary
    );

  const review =
    asArray(
      payload.review
    );

  if (!summary) {
    throw new Error(
      'Dashboard summary is missing from the API response.'
    );
  }

  /* ================================================================
     KPI CARDS
  ================================================================ */

  const active =
    numericValue(
      summary.students,
      NaN
    );

  const total =
    numericValue(
      summary.total_students,
      NaN
    );

  setText(
    'totalStudents',
    Number.isFinite(total)
      ? total.toLocaleString()
      : '—'
  );

  setText(
    'studentCaption',

    Number.isFinite(active) &&
    Number.isFinite(total)

      ? `${active} active · ${Math.max(
          0,
          total - active
        )} other status`

      : 'Student status unavailable'
  );

  setText(
    'averageScore',
    displayNumber(
      summary.average_score,
      '%'
    )
  );

  setText(
    'attendanceRate',
    displayNumber(
      summary.attendance_rate,
      '%'
    )
  );

  setText(
    'passRate',
    displayNumber(
      summary.pass_rate,
      '%'
    )
  );

  setText(
    'reviewCount',
    displayNumber(
      summary.review_count
    )
  );

  setText(
    'reviewBadge',

    summary.review_count === null ||
    summary.review_count === undefined

      ? 'Review count unavailable'

      : `${summary.review_count} to review`
  );

  /* ================================================================
     SUBJECT PERFORMANCE
  ================================================================ */

  replaceChart(
    'subject',
    'subjectChart',
    {
      type: 'bar',

      data: {
        labels:
          subjects.map(
            (item) =>
              item.subject_name ||
              item.subject_id ||
              'Unnamed subject'
          ),

        datasets: [
          {
            label:
              'Average score',

            data:
              subjects.map(
                (item) =>
                  numericValue(
                    item.avg_score
                  )
              ),

            backgroundColor:
              '#5b73f6',

            borderRadius:
              8,

            borderSkipped:
              false,

            maxBarThickness:
              36
          },

          {
            label:
              'Pass rate',

            data:
              subjects.map(
                (item) =>
                  numericValue(
                    item.pass_rate
                  )
              ),

            backgroundColor:
              '#25aa91',

            borderRadius:
              8,

            borderSkipped:
              false,

            maxBarThickness:
              36
          }
        ]
      },

      options:
        chartOptions(
          true,
          true
        )
    }
  );

  /* ================================================================
     ATTENDANCE TREND
  ================================================================ */

  replaceChart(
    'attendance',
    'attendanceChart',
    {
      type: 'line',

      data: {
        labels:
          trend.map(
            (item) =>
              item.week ||
              'Unlabelled'
          ),

        datasets: [
          {
            label:
              'Attendance rate',

            data:
              trend.map(
                (item) =>
                  numericValue(
                    item.attendance_rate
                  )
              ),

            borderColor:
              '#5479e8',

            backgroundColor:
              'rgba(84,121,232,.12)',

            fill:
              true,

            tension:
              0.34,

            pointRadius:
              3,

            pointHoverRadius:
              5,

            borderWidth:
              2.5
          }
        ]
      },

      options: {
        ...chartOptions(
          true,
          false
        ),

        elements: {
          line: {
            capBezierPoints:
              true
          }
        }
      }
    }
  );

  /* ================================================================
     SCORE DISTRIBUTION
  ================================================================ */

  const scoreOptions =
    chartOptions(
      false,
      false
    );

  replaceChart(
    'scores',
    'scoreChart',
    {
      type: 'bar',

      data: {
        labels:
          distribution.map(
            (item) =>
              item.band ||
              'Unlabelled'
          ),

        datasets: [
          {
            label:
              'Assessment records',

            data:
              distribution.map(
                (item) =>
                  numericValue(
                    item.records
                  )
              ),

            backgroundColor: [
              '#dbe3ff',
              '#c8d4ff',
              '#b4c5ff',
              '#a0b5ff',
              '#8ca5fb',
              '#7994f2',
              '#7188e4',
              '#668bd4',
              '#4faeaa',
              '#2ca78d'
            ],

            borderRadius:
              6,

            borderSkipped:
              false,

            maxBarThickness:
              30
          }
        ]
      },

      options: {
        ...scoreOptions,

        scales: {
          ...scoreOptions.scales,

          x: {
            ...scoreOptions.scales.x,

            ticks: {
              ...scoreOptions.scales.x.ticks,
              maxRotation:
                0
            }
          }
        }
      }
    }
  );

  /* ================================================================
     LEARNING ENGAGEMENT
  ================================================================ */

  replaceChart(
    'engagement',
    'engagementChart',
    {
      type:
        'doughnut',

      data: {
        labels: [
          'Resources viewed',
          'Assignments submitted',
          'Discussion posts'
        ],

        datasets: [
          {
            data:
              activity
                ? [
                    numericValue(
                      activity.resources_viewed
                    ),

                    numericValue(
                      activity.assignments_submitted
                    ),

                    numericValue(
                      activity.discussion_posts
                    )
                  ]
                : [],

            backgroundColor: [
              '#5479e8',
              '#35a58a',
              '#efaa56'
            ],

            borderColor:
              '#ffffff',

            borderWidth:
              4,

            hoverOffset:
              6
          }
        ]
      },

      options: {
        responsive:
          true,

        maintainAspectRatio:
          false,

        cutout:
          '68%',

        plugins: {
          legend: {
            display:
              true,

            position:
              'bottom',

            labels: {
              usePointStyle:
                true,

              padding:
                14,

              boxWidth:
                8,

              color:
                '#64748b',

              font: {
                family:
                  'DM Sans',

                size:
                  10
              }
            }
          }
        }
      }
    }
  );

  /* ================================================================
     INTERACTIVE COHORT COMPARISON
  ================================================================ */

  const cohortBaseOptions =
    chartOptions(
      false,
      false
    );

  let hoveredCohortIndex =
    -1;

  let selectedCohortIndex =
    -1;

  const cohortInfo =
    getCohortInfoElement();

  if (cohortInfo) {
    cohortInfo.textContent =
      'Move your pointer over a cohort bar to view its details. Click a bar to keep it selected.';
  }

  function updateCohortInfo(index) {
    const info =
      getCohortInfoElement();

    if (!info) {
      return;
    }

    if (
      index < 0 ||
      index >= cohort.length
    ) {
      info.innerHTML =
        'Move your pointer over a cohort bar to view its details. Click a bar to keep it selected.';

      return;
    }

    const item =
      cohort[index];

    const cohortName =
      item.cohort ||
      'Unknown cohort';

    const score =
      numericValue(
        item.average_score
      );

    const studentCount =
      numericValue(
        item.students
      );

    const selectedText =
      selectedCohortIndex === index
        ? ' · Selected'
        : ' · Click to select';

    info.innerHTML = `
      <strong>
        ${escapeHtml(cohortName)}
      </strong>

      &nbsp; · &nbsp;

      Average score:
      <strong>
        ${score.toFixed(1)}%
      </strong>

      &nbsp; · &nbsp;

      Students:
      <strong>
        ${studentCount}
      </strong>

      ${selectedText}
    `;
  }

  function updateCohortColors(
    chart
  ) {
    chart.data.datasets[0]
      .backgroundColor =
      cohort.map(
        (_, index) => {

          if (
            index ===
              hoveredCohortIndex ||
            index ===
              selectedCohortIndex
          ) {
            return '#5b43f6';
          }

          return '#8b7ae5';
        }
      );

    chart.update(
      'none'
    );
  }

  replaceChart(
    'cohort',
    'cohortChart',
    {
      type:
        'bar',

      data: {
        labels:
          cohort.map(
            (item) =>
              item.cohort ||
              'Unlabelled'
          ),

        datasets: [
          {
            label:
              'Average score',

            data:
              cohort.map(
                (item) =>
                  numericValue(
                    item.average_score
                  )
              ),

            backgroundColor:
              cohort.map(
                () =>
                  '#8b7ae5'
              ),

            borderRadius:
              8,

            borderSkipped:
              false,

            maxBarThickness:
              38,

            hoverBackgroundColor:
              '#5b43f6'
          }
        ]
      },

      options: {
        ...cohortBaseOptions,

        indexAxis:
          'y',

        interaction: {
          mode:
            'nearest',

          intersect:
            true,

          axis:
            'y'
        },

        hover: {
          mode:
            'nearest',

          intersect:
            true
        },

        plugins: {
          ...cohortBaseOptions.plugins,

          tooltip: {
            ...cohortBaseOptions
              .plugins
              .tooltip,

            enabled:
              true,

            mode:
              'nearest',

            intersect:
              true,

            callbacks: {
              title(items) {
                if (!items.length) {
                  return '';
                }

                const item =
                  cohort[
                    items[0].dataIndex
                  ];

                return (
                  `Cohort: ${
                    item?.cohort ||
                    'Unknown'
                  }`
                );
              },

              label(context) {
                const value =
                  numericValue(
                    context.parsed.x
                  );

                return (
                  `Average score: ${
                    value.toFixed(1)
                  }%`
                );
              },

              afterLabel(context) {
                const item =
                  cohort[
                    context.dataIndex
                  ];

                return (
                  `Students: ${
                    numericValue(
                      item?.students
                    )
                  }`
                );
              }
            }
          }
        },

        scales: {
          /* Horizontal numeric axis */

          x: {
            ...cohortBaseOptions
              .scales
              .y,

            type:
              'linear',

            beginAtZero:
              true,

            min:
              0,

            max:
              100,

            ticks: {
              ...cohortBaseOptions
                .scales
                .y
                .ticks,

              stepSize:
                10,

              callback:
                (value) =>
                  `${value}%`
            }
          },

          /* Vertical cohort/category axis */

          y: {
            ...cohortBaseOptions
              .scales
              .x,

            type:
              'category',

            ticks: {
              ...cohortBaseOptions
                .scales
                .x
                .ticks,

              callback:
                (value, index) =>
                  cohort[index]?.cohort ||
                  value
            }
          }
        },

        /* ----------------------------------------------------------
           HOVER EVENT
        ---------------------------------------------------------- */

        onHover(
          event,
          activeElements,
          chart
        ) {
          const nextIndex =
            activeElements.length
              ? activeElements[0].index
              : -1;

          if (
            nextIndex !==
            hoveredCohortIndex
          ) {
            hoveredCohortIndex =
              nextIndex;

            updateCohortColors(
              chart
            );

            updateCohortInfo(
              hoveredCohortIndex >= 0
                ? hoveredCohortIndex
                : selectedCohortIndex
            );
          }

          if (
            event.native &&
            event.native.target
          ) {
            event.native.target.style.cursor =
              activeElements.length
                ? 'pointer'
                : 'default';
          }
        },

        /* ----------------------------------------------------------
           CLICK EVENT
        ---------------------------------------------------------- */

        onClick(
          event,
          activeElements,
          chart
        ) {
          if (
            activeElements.length
          ) {
            const clickedIndex =
              activeElements[0].index;

            selectedCohortIndex =
              selectedCohortIndex ===
                clickedIndex
                ? -1
                : clickedIndex;

          } else {
            selectedCohortIndex =
              -1;
          }

          updateCohortColors(
            chart
          );

          updateCohortInfo(
            hoveredCohortIndex >= 0
              ? hoveredCohortIndex
              : selectedCohortIndex
          );
        }
      }
    }
  );

  renderReviewRows(
    review,
    true
  );

  return {
    errors: []
  };
}

/* ------------------------------------------------------------------
   STUDENTS
------------------------------------------------------------------ */

let studentsCache = [];

function renderStudents() {
  const searchInput =
    $('studentSearch');

  const query =
    searchInput
      ? searchInput.value
          .trim()
          .toLowerCase()
      : '';

  const rows =
    studentsCache.filter(
      (student) =>
        [
          student.student_id,
          student.student_name,
          student.cohort,
          student.program,
          student.enrollment_status
        ].some(
          (value) =>
            String(value || '')
              .toLowerCase()
              .includes(query)
        )
    );

  setText(
    'recordCount',
    `${rows.length} of ${studentsCache.length} students`
  );

  const studentRows =
    $('studentRows');

  if (!studentRows) {
    return;
  }

  studentRows.innerHTML =
    rows.length

      ? rows.map(
          (student) => `
            <tr>
              <td>
                <a
                  class="student-link"
                  href="/student/${encodeURIComponent(
                    student.student_id
                  )}"
                >
                  ${escapeHtml(
                    student.student_id
                  )}
                </a>
              </td>

              <td>
                ${escapeHtml(
                  student.student_name ||
                  'Name not provided'
                )}
              </td>

              <td>
                ${escapeHtml(
                  student.cohort ||
                  '—'
                )}
              </td>

              <td>
                ${escapeHtml(
                  student.program ||
                  '—'
                )}
              </td>

              <td>
                <span
                  class="status-chip ${
                    String(
                      student.enrollment_status ||
                      ''
                    )
                      .toLowerCase()
                      .replace(
                        /\s+/g,
                        '-'
                      )
                      .replace(
                        /[^a-z-]/g,
                        ''
                      )
                  }"
                >
                  ${escapeHtml(
                    student.enrollment_status ||
                    'Unknown'
                  )}
                </span>
              </td>

              <td
                class="action-cell"
              >
                <button
                  class="text-action"
                  data-action="edit"
                  data-id="${escapeHtml(
                    student.student_id
                  )}"
                >
                  Edit
                </button>

                <button
                  class="text-action danger"
                  data-action="delete"
                  data-id="${escapeHtml(
                    student.student_id
                  )}"
                >
                  Delete
                </button>
              </td>
            </tr>
          `
        ).join('')

      : `
          <tr>
            <td
              colspan="6"
              class="table-empty"
            >
              No student records match this search.
            </td>
          </tr>
        `;
}

async function loadStudents() {
  try {
    const students =
      await api(
        '/api/students'
      );

    if (
      !Array.isArray(
        students
      )
    ) {
      throw new Error(
        'The student API returned an unexpected response.'
      );
    }

    studentsCache =
      students;

    renderStudents();

    return true;

  } catch (error) {
    const studentRows =
      $('studentRows');

    if (studentRows) {
      studentRows.innerHTML = `
        <tr>
          <td
            colspan="6"
            class="table-empty"
          >
            Student records could not be loaded.
            Please refresh or try again.
          </td>
        </tr>
      `;
    }

    setText(
      'recordCount',
      'Student records unavailable'
    );

    setCrudMessage(
      `Student records could not load: ${
        error.message
      }`
    );

    throw error;
  }
}

/* ------------------------------------------------------------------
   REFRESH AFTER CRUD
------------------------------------------------------------------ */

async function refreshAfterStudentChange(
  successMessage
) {
  const results =
    await Promise.allSettled([
      loadStudents(),
      loadDashboard()
    ]);

  const failedRefresh =
    results.find(
      (result) =>
        result.status ===
        'rejected'
    );

  if (failedRefresh) {
    const reason =
      failedRefresh.reason;

    const detail =
      reason instanceof Error
        ? reason.message
        : String(
            reason ||
            'Unknown error'
          );

    setCrudMessage(
      `${successMessage} The data was saved, but the page could not fully refresh: ${detail}`
    );

    return;
  }

  setCrudMessage(
    successMessage
  );
}

/* ------------------------------------------------------------------
   STUDENT DIALOG
------------------------------------------------------------------ */

function openStudentDialog(
  student = null
) {
  const form =
    $('studentForm');

  const dialog =
    $('studentDialog');

  if (!form || !dialog) {
    return;
  }

  form.reset();

  const editMode =
    $('editMode');

  if (editMode) {
    editMode.value =
      student
        ? 'edit'
        : 'create';
  }

  setText(
    'dialogTitle',

    student
      ? `Edit ${student.student_id}`
      : 'Add student'
  );

  setText(
    'dialogEyebrow',

    student
      ? 'UPDATE PROFILE'
      : 'NEW PROFILE'
  );

  if ($('studentId')) {
    $('studentId').value =
      student?.student_id || '';

    $('studentId').readOnly =
      Boolean(student);
  }

  if ($('studentName')) {
    $('studentName').value =
      (
        student?.student_name &&
        student.student_name !==
          'Name not provided'
      )
        ? student.student_name
        : '';
  }

  if ($('studentCohort')) {
    $('studentCohort').value =
      student?.cohort || '';
  }

  if ($('studentProgram')) {
    $('studentProgram').value =
      student?.program || '';
  }

  if ($('studentStatus')) {
    $('studentStatus').value =
      student?.enrollment_status ||
      'Active';
  }

  if (
    typeof dialog.showModal ===
    'function'
  ) {
    dialog.showModal();
  }
}

function closeStudentDialog() {
  const dialog =
    $('studentDialog');

  if (
    dialog &&
    dialog.open
  ) {
    dialog.close();
  }
}

/* ------------------------------------------------------------------
   STUDENT EVENT LISTENERS
------------------------------------------------------------------ */

on(
  'addStudentBtn',
  'click',
  () =>
    openStudentDialog()
);

on(
  'closeDialog',
  'click',
  closeStudentDialog
);

on(
  'cancelDialog',
  'click',
  closeStudentDialog
);

on(
  'studentSearch',
  'input',
  renderStudents
);

/* ------------------------------------------------------------------
   STUDENT EDIT / DELETE
------------------------------------------------------------------ */

on(
  'studentRows',
  'click',
  async (event) => {
    const button =
      event.target.closest(
        'button[data-action]'
      );

    if (!button) {
      return;
    }

    const student =
      studentsCache.find(
        (item) =>
          item.student_id ===
          button.dataset.id
      );

    if (!student) {
      return;
    }

    if (
      button.dataset.action ===
      'edit'
    ) {
      openStudentDialog(
        student
      );

      return;
    }

    if (
      button.dataset.action ===
      'delete'
    ) {
      const confirmed =
        window.confirm(
          `Delete ${student.student_id}? If academic records are linked, the API will block deletion to preserve history.`
        );

      if (!confirmed) {
        return;
      }

      button.disabled =
        true;

      try {
        const result =
          await api(
            `/api/students/${encodeURIComponent(
              student.student_id
            )}`,
            {
              method:
                'DELETE'
            }
          );

        await refreshAfterStudentChange(
          result.message ||
          `Student ${student.student_id} deleted.`
        );

      } catch (error) {
        setCrudMessage(
          error.message
        );

      } finally {
        button.disabled =
          false;
      }
    }
  }
);

/* ------------------------------------------------------------------
   STUDENT CREATE / UPDATE
------------------------------------------------------------------ */

on(
  'studentForm',
  'submit',
  async (event) => {
    event.preventDefault();

    const editMode =
      $('editMode');

    const studentId =
      $('studentId');

    const studentName =
      $('studentName');

    const studentCohort =
      $('studentCohort');

    const studentProgram =
      $('studentProgram');

    const studentStatus =
      $('studentStatus');

    const saveButton =
      $('saveStudentBtn');

    if (
      !editMode ||
      !studentId ||
      !studentCohort ||
      !studentProgram ||
      !studentStatus ||
      !saveButton
    ) {
      setCrudMessage(
        'The student form is incomplete. Please reload the page.'
      );

      return;
    }

    const isEdit =
      editMode.value ===
      'edit';

    const id =
      studentId.value
        .trim()
        .toUpperCase();

    const payload = {
      student_id:
        id,

      student_name:
        studentName?.value.trim() ||
        '',

      cohort:
        studentCohort.value.trim(),

      program:
        studentProgram.value.trim(),

      enrollment_status:
        studentStatus.value
    };

    saveButton.disabled =
      true;

    try {
      const result =
        await api(
          isEdit
            ? `/api/students/${encodeURIComponent(
                id
              )}`
            : '/api/students',
          {
            method:
              isEdit
                ? 'PUT'
                : 'POST',

            headers: {
              'Content-Type':
                'application/json'
            },

            body:
              JSON.stringify(
                payload
              )
          }
        );

      closeStudentDialog();

      await refreshAfterStudentChange(
        result.message ||
        'Student record saved successfully.'
      );

    } catch (error) {
      setCrudMessage(
        error.message
      );

    } finally {
      saveButton.disabled =
        false;
    }
  }
);

/* ------------------------------------------------------------------
   INITIAL PAGE LOAD
------------------------------------------------------------------ */

(async function startDashboard() {
  const results =
    await Promise.allSettled([
      loadDashboard(),
      loadStudents()
    ]);

  results.forEach(
    (result) => {
      if (
        result.status ===
        'rejected'
      ) {
        console.error(
          'Initial page data could not be loaded:',
          result.reason
        );
      }
    }
  );
})();

/* ------------------------------------------------------------------
   SECTION NAVIGATION
------------------------------------------------------------------ */

(function activateSectionNavigation() {
  const links = [
    ...document.querySelectorAll(
      '.side-link[href^="#"]'
    )
  ];

  const targets =
    links
      .map(
        (link) =>
          document.querySelector(
            link.getAttribute(
              'href'
            )
          )
      )
      .filter(Boolean);

  if (
    !(
      'IntersectionObserver' in
      window
    ) ||
    !targets.length
  ) {
    return;
  }

  const observer =
    new IntersectionObserver(
      (entries) => {
        entries.forEach(
          (entry) => {
            if (
              !entry.isIntersecting
            ) {
              return;
            }

            links.forEach(
              (link) => {
                link.classList.toggle(
                  'active',

                  link.getAttribute(
                    'href'
                  ) ===
                    `#${entry.target.id}`
                );
              }
            );
          }
        );
      },
      {
        rootMargin:
          '-18% 0px -65% 0px',

        threshold:
          0
      }
    );

  targets.forEach(
    (target) =>
      observer.observe(
        target
      )
  );
})();