/**
 * MANIT Smart Attendance System - Student Portal Script
 * Handles Subject-Wise Attendance Pie Charts, Data Box updates,
 * Camera QR Code Scanning via Html5QrcodeScanner, and Manual Code Submission.
 */

let attendancePieChartInstance = null;

function renderSubjectPieChart(attended, missed, label) {
  const pieCanvas = document.getElementById("attendance-pie-chart");
  if (!pieCanvas || typeof Chart === "undefined") return;

  if (attendancePieChartInstance) {
    attendancePieChartInstance.destroy();
  }

  // Handle case where 0 classes held yet
  const hasClasses = (attended + missed) > 0;
  const chartData = hasClasses ? [attended, missed] : [1, 0];
  const chartColors = hasClasses ? ["#10B981", "#EF4444"] : ["#CBD5E1", "#E2E8F0"];
  const chartLabels = hasClasses ? ["Attended (Present)", "Missed (Absent)"] : ["No Sessions Yet", ""];

  attendancePieChartInstance = new Chart(pieCanvas, {
    type: "pie",
    data: {
      labels: chartLabels,
      datasets: [{
        data: chartData,
        backgroundColor: chartColors,
        borderColor: ["#FFFFFF", "#FFFFFF"],
        borderWidth: 2,
        hoverOffset: 6
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          position: "bottom",
          labels: {
            padding: 14,
            font: { size: 12, weight: "bold" },
            usePointStyle: true
          }
        },
        tooltip: {
          callbacks: {
            label: function (ctx) {
              if (!hasClasses) return "No classes held yet";
              const val = ctx.parsed;
              const total = attended + missed;
              const pct = total > 0 ? ((val / total) * 100).toFixed(1) : 0;
              return ` ${ctx.label}: ${val} classes (${pct}%)`;
            }
          }
        }
      }
    }
  });
}

function selectSubjectChart(subjectId) {
  // Update button active state
  document.querySelectorAll('.subject-tab-btn').forEach(btn => {
    const isActive = btn.dataset.subjectId === String(subjectId);
    btn.classList.toggle('active', isActive);
    if (isActive) {
      btn.className = "btn btn-sm btn-primary subject-tab-btn active";
    } else {
      btn.className = "btn btn-sm btn-outline subject-tab-btn";
    }
  });

  const chartTitle = document.getElementById("chart-subject-title");
  const boxName = document.getElementById("box-subject-name");
  const boxTotal = document.getElementById("box-total-classes");
  const boxAttended = document.getElementById("box-attended-classes");
  const boxMissed = document.getElementById("box-missed-classes");
  const boxPct = document.getElementById("box-percentage");
  const boxAlert = document.getElementById("box-eligibility-alert");
  const boxAlertText = document.getElementById("box-eligibility-text");

  let attended = 0;
  let missed = 0;
  let total = 0;
  let pct = 100.0;
  let isEligible = true;
  let titleStr = "All Subjects Combined";

  if (subjectId === 'all') {
    const ov = window.OVERALL_STATS || {};
    total = ov.total_sessions || 0;
    attended = ov.attended_sessions || 0;
    missed = ov.missed_sessions || 0;
    pct = ov.percentage || (total > 0 ? (attended / total * 100).toFixed(1) : 100.0);
    isEligible = ov.eligible;
    titleStr = "All Subjects Combined";
  } else {
    const stats = window.ATTENDANCE_STATS || [];
    const subj = stats.find(s => String(s.subject_id) === String(subjectId));
    if (subj) {
      total = subj.total_sessions || 0;
      attended = subj.attended_sessions || 0;
      missed = subj.missed_sessions || 0;
      pct = subj.percentage;
      isEligible = (pct >= 75.0);
      titleStr = `${subj.subject_code} - ${subj.subject_name}`;
    }
  }

  // Update Data Box elements
  if (chartTitle) chartTitle.innerText = `${titleStr} Breakdown`;
  if (boxName) boxName.innerText = titleStr;
  if (boxTotal) boxTotal.innerText = total;
  if (boxAttended) boxAttended.innerText = attended;
  if (boxMissed) boxMissed.innerText = missed;
  if (boxPct) boxPct.innerText = `${pct}%`;

  if (boxAlert && boxAlertText) {
    if (isEligible) {
      boxAlert.className = "alert alert-success";
      boxAlertText.innerHTML = `
        <strong>✓ Eligible for Semester End Exam</strong>
        <p style="font-size: 0.82rem; margin-top: 2px;">Attendance satisfies the mandatory 75% MANIT academic criteria.</p>
      `;
    } else {
      const needed = Math.max(1, Math.ceil((0.75 * total - attended) / 0.25));
      boxAlert.className = "alert alert-danger";
      boxAlertText.innerHTML = `
        <strong>⚠️ Shortage of Attendance (${pct}%)</strong>
        <p style="font-size: 0.82rem; margin-top: 2px;">Below 75%. You need to attend approximately ${needed} more consecutive lectures to reach 75%.</p>
      `;
    }
  }

  // Render Pie Chart
  renderSubjectPieChart(attended, missed, titleStr);
}

