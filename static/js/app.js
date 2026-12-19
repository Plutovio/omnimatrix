// Dynamic Navbar Glass Effect on Scroll (transparent over hero, blurred solid past 40px)
function updateNavbarScroll() {
    const nav = document.getElementById('main-navbar');
    if (!nav) return;
    if (window.scrollY > 40) {
        nav.classList.add('bg-[#060b09]/90', 'backdrop-blur-md', 'border-white/10', 'shadow-glass');
        nav.classList.remove('border-transparent', 'bg-transparent');
    } else {
        nav.classList.remove('bg-[#060b09]/90', 'backdrop-blur-md', 'border-white/10', 'shadow-glass');
        nav.classList.add('border-transparent', 'bg-transparent');
    }
}
window.addEventListener('scroll', updateNavbarScroll, { passive: true });
document.addEventListener('DOMContentLoaded', updateNavbarScroll);
updateNavbarScroll();

// Mobile drawer with scroll lock, Escape & link-tap close, aria-expanded
function openMobileDrawer() {
    const d = document.getElementById('mobile-drawer');
    const btn = document.getElementById('mobile-menu-btn');
    const iconOpen = document.getElementById('mobile-menu-icon-open');
    const iconClose = document.getElementById('mobile-menu-icon-close');
    if (!d) return;
    d.classList.remove('hidden');
    if (btn) btn.setAttribute('aria-expanded', 'true');
    if (iconOpen) iconOpen.classList.add('hidden');
    if (iconClose) iconClose.classList.remove('hidden');
    document.body.style.overflow = 'hidden';
}
function closeMobileDrawer() {
    const d = document.getElementById('mobile-drawer');
    const btn = document.getElementById('mobile-menu-btn');
    const iconOpen = document.getElementById('mobile-menu-icon-open');
    const iconClose = document.getElementById('mobile-menu-icon-close');
    if (!d) return;
    d.classList.add('hidden');
    if (btn) btn.setAttribute('aria-expanded', 'false');
    if (iconOpen) iconOpen.classList.remove('hidden');
    if (iconClose) iconClose.classList.add('hidden');
    document.body.style.overflow = '';
}
function toggleMobileDrawer() {
    const d = document.getElementById('mobile-drawer');
    if (!d) return;
    if (d.classList.contains('hidden')) openMobileDrawer();
    else closeMobileDrawer();
}
function toggleMobileIdeasSubmenu() {
    const sub = document.getElementById('mobile-ideas-submenu');
    const btn = document.getElementById('mobile-ideas-toggle');
    const chev = document.getElementById('mobile-ideas-chevron');
    if (!sub) return;
    const isHidden = sub.classList.toggle('hidden');
    if (btn) btn.setAttribute('aria-expanded', String(!isHidden));
    if (chev) chev.style.transform = isHidden ? '' : 'rotate(180deg)';
}
document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('#mobile-drawer a').forEach(link => {
        link.addEventListener('click', () => closeMobileDrawer());
    });
});

// Dropdown utilities
function toggleIdeasDropdown(e) {
    e.stopPropagation();
    const menu = document.getElementById('ideas-dropdown-menu');
    if (menu) menu.classList.toggle('hidden');
}
function toggleUserDropdown(e) {
    e.stopPropagation();
    const menu = document.getElementById('user-dropdown-menu');
    if (menu) menu.classList.toggle('hidden');
}
window.addEventListener('click', () => {
    const ideasMenu = document.getElementById('ideas-dropdown-menu');
    const userMenu = document.getElementById('user-dropdown-menu');
    if (ideasMenu) ideasMenu.classList.add('hidden');
    if (userMenu) userMenu.classList.add('hidden');
});

// Search modal
function openSearchModal() {
    const m = document.getElementById('search-modal');
    if (m) {
        m.classList.remove('hidden');
        m.classList.add('flex');
        document.body.style.overflow = 'hidden';
        setTimeout(() => document.getElementById('search-input')?.focus(), 50);
    }
}
function closeSearchModal() {
    const m = document.getElementById('search-modal');
    if (m) {
        m.classList.add('hidden');
        m.classList.remove('flex');
        document.body.style.overflow = '';
    }
}
window.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        openSearchModal();
    }
    if (e.key === 'Escape') {
        closeSearchModal();
        closeLightbox();
        closeMobileDrawer();
    }
    const lb = document.getElementById('lightbox');
    if (lb && !lb.classList.contains('hidden')) {
        if (e.key === 'ArrowRight') stepLightbox(1);
        if (e.key === 'ArrowLeft') stepLightbox(-1);
    }
});

