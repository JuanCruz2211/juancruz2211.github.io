/* ═══════════════════════════════════════════════════════
   JUAN CRUZ ESCOBAR — Portfolio Interactive Behavior
   Vanilla JS — Progressive enhancement, zero dependencies
   ═══════════════════════════════════════════════════════ */

;(function () {
  'use strict';

  const prefersReducedMotion = window.matchMedia &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  if (!prefersReducedMotion) {
    document.documentElement.classList.add('js-enabled');
  }

  /* ─── UTILITIES ────────────────────────────────────── */

  function debounce(fn, ms) {
    let timer;
    return function () {
      clearTimeout(timer);
      timer = setTimeout(() => fn.apply(this, arguments), ms);
    };
  }

  const $ = (sel, ctx) => (ctx || document).querySelector(sel);
  const $$ = (sel, ctx) => [...(ctx || document).querySelectorAll(sel)];

  /* ─── NAVBAR ───────────────────────────────────────── */

  function initNavbar() {
    const header = $('#header');
    if (!header) return;

    const SCROLL_THRESHOLD = 48;
    const onScroll = () => {
      header.classList.toggle('scrolled', window.scrollY > SCROLL_THRESHOLD);
    };

    window.addEventListener('scroll', debounce(onScroll, 10), { passive: true });
    onScroll();
  }

  /* ─── ACTIVE NAV LINK ──────────────────────────────── */

  function initActiveLink() {
    const sections = $$('section[id]');
    const links = $$('.nav__link');
    if (!sections.length || !links.length || !('IntersectionObserver' in window)) return;

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            const id = entry.target.getAttribute('id');
            links.forEach((link) => {
              link.classList.toggle('active', link.getAttribute('href') === '#' + id);
            });
          }
        });
      },
      { rootMargin: '-40% 0px -55% 0px', threshold: 0 }
    );

    sections.forEach((sec) => observer.observe(sec));
  }

  /* ─── MOBILE MENU ──────────────────────────────────── */

  function initMobileMenu() {
    const toggle = $('#navToggle');
    const menu = $('#navMenu');
    if (!toggle || !menu) return;

    const overlay = document.createElement('div');
    overlay.className = 'nav__overlay';
    overlay.setAttribute('aria-hidden', 'true');
    document.body.appendChild(overlay);

    function openMenu() {
      toggle.classList.add('active');
      toggle.setAttribute('aria-expanded', 'true');
      menu.classList.add('open');
      overlay.classList.add('show');
      document.body.style.overflow = 'hidden';
    }

    function closeMenu() {
      toggle.classList.remove('active');
      toggle.setAttribute('aria-expanded', 'false');
      menu.classList.remove('open');
      overlay.classList.remove('show');
      document.body.style.overflow = '';
    }

    toggle.addEventListener('click', () => {
      menu.classList.contains('open') ? closeMenu() : openMenu();
    });

    $$('.nav__link', menu).forEach((link) => link.addEventListener('click', closeMenu));
    overlay.addEventListener('click', closeMenu);
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && menu.classList.contains('open')) closeMenu();
    });
  }

  /* ─── SMOOTH SCROLL & CASE PREFILL ─────────────────── */

  function initSmoothScroll() {
    const messageInput = $('#contactMessage');
    const nameInput = $('#contactName');

    $$('a[href^="#"]').forEach((anchor) => {
      anchor.addEventListener('click', (e) => {
        const id = anchor.getAttribute('href');
        if (!id || id === '#') return;
        const target = $(id);
        if (!target) return;

        e.preventDefault();
        target.scrollIntoView({ behavior: prefersReducedMotion ? 'auto' : 'smooth', block: 'start' });

        const prefill = anchor.dataset.prefill;
        if (prefill && messageInput) {
          if (!messageInput.value.trim()) {
            messageInput.value = `Hola Juan Cruz, me interesa conversar sobre ${prefill}.`;
          }
          if (nameInput) {
            setTimeout(() => nameInput.focus({ preventScroll: true }), 250);
          }
        }
      });
    });
  }

  /* ─── PROGRESSIVE TYPING DETAIL ────────────────────── */

  function initTypingEffect() {
    const el = $('#typingText');
    if (!el || prefersReducedMotion) return;

    const phrases = [
      'Motores deterministas, flujos automatizados y plataformas listas para producción',
      'Backend Python con arquitectura hexagonal y pruebas automatizadas',
      'Integraciones ERP con Odoo y Dux conectadas a ventas y stock',
      'Automatización con IA para eliminar tareas operativas manuales',
    ];

    let phraseIdx = 0;
    let charIdx = phrases[0].length;
    let isDeleting = true;

    function tick() {
      const current = phrases[phraseIdx];
      let delay = isDeleting ? 30 : 55;

      if (isDeleting) {
        charIdx = Math.max(0, charIdx - 1);
        el.textContent = current.substring(0, charIdx);
        if (charIdx === 0) {
          isDeleting = false;
          phraseIdx = (phraseIdx + 1) % phrases.length;
          delay = 320;
        }
      } else {
        charIdx = Math.min(current.length, charIdx + 1);
        el.textContent = current.substring(0, charIdx);
        if (charIdx === current.length) {
          isDeleting = true;
          delay = 2600;
        }
      }

      setTimeout(tick, delay);
    }

    setTimeout(tick, 2400);
  }

  /* ─── SCROLL ANIMATIONS ────────────────────────────── */

  function initScrollAnimations() {
    const els = $$('.animate-on-scroll');
    if (!els.length) return;

    if (prefersReducedMotion || !('IntersectionObserver' in window)) {
      els.forEach((el) => el.classList.add('visible'));
      return;
    }

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add('visible');
            observer.unobserve(entry.target);
          }
        });
      },
      { rootMargin: '0px 0px -60px 0px', threshold: 0.08 }
    );

    els.forEach((el) => observer.observe(el));
  }

  /* ─── PROGRESSIVE NUMERIC HIGHLIGHT ────────────────── */

  function initStatsCounter() {
    const targets = $$('[data-animate-number]');
    if (!targets.length || prefersReducedMotion || !('IntersectionObserver' in window)) return;

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          const el = entry.target;
          const endVal = parseInt(el.dataset.animateNumber || '0', 10);
          const suffix = el.dataset.suffix || '';
          if (endVal <= 1) {
            observer.unobserve(el);
            return;
          }

          const duration = 900;
          const start = performance.now();
          const step = (now) => {
            const progress = Math.min((now - start) / duration, 1);
            const eased = 1 - Math.pow(1 - progress, 3);
            const current = Math.max(1, Math.round(1 + (endVal - 1) * eased));
            el.textContent = `${current}${suffix}`;
            if (progress < 1) {
              requestAnimationFrame(step);
            } else {
              el.textContent = `${endVal}${suffix}`;
            }
          };

          requestAnimationFrame(step);
          observer.unobserve(el);
        });
      },
      { threshold: 0.35 }
    );

    targets.forEach((el) => observer.observe(el));
  }

  /* ─── CONTACT FORM WITH RESILIENT FALLBACK ─────────── */

  function initContactForm() {
    const form = $('#contactForm');
    if (!form) return;

    const nameInput = $('#contactName');
    const emailInput = $('#contactEmail');
    const messageInput = $('#contactMessage');
    const honeyInput = $('input[name="_honey"]', form);
    const submitBtn = $('#submitBtn');
    const successMsg = $('#formSuccess');
    const fallbackBox = $('#formFallback');
    const mailtoFallback = $('#mailtoFallback');
    const copyEmailBtn = $('#copyEmailBtn');
    const copyEmailStatus = $('#copyEmailStatus');

    const DIRECT_EMAIL = 'juancruz311567@gmail.com';
    const ajaxEndpoint = form.dataset.ajaxEndpoint || `https://formsubmit.co/ajax/${DIRECT_EMAIL}`;

    const validateEmail = (email) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);

    function setError(field, show) {
      const group = field.closest('.form-group');
      if (!group) return;
      group.classList.toggle('has-error', show);
      field.classList.toggle('error', show);
      field.setAttribute('aria-invalid', show ? 'true' : 'false');
    }

    function updateMailtoHref() {
      if (!mailtoFallback) return;
      const name = nameInput.value.trim();
      const email = emailInput.value.trim();
      const message = messageInput.value.trim();
      const subject = encodeURIComponent(`Consulta desde Portfolio${name ? ' — ' + name : ''}`);
      const bodyParts = [
        name ? `Nombre: ${name}` : '',
        email ? `Email: ${email}` : '',
        message ? `\nMensaje:\n${message}` : '',
      ].filter(Boolean);
      const body = encodeURIComponent(bodyParts.join('\n'));
      mailtoFallback.setAttribute('href', `mailto:${DIRECT_EMAIL}?subject=${subject}&body=${body}`);
    }

    [nameInput, emailInput, messageInput].forEach((input) => {
      if (!input) return;
      input.addEventListener('input', () => setError(input, false));
    });

    if (copyEmailBtn) {
      copyEmailBtn.addEventListener('click', () => {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(DIRECT_EMAIL)
            .then(() => {
              if (copyEmailStatus) copyEmailStatus.textContent = `Copiado: ${DIRECT_EMAIL}`;
            })
            .catch(() => {
              if (copyEmailStatus) copyEmailStatus.textContent = `Email directo: ${DIRECT_EMAIL}`;
            });
        } else if (copyEmailStatus) {
          copyEmailStatus.textContent = `Email directo: ${DIRECT_EMAIL}`;
        }
      });
    }

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (honeyInput && honeyInput.value.trim()) return;

      let valid = true;
      if (!nameInput.value.trim()) {
        setError(nameInput, true);
        valid = false;
      }
      if (!validateEmail(emailInput.value.trim())) {
        setError(emailInput, true);
        valid = false;
      }
      if (!messageInput.value.trim()) {
        setError(messageInput, true);
        valid = false;
      }
      if (!valid) return;

      successMsg?.classList.remove('show');
      fallbackBox?.classList.remove('show');
      submitBtn.classList.add('loading');
      submitBtn.disabled = true;

      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 8000);

      try {
        const res = await fetch(ajaxEndpoint, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Accept: 'application/json',
          },
          body: JSON.stringify({
            Nombre: nameInput.value.trim(),
            Email: emailInput.value.trim(),
            Mensaje: messageInput.value.trim(),
            _subject: 'Nuevo mensaje de contacto desde tu Portfolio B2B',
            _template: 'table',
          }),
          signal: controller.signal,
        });

        clearTimeout(timeoutId);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();

        if (data.success === true || data.success === 'true') {
          successMsg?.classList.add('show');
          form.reset();
          setTimeout(() => successMsg?.classList.remove('show'), 6000);
        } else {
          throw new Error('Form provider returned unsuccessful status');
        }
      } catch (_err) {
        clearTimeout(timeoutId);
        updateMailtoHref();
        fallbackBox?.classList.add('show');
      } finally {
        submitBtn.classList.remove('loading');
        submitBtn.disabled = false;
      }
    });
  }

  /* ─── HERO PARTICLES ───────────────────────────────── */

  function initParticles() {
    const container = $('#heroParticles');
    if (!container || prefersReducedMotion) return;

    const PARTICLE_COUNT = 24;
    const frag = document.createDocumentFragment();

    for (let i = 0; i < PARTICLE_COUNT; i++) {
      const p = document.createElement('div');
      p.className = 'hero__particle';

      const size = Math.random() * 3 + 1;
      const left = Math.random() * 100;
      const delay = Math.random() * 14;
      const duration = Math.random() * 10 + 12;

      p.style.cssText = `
        width: ${size}px;
        height: ${size}px;
        left: ${left}%;
        bottom: -10px;
        animation-delay: ${delay}s;
        animation-duration: ${duration}s;
        opacity: 0;
      `;
      frag.appendChild(p);
    }

    container.appendChild(frag);
  }

  /* ─── HERO PARALLAX ────────────────────────────────── */

  function initHeroParallax() {
    const hero = $('.hero__content');
    const geo = $('.hero__geo');
    if (!hero || !geo || prefersReducedMotion) return;

    let ticking = false;
    window.addEventListener(
      'scroll',
      () => {
        if (ticking) return;
        requestAnimationFrame(() => {
          const scrollY = window.scrollY;
          const section = hero.closest('.hero');
          const heroHeight = section ? section.offsetHeight : 0;

          if (heroHeight > 0 && scrollY < heroHeight) {
            const factor = scrollY / heroHeight;
            hero.style.transform = `translateY(${scrollY * 0.14}px)`;
            hero.style.opacity = String(1 - factor * 0.55);
            geo.style.transform = `translateY(${scrollY * 0.07}px)`;
          }
          ticking = false;
        });
        ticking = true;
      },
      { passive: true }
    );
  }

  /* ─── INIT ─────────────────────────────────────────── */

  function init() {
    initNavbar();
    initActiveLink();
    initMobileMenu();
    initSmoothScroll();
    initTypingEffect();
    initScrollAnimations();
    initStatsCounter();
    initContactForm();
    initParticles();
    initHeroParallax();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
