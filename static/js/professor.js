/**
 * MANIT Smart Attendance System - Professor Dashboard Script
 * Handles Dynamic QR Generation, 1-Minute Visual Countdown,
 * Real-Time Present (Green) and Absent (Red) Roster Polling, and Analytics.
 */

let currentSessionId = null;
let countdownInterval = null;
let pollingInterval = null;
let knownPresentStudentIds = new Set();
let cachedStudentsList = [];
let currentFilter = 'all'; // 'all', 'present', 'absent'
const TOTAL_TTL_SECONDS = 60; // Strict 1 Minute

// Subtle Web Audio chime for newly scanned students
function playCheckinChime() {
  try {
    const AudioContext = window.AudioContext || window.webkitAudioContext;
    if (!AudioContext) return;
    const ctx = new AudioContext();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();

    osc.type = 'sine';
    osc.frequency.setValueAtTime(587.33, ctx.currentTime); // D5
    osc.frequency.exponentialRampToValueAtTime(880, ctx.currentTime + 0.15); // A5

    gain.gain.setValueAtTime(0.2, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.35);

    osc.connect(gain);
    gain.connect(ctx.destination);

    osc.start();
    osc.stop(ctx.currentTime + 0.35);
  } catch (e) {
    // Autoplay restrictions may block audio without user gesture; ignore
  }
}

function filterAttendees(filterType) {
  currentFilter = filterType;
  document.querySelectorAll('.filter-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.filter === filterType);
    if (btn.dataset.filter === filterType) {
      btn.style.background = 'var(--primary)';
      btn.style.color = '#fff';
    } else {
      btn.style.background = 'transparent';
      btn.style.color = '';
    }
  });
  renderAttendeesTable(cachedStudentsList);
}

function renderAttendeesTable(students) {
  const tableBody = document.getElementById("attendees-table-body");
  if (!tableBody) return;

  let filtered = students;
  if (currentFilter === 'present') {
    filtered = students.filter(s => s.is_present);
  } else if (currentFilter === 'absent') {
    filtered = students.filter(s => !s.is_present);
  }

  if (filtered.length === 0) {
    const msg = currentFilter === 'all'
      ? "No registered students found."
      : (currentFilter === 'present' ? "No students have checked in yet." : "All students are present!");
    tableBody.innerHTML = `
      <tr>
        <td colspan="5" style="text-align: center; color: var(--text-muted); padding: 2.5rem 1rem;">
          ${msg}
        </td>
      </tr>
    `;
    return;
  }

  tableBody.innerHTML = filtered.map((s, idx) => {
    const isPresent = s.is_present;
    const statusBadge = isPresent
      ? `<span class="badge" style="background:#ECFDF5; color:#047857; border:1px solid #A7F3D0; font-weight:700;">🟢 PRESENT</span>`
      : `<span class="badge" style="background:#FEF2F2; color:#DC2626; border:1px solid #FECACA; font-weight:700;">🔴 ABSENT</span>`;

    const rowBg = isPresent ? "background-color: rgba(236, 253, 245, 0.4);" : "";

    return `
      <tr style="${rowBg}">
        <td style="font-weight: 600; color: var(--text-muted);">${idx + 1}</td>
        <td>
          <strong style="font-family: monospace; font-size: 0.95rem; color: var(--primary);">
            ${escapeHtml(s.roll_number || 'N/A')}
          </strong>
        </td>
        <td>
          <strong>${escapeHtml(s.name)}</strong>
          <small style="display: block; color: var(--text-muted); font-size: 0.78rem;">${escapeHtml(s.scholar_number || '')}</small>
        </td>
        <td>${statusBadge}</td>
        <td><small style="color: var(--text-muted);">${escapeHtml(s.scanned_at_formatted)}</small></td>
      </tr>
    `;
  }).join("");
}