let _searchDebounceTimer = null;
function handleSearchInput(val) {
    const container = document.getElementById('search-suggestions-container');
    if (!container) return;
    const trimmed = val.trim();
    clearTimeout(_searchDebounceTimer);

    if (trimmed.length < 2) {
        container.classList.add('hidden');
        container.innerHTML = '';
        return;
    }

    container.innerHTML = '<div class="p-3 text-xs text-zinc-400 font-mono">Searching...</div>';
    container.classList.remove('hidden');

    _searchDebounceTimer = setTimeout(() => {
        fetch(`/api/search-suggestions/?q=${encodeURIComponent(trimmed)}`)
            .then(r => r.json())
            .then(data => {
                const results = data.suggestions || [];
                container.innerHTML = '';
                if (!results.length) {
                    const empty = document.createElement('div');
                    empty.className = 'p-4 text-center text-xs text-zinc-400 font-mono';
                    empty.textContent = `No results found for "${trimmed}". Try another keyword.`;
                    container.appendChild(empty);
                    container.classList.remove('hidden');
                    return;
                }
                results.forEach(item => {
                    const a = document.createElement('a');
                    a.href = item.url;
                    a.className = 'flex items-center justify-between min-h-[52px] p-3.5 rounded-xl bg-white/[0.03] hover:bg-white/[0.08] hover:border-neon-green/40 border border-transparent transition-all group';

                    const div = document.createElement('div');
                    const titleDiv = document.createElement('div');
                    titleDiv.className = 'text-xs font-semibold text-white group-hover:text-neon-green';
                    titleDiv.textContent = item.title;

                    const catDiv = document.createElement('div');
                    catDiv.className = 'text-[10px] text-zinc-400 font-mono mt-0.5';
                    catDiv.textContent = item.snippet ? `${item.category} · ${item.snippet}` : (item.category || '');

                    div.appendChild(titleDiv);
                    div.appendChild(catDiv);

                    const arrow = document.createElement('span');
                    arrow.className = 'text-xs text-zinc-500 group-hover:text-neon-green group-hover:translate-x-1 transition-transform';
                    arrow.textContent = '→';

                    a.appendChild(div);
                    a.appendChild(arrow);
                    container.appendChild(a);
                });
                container.classList.remove('hidden');
            })
            .catch(() => {
                container.innerHTML = '<div class="p-3 text-xs text-red-400 font-mono">Search request failed. Please try again.</div>';
                container.classList.remove('hidden');
            });
    }, 250);
}

// Lightbox with gallery navigation & touch swipe
let _lightboxImages = [];
let _lightboxIdx = 0;
function openLightbox(src, galleryList) {
    const lb = document.getElementById('lightbox');
    const img = document.getElementById('lightbox-img');
    const prevBtn = document.getElementById('lightbox-prev');
    const nextBtn = document.getElementById('lightbox-next');
    if (!lb || !img) return;
    _lightboxImages = Array.isArray(galleryList) && galleryList.length ? galleryList : [src];
    _lightboxIdx = Math.max(0, _lightboxImages.indexOf(src));
    img.src = src;
    lb.classList.remove('hidden');
    lb.classList.add('flex');
    document.body.style.overflow = 'hidden';
    const showNav = _lightboxImages.length > 1;
    if (prevBtn) { prevBtn.classList.toggle('hidden', !showNav); prevBtn.classList.toggle('flex', showNav); }
    if (nextBtn) { nextBtn.classList.toggle('hidden', !showNav); nextBtn.classList.toggle('flex', showNav); }
}
function stepLightbox(delta) {
    if (!_lightboxImages.length) return;
    _lightboxIdx = (_lightboxIdx + delta + _lightboxImages.length) % _lightboxImages.length;
    const img = document.getElementById('lightbox-img');
    if (img) img.src = _lightboxImages[_lightboxIdx];
}
function closeLightbox() {
    const lb = document.getElementById('lightbox');
    if (lb) {
        lb.classList.add('hidden');
        lb.classList.remove('flex');
        document.body.style.overflow = '';
    }
}
(function initLightboxSwipe() {
    const lb = document.getElementById('lightbox');
    if (!lb) return;
    let startX = 0;
    lb.addEventListener('touchstart', (e) => { startX = e.changedTouches[0].screenX; }, { passive: true });
    lb.addEventListener('touchend', (e) => {
        const dx = e.changedTouches[0].screenX - startX;
        if (Math.abs(dx) > 50) stepLightbox(dx < 0 ? 1 : -1);
    }, { passive: true });
})();