document.addEventListener("DOMContentLoaded", () => {
  const alertBox = document.getElementById("scan-alert-box");
  const manualForm = document.getElementById("form-manual-code");
  const manualInput = document.getElementById("input-session-code");
  const manualBtn = document.getElementById("btn-submit-manual");
  const recentTable = document.getElementById("recent-logs-table-body");

  let isScanningLocked = false;

  // Initialize overall pie chart
  selectSubjectChart('all');

  function showAlert(type, title, message) {
    alertBox.className = `alert alert-${type}`;
    alertBox.innerHTML = `
      <div>
        <strong>${title}</strong>
        <p style="margin-top: 2px; font-size: 0.88rem;">${escapeHtml(message)}</p>
      </div>
    `;
    alertBox.style.display = "flex";
    alertBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  // Submits scanned or manual payload to verification API
  async function submitAttendance(payload) {
    if (isScanningLocked) return;
    isScanningLocked = true;

    try {
      const response = await fetch("/api/mark-attendance", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });

      const data = await response.json();

      if (data.success) {
        showAlert(
          "success",
          "✅ Attendance Recorded Successfully!",
          `Marked PRESENT for ${data.subject} (Code: ${data.session_code}) at ${data.scanned_at}.`
        );

        // Prepend to recent logs table
        const newRow = `
          <tr class="new-entry" style="background-color: rgba(236, 253, 245, 0.4);">
            <td><small style="color: var(--text-muted);">${escapeHtml(data.scanned_at)}</small></td>
            <td><strong>${escapeHtml(data.subject)}</strong></td>
            <td><span class="badge-code" style="font-size: 0.82rem; padding: 2px 6px;">${escapeHtml(data.session_code)}</span></td>
            <td><span class="badge badge-active">Present</span></td>
          </tr>
        `;

        if (recentTable.innerText.includes("No attendance scans")) {
          recentTable.innerHTML = newRow;
        } else {
          recentTable.insertAdjacentHTML("afterbegin", newRow);
        }

        // Auto reload after 3.5 seconds to refresh pie charts and data boxes
        setTimeout(() => {
          window.location.reload();
        }, 3500);

      } else if (data.already_marked) {
        showAlert("info", "ℹ️ Already Recorded", data.message);
      } else if (data.expired) {
        showAlert("danger", "⚠️ Expired Session", data.message);
      } else {
        showAlert("danger", "❌ Submission Failed", data.message || "Attendance could not be logged.");
      }
    } catch (err) {
      console.error(err);
      showAlert("danger", "❌ Network Error", "Failed to connect to MANIT attendance server.");
    } finally {
      setTimeout(() => {
        isScanningLocked = false;
      }, 3000);
    }
  }

  // 1. Manual Form Fallback Handler
  manualForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const code = manualInput.value.trim().toUpperCase();
    if (!code) return;

    manualBtn.disabled = true;
    manualBtn.innerText = "Verifying...";

    submitAttendance({ session_code: code }).finally(() => {
      manualBtn.disabled = false;
      manualBtn.innerText = "Mark Attendance";
      manualInput.value = "";
    });
  });

  // 2. Camera QR Scanner Initialization
  if (typeof Html5QrcodeScanner !== "undefined") {
    try {
      const scanner = new Html5QrcodeScanner(
        "reader",
        {
          fps: 10,
          qrbox: { width: 250, height: 250 },
          rememberLastUsedCamera: true,
          aspectRatio: 1.0
        },
        /* verbose= */ false
      );

      function onScanSuccess(decodedText) {
        if (isScanningLocked) return;

        let payload = {};
        try {
          payload = JSON.parse(decodedText);
        } catch (e) {
          payload = { session_code: decodedText.trim().toUpperCase() };
        }

        submitAttendance(payload);
      }

      function onScanFailure() {
        // Ignored frame miss
      }

      scanner.render(onScanSuccess, onScanFailure);
    } catch (e) {
      console.warn("Camera scanner could not be initialized:", e);
      document.getElementById("reader").innerHTML = `
        <div style="padding: 1.5rem; text-align: center; color: var(--text-muted);">
          <p>📷 Camera preview not available in this environment.</p>
          <p style="font-size: 0.85rem; margin-top: 4px;">Please use the <strong>Manual Session Code Entry</strong> below.</p>
        </div>
      `;
    }
  } else {
    document.getElementById("reader").innerHTML = `
      <div style="padding: 1.5rem; text-align: center; color: var(--text-muted);">
        <p>📷 Camera scanner library could not be loaded.</p>
        <p style="font-size: 0.85rem; margin-top: 4px;">Please use the <strong>Manual Session Code Entry</strong> below.</p>
      </div>
    `;
  }

  function escapeHtml(str) {
    if (!str) return '';
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }
});