function escapeHtml(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

document.addEventListener("DOMContentLoaded", () => {
  const btnGenerate = document.getElementById("btn-generate");
  const subjectSelect = document.getElementById("subject-select");
  const emptyPlaceholder = document.getElementById("qr-empty-placeholder");
  const activeSection = document.getElementById("qr-active-section");
  const qrWrapper = document.getElementById("qr-wrapper");
  const qrImg = document.getElementById("qr-img");
  const timerDisplay = document.getElementById("timer-display");
  const timerProgress = document.getElementById("timer-progress");
  const banner = document.getElementById("session-details-banner");
  const displayCode = document.getElementById("display-session-code");
  const displayName = document.getElementById("display-subject-name");
  const displayCreated = document.getElementById("display-created-at");
  const statusBadge = document.getElementById("session-status-badge");
  const exportBtn = document.getElementById("btn-export-csv");

  const statTotal = document.getElementById("stat-total-students");
  const statPresent = document.getElementById("stat-present-students");
  const statAbsent = document.getElementById("stat-absent-students");
  const statTurnout = document.getElementById("stat-turnout-pct");
  const filterCountAll = document.getElementById("filter-count-all");
  const filterCountPresent = document.getElementById("filter-count-present");
  const filterCountAbsent = document.getElementById("filter-count-absent");
  const tableBody = document.getElementById("attendees-table-body");

  btnGenerate.addEventListener("click", async () => {
    const subjectId = subjectSelect.value;
    if (!subjectId) return;

    btnGenerate.disabled = true;
    btnGenerate.innerText = "⏳ Generating Dynamic QR Code...";

    try {
      const response = await fetch("/api/generate-session", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ subject_id: parseInt(subjectId) })
      });

      const data = await response.json();

      if (!data.success) {
        alert("Failed to generate session: " + (data.message || "Unknown error"));
        btnGenerate.disabled = false;
        btnGenerate.innerText = "⚡ Generate Dynamic Attendance QR Code";
        return;
      }

      // Reset state for new session
      currentSessionId = data.session_id;
      knownPresentStudentIds.clear();
      cachedStudentsList = [];

      // Update UI Banner
      displayCode.innerText = data.session_code;
      displayName.innerText = `${data.subject_code} - ${data.subject_name}`;
      displayCreated.innerText = data.created_at;
      banner.style.display = "block";

      // Display QR Code
      qrImg.src = data.qr_image;
      qrWrapper.classList.remove("expired");
      emptyPlaceholder.style.display = "none";
      activeSection.style.display = "flex";

      // Status Badge
      statusBadge.style.display = "inline-flex";
      statusBadge.className = "badge badge-active";
      statusBadge.innerText = "Active (1m)";

      // Export CSV Button
      exportBtn.href = `/api/export-attendance/${currentSessionId}`;
      exportBtn.style.display = "inline-flex";

      // Reset Table
      tableBody.innerHTML = `
        <tr>
          <td colspan="5" style="text-align: center; color: var(--text-muted); padding: 2.5rem 1rem;">
            ⏳ Session <strong>${data.session_code}</strong> active. Fetching registered students & listening for scans...
          </td>
        </tr>
      `;

      // Start 1-minute countdown and live attendee polling
      startCountdown(data.ttl_seconds || TOTAL_TTL_SECONDS);
      startPolling(currentSessionId);

    } catch (err) {
      console.error(err);
      alert("Error communicating with server. Please check your network connection.");
    } finally {
      btnGenerate.disabled = false;
      btnGenerate.innerText = "⚡ Generate New Attendance Session";
    }
  });

  // Countdown timer logic
  function startCountdown(seconds) {
    clearInterval(countdownInterval);
    let remaining = seconds;
    const totalSeconds = Math.max(1, seconds);

    function renderTime() {
      const mins = Math.floor(remaining / 60);
      const secs = remaining % 60;
      timerDisplay.innerText = `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;

      // Progress bar decay
      const pct = Math.max(0, (remaining / totalSeconds) * 100);
      timerProgress.style.width = `${pct}%`;

      // Warning color triggers
      timerDisplay.classList.remove("warning", "danger");
      if (remaining <= 30 && remaining > 10) {
        timerDisplay.classList.add("warning");
      } else if (remaining <= 10 && remaining > 0) {
        timerDisplay.classList.add("danger");
      }

      if (remaining <= 0) {
        clearInterval(countdownInterval);
        handleExpiry();
      }
      remaining--;
    }

    renderTime();
    countdownInterval = setInterval(renderTime, 1000);
  }

  // Handle expiration of 1-minute window
  function handleExpiry() {
    qrWrapper.classList.add("expired");
    timerDisplay.innerText = "00:00";
    timerDisplay.classList.remove("warning");
    timerDisplay.classList.add("danger");
    timerProgress.style.width = "0%";
    statusBadge.className = "badge badge-expired";
    statusBadge.innerText = "Expired";
  }

  // Poll attendees every 3 seconds
  function startPolling(sessionId) {
    clearInterval(pollingInterval);

    async function poll() {
      if (!sessionId) return;
      try {
        const resp = await fetch(`/api/session-attendees/${sessionId}`);
        const data = await resp.json();

        if (!data.success) return;

        if (data.is_expired) {
          handleExpiry();
        }

        cachedStudentsList = data.students || [];

        // Check for newly scanned students
        let newlyScanned = false;
        cachedStudentsList.forEach(s => {
          if (s.is_present && !knownPresentStudentIds.has(s.user_id)) {
            knownPresentStudentIds.add(s.user_id);
            newlyScanned = true;
          }
        });

        if (newlyScanned && knownPresentStudentIds.size > 0) {
          playCheckinChime();
        }

        // Update live metric stat boxes
        if (statTotal) statTotal.innerText = data.total_registered || 0;
        if (statPresent) statPresent.innerText = data.present_count || 0;
        if (statAbsent) statAbsent.innerText = data.absent_count || 0;
        if (statTurnout) statTurnout.innerText = `${data.attendance_percentage || 0}%`;

        // Update filter counters
        if (filterCountAll) filterCountAll.innerText = data.total_registered || 0;
        if (filterCountPresent) filterCountPresent.innerText = data.present_count || 0;
        if (filterCountAbsent) filterCountAbsent.innerText = data.absent_count || 0;

        // Render table
        renderAttendeesTable(cachedStudentsList);

      } catch (err) {
        console.warn("Live roster polling warning:", err);
      }
    }

    poll();
    pollingInterval = setInterval(poll, 3000);
  }

  // Teacher Attendance Analytics Bar Chart
  async function loadTeacherAnalytics() {
    const chartCanvas = document.getElementById("teacher-analytics-chart");
    const emptyState = document.getElementById("teacher-chart-empty");
    if (!chartCanvas || typeof Chart === "undefined") {
      if (emptyState) emptyState.style.display = "block";
      return;
    }

    try {
      const response = await fetch("/api/professor-analytics");
      const data = await response.json();
      if (!response.ok || !data.success || !data.subjects.length) {
        chartCanvas.style.display = "none";
        if (emptyState) emptyState.style.display = "block";
        return;
      }

      new Chart(chartCanvas, {
        type: "bar",
        data: {
          labels: data.subjects.map(item => item.subject_code),
          datasets: [
            {
              label: "Sessions Held",
              data: data.subjects.map(item => item.total_sessions),
              backgroundColor: "#D4AF37"
            },
            {
              label: "Student Check-ins",
              data: data.subjects.map(item => item.total_checkins),
              backgroundColor: "#0F2B48"
            }
          ]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: { y: { beginAtZero: true, ticks: { precision: 0 } } }
        }
      });
    } catch (error) {
      console.warn("Teacher analytics error:", error);
      chartCanvas.style.display = "none";
      if (emptyState) emptyState.style.display = "block";
    }
  }

  loadTeacherAnalytics();
});