// Lightweight navigation / Render cold-start loading state
(function initNavLoadingState() {
    const bar = document.getElementById('nav-loading-bar');
    const toast = document.getElementById('cold-start-toast');
    if (!bar) return;
    let slowTimer = null;
    function startLoad() {
        bar.style.opacity = '1';
        bar.style.width = '45%';
        clearTimeout(slowTimer);
        slowTimer = setTimeout(() => {
            bar.style.width = '82%';
            if (toast) toast.classList.remove('hidden');
        }, 2500);
    }
    document.addEventListener('click', (e) => {
        const a = e.target.closest('a[href]');
        if (!a) return;
        const href = a.getAttribute('href') || '';
        if (href.startsWith('/') && !href.startsWith('//') && a.target !== '_blank' && !e.metaKey && !e.ctrlKey && !e.shiftKey) {
            startLoad();
        }
    });
    window.addEventListener('pageshow', () => {
        clearTimeout(slowTimer);
        bar.style.width = '0%';
        bar.style.opacity = '0';
        if (toast) toast.classList.add('hidden');
    });
})();

// Interconnected Network Lines Background Pattern (Desktop only for mobile perf)
(function initMatrixNetworkBg() {
    if (window.innerWidth < 768) return;
    const canvas = document.getElementById('matrix-network-bg');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let width = 0;
    let height = 0;
    let nodes = [];
    const maxDist = 180;

    function resize() {
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        width = window.innerWidth;
        height = window.innerHeight;
        canvas.width = width * dpr;
        canvas.height = height * dpr;
        canvas.style.width = width + 'px';
        canvas.style.height = height + 'px';
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

        const targetCount = Math.max(24, Math.min(55, Math.floor((width * height) / 28000)));
        nodes = Array.from({ length: targetCount }, () => ({
            x: Math.random() * width,
            y: Math.random() * height,
            vx: (Math.random() - 0.5) * 0.35,
            vy: (Math.random() - 0.5) * 0.35,
            r: Math.random() * 1.2 + 1.1
        }));
    }

    function drawFrame() {
        ctx.clearRect(0, 0, width, height);

        for (let i = 0; i < nodes.length; i++) {
            const a = nodes[i];
            if (!prefersReducedMotion) {
                a.x += a.vx;
                a.y += a.vy;
                if (a.x < 0 || a.x > width) a.vx *= -1;
                if (a.y < 0 || a.y > height) a.vy *= -1;
            }

            for (let j = i + 1; j < nodes.length; j++) {
                const b = nodes[j];
                const dx = a.x - b.x;
                const dy = a.y - b.y;
                const distSq = dx * dx + dy * dy;
                if (distSq < maxDist * maxDist) {
                    const dist = Math.sqrt(distSq);
                    const alpha = (1 - dist / maxDist) * 0.22;
                    ctx.beginPath();
                    ctx.moveTo(a.x, a.y);
                    ctx.lineTo(b.x, b.y);
                    ctx.strokeStyle = `rgba(25, 245, 139, ${alpha.toFixed(3)})`;
                    ctx.lineWidth = 0.9;
                    ctx.stroke();
                }
            }

            ctx.beginPath();
            ctx.arc(a.x, a.y, a.r, 0, Math.PI * 2);
            ctx.fillStyle = 'rgba(25, 245, 139, 0.32)';
            ctx.fill();
        }

        if (!prefersReducedMotion) {
            requestAnimationFrame(drawFrame);
        }
    }

    resize();
    drawFrame();

    let resizeTimer;
    window.addEventListener('resize', () => {
        clearTimeout(resizeTimer);
        resizeTimer = setTimeout(() => {
            resize();
            if (prefersReducedMotion) drawFrame();
        }, 150);
    });
})();
