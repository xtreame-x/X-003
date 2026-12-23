/* Lightweight shared motion helpers: top progress bar, soft tab navigation,
 * modal choreography, image fade-in, and fetch progress tracking. */
(function () {
  const prefersReduced = () =>
    window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  let barEl = null;
  let activeRequests = 0;
  let settleTimer = null;

  function ensureBar() {
    if (barEl) return barEl;
    barEl = document.createElement('div');
    barEl.id = 'rca-progress';
    barEl.setAttribute('aria-hidden', 'true');
    document.body.appendChild(barEl);
    return barEl;
  }

  function startProgress() {
    const bar = ensureBar();
    clearTimeout(settleTimer);
    activeRequests += 1;
    bar.classList.add('is-active');
    if (activeRequests === 1) {
      bar.style.width = '18%';
      requestAnimationFrame(() => {
        if (activeRequests > 0) bar.style.width = '72%';
      });
    }
  }

  function doneProgress() {
    const bar = ensureBar();
    activeRequests = Math.max(0, activeRequests - 1);
    if (activeRequests > 0) return;
    bar.style.width = '100%';
    settleTimer = setTimeout(() => {
      bar.classList.remove('is-active');
      setTimeout(() => {
        if (activeRequests === 0) bar.style.width = '0%';
      }, 180);
    }, 140);
  }

  // Wrap fetch transparently so every API request drives the sleek progress hairline
  const nativeFetch = window.fetch.bind(window);
  window.fetch = function (...args) {
    startProgress();
    return nativeFetch(...args).finally(doneProgress);
  };

  // Soft fast cross-fade when switching between internal /app/ tabs
  function bindTabTransitions() {
    document.addEventListener('click', (e) => {
      const link = e.target.closest('a[href^="/app/"]');
      if (!link || link.target === '_blank' || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) {
        return;
      }
      const targetUrl = new URL(link.href, window.location.origin);
      if (targetUrl.pathname === window.location.pathname) {
        e.preventDefault();
        return;
      }
      if (prefersReduced()) return;

      e.preventDefault();
      startProgress();
      const stage = document.querySelector('.rca-stage');
      if (stage) stage.classList.add('is-leaving');
      setTimeout(() => {
        window.location.href = targetUrl.href;
      }, 95);
    });
  }

  function openModal(backdrop) {
    if (!backdrop) return;
    backdrop.classList.add('rca-backdrop');
    backdrop.setAttribute('data-state', 'opening');
    backdrop.hidden = false;
    // Double rAF guarantees the opening state commits before transitioning to open
    requestAnimationFrame(() => {
      requestAnimationFrame(() => {
        backdrop.setAttribute('data-state', 'open');
      });
    });
  }

  function closeModal(backdrop, onClosed) {
    if (!backdrop || backdrop.hidden) return;
    if (prefersReduced()) {
      backdrop.hidden = true;
      backdrop.removeAttribute('data-state');
      if (onClosed) onClosed();
      return;
    }
    backdrop.setAttribute('data-state', 'closing');
    setTimeout(() => {
      backdrop.hidden = true;
      backdrop.removeAttribute('data-state');
      if (onClosed) onClosed();
    }, 140);
  }

  function wireThumbFade(img) {
    img.classList.add('rca-img-fade');
    if (img.complete && img.naturalWidth > 0) {
      img.classList.add('is-loaded');
    } else {
      img.addEventListener('load', () => img.classList.add('is-loaded'), { once: true });
      img.addEventListener('error', () => img.classList.add('is-loaded'), { once: true });
    }
  }

  function renderLibrarySkeletons(grid, count = 8) {
    grid.innerHTML = '';
    for (let i = 0; i < count; i += 1) {
      const card = document.createElement('div');
      card.className = 'rounded-lg bg-light-surface-container-lowest border border-light-outline-variant overflow-hidden flex flex-col';
      card.innerHTML = `
        <div class="w-full aspect-[44/57] rca-skeleton rounded-none"></div>
        <div class="p-3 flex flex-col gap-2">
          <div class="h-3.5 w-4/5 rca-skeleton"></div>
          <div class="h-3 w-3/5 rca-skeleton"></div>
          <div class="h-2.5 w-1/2 rca-skeleton mt-1"></div>
        </div>
      `;
      grid.appendChild(card);
    }
  }

  function renderSidebarSkeletons(listEl, count = 5) {
    listEl.innerHTML = '';
    for (let i = 0; i < count; i += 1) {
      const li = document.createElement('li');
      li.className = 'p-2 rounded bg-light-surface-container-low flex items-center justify-between gap-2';
      li.innerHTML = '<div class="h-3.5 w-3/4 rca-skeleton"></div><div class="h-3 w-10 rca-skeleton"></div>';
      listEl.appendChild(li);
    }
  }

  function renderTableSkeletons(tbody, mobileCards, rows = 6) {
    if (tbody) {
      tbody.innerHTML = '';
      for (let i = 0; i < rows; i += 1) {
        const tr = document.createElement('tr');
        tr.innerHTML = `
          <td class="px-4 py-3"><div class="h-3.5 w-48 rca-skeleton"></div></td>
          <td class="px-4 py-3"><div class="h-5 w-16 rounded-full rca-skeleton"></div></td>
          <td class="px-4 py-3"><div class="h-3.5 w-24 rca-skeleton"></div></td>
          <td class="px-4 py-3"><div class="h-3.5 w-14 rca-skeleton"></div></td>
          <td class="px-4 py-3"><div class="h-3.5 w-28 rca-skeleton"></div></td>
          <td class="px-4 py-3"><div class="h-5 w-16 rounded-full rca-skeleton"></div></td>
          <td class="px-4 py-3 text-right"><div class="h-3.5 w-24 ml-auto rca-skeleton"></div></td>
        `;
        tbody.appendChild(tr);
      }
    }
    if (mobileCards) {
      mobileCards.innerHTML = '';
      for (let i = 0; i < 4; i += 1) {
        const div = document.createElement('div');
        div.className = 'p-3.5 flex flex-col gap-2';
        div.innerHTML = '<div class="h-4 w-3/4 rca-skeleton"></div><div class="h-3 w-1/2 rca-skeleton"></div>';
        mobileCards.appendChild(div);
      }
    }
  }

  // Initial subtle top progress sweep on page load
  document.addEventListener('DOMContentLoaded', () => {
    bindTabTransitions();
    const bar = ensureBar();
    bar.classList.add('is-active');
    bar.style.width = '55%';
    requestAnimationFrame(() => {
      bar.style.width = '100%';
      setTimeout(() => {
        if (activeRequests === 0) {
          bar.classList.remove('is-active');
          bar.style.width = '0%';
        }
      }, 170);
    });
  });

  window.RCAMotion = {
    openModal,
    closeModal,
    wireThumbFade,
    renderLibrarySkeletons,
    renderSidebarSkeletons,
    renderTableSkeletons,
  };
})();
