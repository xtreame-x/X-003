/* Shared Raise-a-Complaint modal (with secondary Gmail OTP gate for suspicious messages)
 * + live urgent notice badge across all pages. */
(function () {
  let modalEl = null;

  function injectComplaintModal() {
    if (modalEl) return modalEl;
    modalEl = document.createElement('div');
    modalEl.id = 'rca-complaint-modal';
    modalEl.hidden = true;
    modalEl.className = 'rca-backdrop fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-3';
    modalEl.innerHTML = `
      <form id="rca-complaint-form" class="rca-dialog w-full max-w-lg p-5 sm:p-6 rounded-xl bg-white border border-light-outline-variant flex flex-col gap-3.5 max-h-[92dvh] overflow-y-auto rca-clean-scroll shadow-xl">
        <div class="flex items-start justify-between gap-3">
          <div>
            <h2 class="rca-serif text-[21px] font-bold text-[#004349] leading-tight">Raise a Complaint</h2>
            <p class="text-[13px] text-[#3F484A] mt-0.5">Genuine complaints go straight to management anonymously. Never share Aadhaar, passwords, or roll numbers.</p>
          </div>
          <button type="button" data-rca-cmp-close aria-label="Close" class="p-1 rounded-md hover:bg-[#ECEEEE] shrink-0">
            <span class="material-symbols-outlined text-[22px]">close</span>
          </button>
        </div>

        <div id="rca-cmp-msg" hidden class="px-3.5 py-2.5 rounded-lg text-[13px] leading-relaxed"></div>

        <!-- Step 1: Complaint fields -->
        <div id="rca-step-fields" class="flex flex-col gap-3">
          <label class="flex flex-col gap-1">
            <span class="text-[13px] font-semibold text-[#191C1D]">Category</span>
            <select id="rca-cmp-cat" class="px-3 py-2 rounded-md border border-[#BFC8C9] text-[14px] focus:outline-none focus:border-[#004349]">
              <option value="Fees">Fees &amp; Accounts</option>
              <option value="Exams">Exams &amp; Timetable</option>
              <option value="Hostel">Hostel &amp; Mess</option>
              <option value="Transport">Transport / Bus</option>
              <option value="Library">Library</option>
              <option value="Infrastructure">Infrastructure / Wi-Fi</option>
              <option value="General">Other Campus Issue</option>
            </select>
          </label>

          <label class="flex flex-col gap-1">
            <span class="text-[13px] font-semibold text-[#191C1D]">Subject</span>
            <input id="rca-cmp-subject" type="text" required minlength="3" maxlength="160" placeholder="Short summary of the problem..." class="px-3.5 py-2 rounded-md border border-[#BFC8C9] text-[14px] focus:outline-none focus:border-[#004349]">
          </label>

          <label class="flex flex-col gap-1">
            <span class="text-[13px] font-semibold text-[#191C1D]">Details</span>
            <textarea id="rca-cmp-desc" required minlength="5" maxlength="2000" rows="4" placeholder="Describe the issue and block/department/room..." class="px-3.5 py-2 rounded-md border border-[#BFC8C9] text-[14px] focus:outline-none focus:border-[#004349] resize-none"></textarea>
          </label>
        </div>

        <!-- Step 2: Confirmation warning for flagged/non-genuine messages -->
        <div id="rca-step-confirm" hidden class="p-4 rounded-lg bg-[#FFECD6] border border-[#E8C59B] flex flex-col gap-3">
          <div class="flex items-start gap-2 text-[#592D00]">
            <span class="material-symbols-outlined text-[20px] shrink-0 mt-0.5">verified_user</span>
            <div>
              <h3 class="font-bold text-[15px]">Are you sure you want to submit this?</h3>
              <p id="rca-confirm-reason" class="text-[13px] mt-1 leading-relaxed"></p>
              <p class="text-[13px] mt-1.5 font-medium">To prevent anonymous spam or prank complaints, continuing requires verifying your <strong>@gmail.com</strong> address with a 6-digit OTP.</p>
            </div>
          </div>
          <div class="flex flex-wrap gap-2 justify-end">
            <button type="button" id="rca-btn-edit" class="px-3.5 py-2 rounded-md bg-white border border-[#BFC8C9] text-[13px] font-semibold">Edit Complaint</button>
            <button type="button" id="rca-btn-proceed-otp" class="rca-press px-3.5 py-2 rounded-md bg-[#8C4A00] text-white text-[13px] font-semibold">Yes, Verify with Gmail OTP</button>
          </div>
        </div>

        <!-- Step 3: Gmail OTP Verification -->
        <div id="rca-step-otp" hidden class="p-4 rounded-lg bg-[#F2F4F4] border border-[#BFC8C9] flex flex-col gap-3">
          <h3 class="font-bold text-[15px] text-[#004349]">Gmail OTP Verification</h3>
          <div class="flex gap-2">
            <input id="rca-otp-email" type="email" placeholder="yourname@gmail.com" class="flex-1 min-w-0 px-3 py-2 rounded-md bg-white border border-[#BFC8C9] text-[14px] focus:outline-none focus:border-[#004349]">
            <button type="button" id="rca-btn-send-otp" class="rca-press px-3.5 py-2 rounded-md bg-[#004349] text-white text-[13px] font-semibold whitespace-nowrap">Send OTP</button>
          </div>
          <div id="rca-otp-dev-note" hidden class="px-3 py-2 rounded bg-[#CBE4E7] text-[#1D3437] text-[12px] font-mono"></div>
          <div id="rca-otp-code-row" hidden class="flex gap-2">
            <input id="rca-otp-code" type="text" inputmode="numeric" maxlength="6" placeholder="6-digit OTP" class="flex-1 min-w-0 px-3 py-2 rounded-md bg-white border border-[#BFC8C9] text-[15px] font-mono tracking-widest focus:outline-none focus:border-[#004349]">
            <button type="button" id="rca-btn-verify-submit" class="rca-press px-4 py-2 rounded-md bg-[#156E42] text-white text-[13px] font-semibold whitespace-nowrap">Verify &amp; Submit</button>
          </div>
        </div>

        <div id="rca-primary-actions" class="flex items-center justify-end gap-2 pt-1">
          <button type="button" data-rca-cmp-close class="px-4 py-2 rounded-md border border-[#BFC8C9] text-[13px] font-medium hover:bg-[#F2F4F4]">Cancel</button>
          <button id="rca-cmp-submit" type="submit" class="rca-press px-4 py-2 rounded-md bg-[#004349] text-white text-[13px] font-semibold hover:bg-[#0D5C63]">Submit Complaint</button>
        </div>
      </form>
    `;
    document.body.appendChild(modalEl);

    const form = modalEl.querySelector('#rca-complaint-form');
    const msg = modalEl.querySelector('#rca-cmp-msg');
    const stepFields = modalEl.querySelector('#rca-step-fields');
    const stepConfirm = modalEl.querySelector('#rca-step-confirm');
    const stepOtp = modalEl.querySelector('#rca-step-otp');
    const primaryActions = modalEl.querySelector('#rca-primary-actions');
    const submitBtn = modalEl.querySelector('#rca-cmp-submit');

    const showMsg = (text, tone) => {
      msg.className = 'px-3.5 py-2.5 rounded-lg text-[13px] leading-relaxed ' + (
        tone === 'ok' ? 'bg-[#D6F5E3] text-[#0B4629]' :
        tone === 'warn' ? 'bg-[#FFECD6] text-[#592D00]' :
        'bg-[#FFDAD6] text-[#93000A]'
      );
      msg.textContent = text;
      msg.hidden = false;
    };

    const resetSteps = () => {
      stepFields.hidden = false;
      primaryActions.hidden = false;
      stepConfirm.hidden = true;
      stepOtp.hidden = true;
      modalEl.querySelector('#rca-otp-code-row').hidden = true;
      modalEl.querySelector('#rca-otp-dev-note').hidden = true;
      msg.hidden = true;
    };

    const close = () => {
      if (window.RCAMotion) window.RCAMotion.closeModal(modalEl, resetSteps);
      else { modalEl.hidden = true; resetSteps(); }
    };

    modalEl.querySelectorAll('[data-rca-cmp-close]').forEach((b) => b.addEventListener('click', close));
    modalEl.addEventListener('click', (e) => { if (e.target === modalEl) close(); });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !modalEl.hidden) close(); });

    modalEl.querySelector('#rca-btn-edit').addEventListener('click', resetSteps);
    modalEl.querySelector('#rca-btn-proceed-otp').addEventListener('click', () => {
      stepConfirm.hidden = true;
      stepOtp.hidden = false;
      msg.hidden = true;
    });

    async function doSubmitComplaint(otpToken = null) {
      const payload = {
        category: modalEl.querySelector('#rca-cmp-cat').value,
        subject: modalEl.querySelector('#rca-cmp-subject').value.trim(),
        description: modalEl.querySelector('#rca-cmp-desc').value.trim(),
      };
      if (otpToken) payload.otp_token = otpToken;

      const res = await fetch('/api/complaints', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        showMsg(data.detail || 'Could not submit complaint. Please check your entries.', 'err');
        return;
      }
      if (data.verification_required) {
        stepFields.hidden = true;
        primaryActions.hidden = true;
        stepConfirm.hidden = false;
        modalEl.querySelector('#rca-confirm-reason').textContent = `Reason flagged: ${data.reason || 'incomplete or unusual text'}.`;
        return;
      }
      resetSteps();
      const extra = data.complaint && data.complaint.verification_status === 'otp_verified' ? ' (Gmail OTP verified)' : '';
      showMsg(`${data.message}${extra} Management has been notified.`, 'ok');
      form.reset();
      setTimeout(close, 2400);
    }

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      msg.hidden = true;
      submitBtn.disabled = true;
      try {
        await doSubmitComplaint(null);
      } catch (err) {
        showMsg('Could not reach the server. Please try again.', 'err');
      } finally {
        submitBtn.disabled = false;
      }
    });

    modalEl.querySelector('#rca-btn-send-otp').addEventListener('click', async () => {
      const email = modalEl.querySelector('#rca-otp-email').value.trim();
      if (!email) { showMsg('Please enter your @gmail.com address.', 'err'); return; }
      msg.hidden = true;
      const sendBtn = modalEl.querySelector('#rca-btn-send-otp');
      sendBtn.disabled = true;
      try {
        const res = await fetch('/api/complaints/request-otp', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) { showMsg(data.detail || 'Could not send OTP.', 'err'); return; }
        modalEl.querySelector('#rca-otp-code-row').hidden = false;
        const devNote = modalEl.querySelector('#rca-otp-dev-note');
        if (data.dev_otp_preview) {
          devNote.textContent = `DEV PREVIEW OTP (SMTP not set): ${data.dev_otp_preview}`;
          devNote.hidden = false;
        } else {
          devNote.hidden = true;
        }
        showMsg(data.message, 'ok');
      } finally {
        sendBtn.disabled = false;
      }
    });

    modalEl.querySelector('#rca-btn-verify-submit').addEventListener('click', async () => {
      const email = modalEl.querySelector('#rca-otp-email').value.trim();
      const otp = modalEl.querySelector('#rca-otp-code').value.trim();
      if (otp.length !== 6) { showMsg('Enter the 6-digit OTP code.', 'err'); return; }
      const vBtn = modalEl.querySelector('#rca-btn-verify-submit');
      vBtn.disabled = true;
      try {
        const res = await fetch('/api/complaints/verify-otp', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email, otp }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) { showMsg(data.detail || 'Invalid OTP.', 'err'); return; }
        await doSubmitComplaint(data.otp_token);
      } finally {
        vBtn.disabled = false;
      }
    });

    return modalEl;
  }

  function openComplaintModal() {
    const el = injectComplaintModal();
    if (window.RCAMotion) window.RCAMotion.openModal(el);
    else el.hidden = false;
  }

  async function refreshNoticeBadges() {
    const badges = document.querySelectorAll('[data-rca-notice-badge]');
    if (!badges.length) return;
    try {
      const res = await fetch('/api/notices');
      if (!res.ok) return;
      const data = await res.json();
      const count = data.urgent_count || 0;
      badges.forEach((b) => {
        if (count > 0) { b.textContent = String(count); b.hidden = false; }
        else b.hidden = true;
      });
    } catch (err) { /* ignore */ }
  }

  document.addEventListener('DOMContentLoaded', () => {
    document.addEventListener('click', (e) => {
      if (e.target.closest('[data-rca-open-complaint]')) {
        e.preventDefault();
        openComplaintModal();
      }
    });
    refreshNoticeBadges();
  });

  window.RCAWidgets = { openComplaintModal, refreshNoticeBadges };
})();
